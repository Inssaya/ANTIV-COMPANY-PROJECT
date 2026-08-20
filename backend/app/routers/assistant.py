# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""The AI maintenance assistant (admin-only).

POST /chat runs the agentic loop: the model calls platform tools (KPIs,
similar-case retrieval, failure-mode clustering, risk scores...) and answers
grounded in their results. The response carries the tool trace so the UI can
show exactly which data the answer is built on.
"""
from pydantic import BaseModel, Field

from ..ai import llm
from ..ai.agent import run_agent
from ..deps import AdminUser, DbSession

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)


class ToolTraceEntry(BaseModel):
    tool: str
    arguments: dict
    duration_ms: int
    ok: bool


class ChatResponse(BaseModel):
    reply: str
    trace: list[ToolTraceEntry]
    model: str


class AssistantStatus(BaseModel):
    configured: bool
    model: str


@router.get("/status", response_model=AssistantStatus)
def assistant_status(_: AdminUser) -> AssistantStatus:
    return AssistantStatus(configured=llm.is_configured(), model=llm.model_name())


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, _: AdminUser, db: DbSession) -> ChatResponse:
    if not llm.is_configured():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "AI assistant is not configured — set GROQ_API_KEY in .env and restart",
        )
    if payload.messages[-1].role != "user":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The last message must be from the user")
    try:
        result = run_agent(db, [m.model_dump() for m in payload.messages])
    except llm.LlmError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    return ChatResponse(**result)
