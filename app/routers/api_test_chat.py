"""REST API тестового чата агента."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.services.agent_service import AgentNotFoundError
from app.services.llm_service import (
    LLMConfigError,
    LLMRateLimitError,
    LLMRequestError,
    LLMResponseError,
    call_chat_completion,
)
from app.services.runtime_service import (
    AgentInactiveError,
    RuntimeLLMError,
    reset_admin_test_conversation,
    run_agent_message,
)

router = APIRouter(tags=["test-chat"])


class TestChatRequest(BaseModel):
    """Запрос тестового сообщения агенту."""

    message: str = Field(..., min_length=1)


@router.post("/api/agents/{agent_id}/test-chat")
def send_test_chat_message(
    agent_id: uuid.UUID,
    payload: TestChatRequest,
    db: Session = Depends(get_db),
) -> dict:
    try:
        return run_agent_message(db, agent_id, payload.message)
    except (
        ValueError,
        AgentNotFoundError,
        AgentInactiveError,
        RuntimeLLMError,
    ) as exc:
        raise _http_error(exc) from exc


@router.post("/api/agents/{agent_id}/test-chat/reset")
def reset_test_chat(agent_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, bool]:
    try:
        reset_admin_test_conversation(db, agent_id)
    except AgentNotFoundError as exc:
        raise _http_error(exc) from exc
    return {"ok": True}


@router.get("/api/llm/health")
def llm_health() -> dict:
    if settings.APP_ENV != "development":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Маршрут доступен только в development.")
    try:
        call_chat_completion(
            [{"role": "user", "content": "ping"}],
            max_tokens=5,
            json_mode=False,
        )
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True}


def _http_error(exc: Exception) -> HTTPException:
    original = exc.__cause__ if isinstance(exc, RuntimeLLMError) else exc
    if isinstance(exc, ValueError):
        return HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    if isinstance(exc, AgentNotFoundError):
        return HTTPException(status.HTTP_404_NOT_FOUND, "Агент не найден")
    if isinstance(exc, AgentInactiveError):
        return HTTPException(status.HTTP_400_BAD_REQUEST, "Агент выключен и не может отвечать")
    if isinstance(original, LLMConfigError):
        return HTTPException(status.HTTP_400_BAD_REQUEST, str(original))
    if isinstance(original, LLMRateLimitError):
        return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(original))
    if isinstance(original, (LLMRequestError, LLMResponseError, RuntimeLLMError)):
        return HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    if isinstance(exc, RuntimeLLMError):
        return HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))
    return HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Неожиданная ошибка")
