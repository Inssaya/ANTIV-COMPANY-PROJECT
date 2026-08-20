# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""In-process rate limiting for the endpoints worth abusing.

WHY THIS EXISTS
---------------
Three distinct risks, not one:

* **Credential brute force.** ``POST /auth/login`` accepts unlimited guesses.
  Passwords here are set by an administrator and are often short.
* **Account enumeration.** ``POST /auth/forgot-password`` deliberately answers
  404 for an unknown address (see that endpoint for the reasoning). That is the
  right trade for a plant tool, but it does turn the endpoint into an oracle:
  without a limit, somebody could walk a list of addresses and learn who works
  here. Rate limiting is what keeps that trade honest.
* **Email bombing and cost.** Every code request sends real mail, and the
  assistant/report endpoints spend real money per call.

DESIGN
------
A sliding-window log: per key we keep the timestamps of recent hits and count
those inside the window. More accurate than a fixed window, which lets a caller
send 2x the limit across a boundary — the difference matters when the limit is
five.

Deliberately in-process and dependency-free, matching the reasoning in
``mailer.py``: this is a plant tool with a few dozen users running as a single
uvicorn process. Redis would add an operational component to the on-premise
deployment for a problem it does not have.

.. warning::
   The state is per-process. It is correct for this deployment (one worker;
   see the Dockerfile CMD, which passes no ``--workers``) and for the managed
   cloud instance (one container). **If the app is ever scaled to multiple
   workers or replicas, each gets its own counters and the effective limit
   multiplies by the replica count.** At that point this needs a shared store.
   That is a deliberate, documented boundary, not an oversight.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status

from .config import get_settings
from .deps import CurrentUser


@dataclass(frozen=True)
class Rule:
    """`times` requests allowed per `seconds`."""

    times: int
    seconds: int

    def describe(self) -> str:
        if self.seconds % 3600 == 0:
            unit = f"{self.seconds // 3600} hour" + ("s" if self.seconds > 3600 else "")
        elif self.seconds % 60 == 0:
            unit = f"{self.seconds // 60} minute" + ("s" if self.seconds > 60 else "")
        else:
            unit = f"{self.seconds} seconds"
        return f"{self.times} per {unit}"


# ---------------------------------------------------------------- the rules
# Tuned for a plant of a few dozen people: high enough that a technician
# fat-fingering a password three times never notices, low enough that scripted
# abuse stops immediately.
LOGIN_PER_IP = Rule(10, 300)          # 10 attempts / 5 min from one address
LOGIN_PER_EMAIL = Rule(5, 300)        # ...and 5 against any single account
FORGOT_PER_IP = Rule(5, 900)          # sending mail — expensive and abusable
FORGOT_PER_EMAIL = Rule(3, 3600)      # never bomb one person's inbox
RESET_PER_IP = Rule(10, 900)          # code guessing (codes also self-burn at 5)
VERIFY_PER_USER = Rule(10, 900)
REQUEST_CODE_PER_USER = Rule(3, 3600)  # any endpoint that sends a code on demand


class SlidingWindow:
    """Thread-safe sliding-window counters with bounded memory.

    A lock is required, not optional: FastAPI runs sync endpoints in a
    threadpool, so two requests genuinely execute this concurrently.
    """

    # Sweep idle keys occasionally so a scan from many addresses cannot grow
    # the dict without bound. Cheap: it only runs every SWEEP_EVERY seconds.
    SWEEP_EVERY = 600

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def check(self, key: str, rule: Rule) -> float | None:
        """Record a hit. Returns None if allowed, else seconds until retry."""
        now = time.monotonic()
        with self._lock:
            self._maybe_sweep(now)
            window = self._hits[key]
            cutoff = now - rule.seconds
            while window and window[0] <= cutoff:
                window.popleft()
            if len(window) >= rule.times:
                # Retry once the oldest hit falls out of the window.
                return max(1.0, window[0] + rule.seconds - now)
            window.append(now)
            return None

    def _maybe_sweep(self, now: float) -> None:
        """Drop keys whose entries are all stale. Caller holds the lock."""
        if now - self._last_sweep < self.SWEEP_EVERY:
            return
        self._last_sweep = now
        # The longest window in use bounds how long a key can matter.
        horizon = now - 3600
        for key in [k for k, w in self._hits.items() if not w or w[-1] <= horizon]:
            del self._hits[key]

    def reset(self) -> None:
        """Clear all counters. Used by the test suite between tests."""
        with self._lock:
            self._hits.clear()
            self._last_sweep = time.monotonic()


limiter = SlidingWindow()


def client_ip(request: Request) -> str:
    """The caller's address, honouring proxies only as far as configured.

    Behind a proxy, ``request.client.host`` is the proxy — every user would
    share one bucket. But trusting ``X-Forwarded-For`` blindly is worse: the
    header is caller-supplied, so an attacker sets a random value per request
    and bypasses the limit entirely.

    So the number of trusted proxies is configuration. Each proxy *appends* the
    address it received from, meaning with N trusted proxies in front, the real
    client sits N entries from the right — anything further left was supplied
    by the caller and cannot be trusted.
    """
    depth = get_settings().trusted_proxy_count
    if depth > 0:
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= depth:
            return parts[-depth]
    return request.client.host if request.client else "unknown"


def _enforce(key: str, rule: Rule, what: str) -> None:
    if not get_settings().rate_limit_enabled:
        return
    retry_after = limiter.check(key, rule)
    if retry_after is None:
        return
    seconds = int(retry_after) + 1
    raise HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Too many {what}. Try again in {seconds} seconds.",
        # Retry-After is what makes a 429 actionable to a client rather than
        # just a refusal.
        headers={"Retry-After": str(seconds)},
    )


def enforce_ip(request: Request, rule: Rule, scope: str, what: str) -> None:
    """Apply a rule to the caller's address. For unauthenticated endpoints."""
    _enforce(f"{scope}:ip:{client_ip(request)}", rule, what)


def enforce_value(value: str, rule: Rule, scope: str, what: str) -> None:
    """Apply a rule to a value from the request body — an email, typically.

    Complements the per-IP rule: a distributed attempt on one account comes
    from many addresses but always names the same target.
    """
    _enforce(f"{scope}:val:{value.strip().lower()}", rule, what)


def limit_by_user(rule: Rule, scope: str, what: str):
    """Dependency factory keying on the authenticated user rather than the IP.

    For endpoints that cost money or send mail: the meaningful subject is the
    account, and several technicians legitimately share one plant IP.
    """

    def dependency(user: CurrentUser) -> None:
        _enforce(f"{scope}:user:{user.id}", rule, what)

    return Depends(dependency)
