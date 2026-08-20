# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Thin LLM client for any OpenAI-COMPATIBLE chat-completions API.

Uses httpx directly (already a dependency) instead of a vendor SDK: the endpoint
shape is the OpenAI standard, so the same code drives OpenAI, Groq or a local
Ollama — switching is a .env change (see config.Settings). The key comes from
settings and is never logged. All calls are synchronous; FastAPI runs them in
its threadpool.
"""
from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from ..config import get_settings

logger = logging.getLogger("uvicorn.error")

# One Groq call (the model may be reasoning + composing a long answer).
REQUEST_TIMEOUT_S = 90

# Some keys are capped per MINUTE (Groq's free tier is ~8k tokens/min), and an
# agentic loop resends the whole conversation each round — so a burst can trip
# the cap even when nothing is wrong. Wait out the window the API reports.
MAX_RETRIES = 2
MAX_RETRY_WAIT_S = 25

# gpt-oss models spend part of the output budget on hidden reasoning tokens;
# "low" keeps that spend small. It is a Groq/gpt-oss parameter — OpenAI rejects
# unknown parameters with a 400, so it is only sent to models that accept it.
REASONING_EFFORT = "low"


class LlmError(RuntimeError):
    """The LLM could not produce a response (network, auth, rate limit...)."""


def is_configured() -> bool:
    return bool(get_settings().llm_api_key)


def model_name() -> str:
    return get_settings().llm_model


def _supports_reasoning_effort(model: str) -> bool:
    return "gpt-oss" in model.lower()


def _retry_after_seconds(response: httpx.Response) -> float:
    """How long the API says to wait, clamped so a request never hangs for long."""
    raw = response.headers.get("retry-after") or response.headers.get("x-ratelimit-reset-tokens", "")
    try:
        # Values look like "3" (seconds) or "1m26.4s"/"577ms".
        text = str(raw).strip().lower()
        if text.endswith("ms"):
            seconds = float(text[:-2]) / 1000
        elif "m" in text and "s" in text:
            minutes, rest = text.split("m", 1)
            seconds = float(minutes) * 60 + float(rest.rstrip("s") or 0)
        else:
            seconds = float(text.rstrip("s"))
    except (TypeError, ValueError):
        seconds = 5.0
    return max(1.0, min(seconds + 0.5, MAX_RETRY_WAIT_S))


def chat(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.2,
    max_tokens: int = 1400,
) -> dict[str, Any]:
    """One chat-completions call. Returns the assistant `message` object
    (which may carry `tool_calls` instead of / alongside `content`).

    NOTE on max_tokens: it is a RESERVATION against the per-minute token
    budget, not just a ceiling — keep it as small as the answer needs, or an
    agentic loop trips the rate limit after two rounds."""
    settings = get_settings()
    if not settings.llm_api_key:
        raise LlmError("AI is not configured (LLM_API_KEY is empty)")

    payload: dict[str, Any] = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": temperature,
        "max_completion_tokens": max_tokens,
    }
    if _supports_reasoning_effort(settings.llm_model):
        payload["reasoning_effort"] = REASONING_EFFORT
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    last_error = "unknown error"
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = httpx.post(
                f"{settings.llm_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json=payload,
                timeout=REQUEST_TIMEOUT_S,
            )
        except httpx.HTTPError as exc:  # DNS, timeout, connection refused...
            raise LlmError(f"Could not reach the AI service: {exc.__class__.__name__}") from exc

        if response.status_code == 401:
            raise LlmError("AI service rejected the API key — check LLM_API_KEY in .env")
        if response.status_code == 429:
            last_error = "rate limit"
            if attempt < MAX_RETRIES:
                wait = _retry_after_seconds(response)
                logger.info("LLM rate-limited; retrying in %.1fs", wait)
                time.sleep(wait)
                continue
            raise LlmError(
                "AI service rate limit reached (this API key allows a small number of tokens "
                "per minute) — wait a moment and ask again"
            )
        if response.status_code >= 400:
            # Body may contain useful detail but also echoes of our prompt; log a
            # trimmed version server-side, return a generic message to the caller.
            logger.error("LLM error %s: %s", response.status_code, response.text[:500])
            raise LlmError(f"AI service error (HTTP {response.status_code})")

        data = response.json()
        # Token accounting, logged so cost regressions are visible in the server
        # log instead of only on the provider's billing page. `cached` is what
        # the stable system+tools prefix saved us on this call.
        usage = data.get("usage") or {}
        if usage:
            prompt_tokens = usage.get("prompt_tokens", 0)
            details = usage.get("prompt_tokens_details") or {}
            cached = details.get("cached_tokens", 0)
            logger.info(
                "LLM usage: prompt=%s (cached=%s) completion=%s total=%s",
                prompt_tokens,
                cached,
                usage.get("completion_tokens", 0),
                usage.get("total_tokens", 0),
            )
        try:
            return data["choices"][0]["message"]
        except (KeyError, IndexError) as exc:
            raise LlmError("AI service returned an unexpected response shape") from exc

    raise LlmError(f"AI service unavailable ({last_error})")
