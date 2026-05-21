"""HTML-админка для управления агентами."""
import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.agent import AgentStatus
from app.schemas.agent import AgentCreate, AgentUpdate
from app.services import agent_service, knowledge_service
from app.services.agent_service import AgentCodeConflictError, AgentNotFoundError
from app.services.knowledge_service import (
    AgentFileNotFound,
    DuplicateFileHash,
    EmptyFile,
    FileTooLarge,
    InvalidEncoding,
    InvalidFileExtension,
)
from app.services.runtime_service import (
    AgentInactiveError,
    RuntimeLLMError,
    get_admin_test_conversation_with_messages,
    reset_admin_test_conversation,
    run_agent_message,
)

router = APIRouter(prefix="/admin", tags=["admin"])
templates = Jinja2Templates(directory="app/templates")

STATUS_CHOICES = [s.value for s in AgentStatus]


@router.get("", include_in_schema=False)
def admin_root() -> RedirectResponse:
    """Корень админки — перенаправляем на список агентов."""
    return RedirectResponse(url="/admin/agents", status_code=status.HTTP_302_FOUND)


@router.get("/agents", response_class=HTMLResponse)
def agents_list(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    agents = agent_service.list_agents(db)
    return templates.TemplateResponse(
        request,
        "agents_list.html",
        {"agents": agents, "title": "Агенты"},
    )


@router.get("/agents/new", response_class=HTMLResponse)
def agent_new_form(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "agent_form.html",
        {
            "title": "Новый агент",
            "agent": None,
            "form": {"name": "", "code": "", "role_prompt": "", "status": "draft"},
            "errors": {},
            "statuses": STATUS_CHOICES,
            "action_url": "/admin/agents/new",
        },
    )


@router.post("/agents/new", response_class=HTMLResponse)
def agent_create(
    request: Request,
    name: str = Form(...),
    code: str = Form(...),
    role_prompt: str = Form(...),
    status_field: str = Form("draft", alias="status"),
    db: Session = Depends(get_db),
):
    form_data = {"name": name, "code": code, "role_prompt": role_prompt, "status": status_field}
    try:
        payload = AgentCreate(
            name=name, code=code, role_prompt=role_prompt, status=AgentStatus(status_field)
        )
        agent_service.create_agent(db, payload)
    except AgentCodeConflictError:
        return templates.TemplateResponse(
            request,
            "agent_form.html",
            {
                "title": "Новый агент",
                "agent": None,
                "form": form_data,
                "errors": {"code": "Агент с таким кодом уже существует"},
                "statuses": STATUS_CHOICES,
                "action_url": "/admin/agents/new",
            },
            status_code=status.HTTP_409_CONFLICT,
        )
    except ValueError as exc:
        return templates.TemplateResponse(
            request,
            "agent_form.html",
            {
                "title": "Новый агент",
                "agent": None,
                "form": form_data,
                "errors": {"_": str(exc)},
                "statuses": STATUS_CHOICES,
                "action_url": "/admin/agents/new",
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url="/admin/agents", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/agents/{agent_id}/edit", response_class=HTMLResponse)
def agent_edit_form(
    request: Request, agent_id: uuid.UUID, db: Session = Depends(get_db)
) -> HTMLResponse:
    try:
        agent = agent_service.get_agent(db, agent_id)
    except AgentNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Агент не найден") from exc
    return templates.TemplateResponse(
        request,
        "agent_form.html",
        {
            "title": "Редактирование агента",
            "agent": agent,
            "form": {
                "name": agent.name,
                "code": agent.code,
                "role_prompt": agent.role_prompt,
                "status": agent.status.value,
            },
            "errors": {},
            "statuses": STATUS_CHOICES,
            "action_url": f"/admin/agents/{agent.id}/edit",
        },
    )


@router.post("/agents/{agent_id}/edit", response_class=HTMLResponse)
def agent_update(
    request: Request,
    agent_id: uuid.UUID,
    name: str = Form(...),
    code: str = Form(...),
    role_prompt: str = Form(...),
    status_field: str = Form("draft", alias="status"),
    db: Session = Depends(get_db),
):
    form_data = {"name": name, "code": code, "role_prompt": role_prompt, "status": status_field}
    try:
        payload = AgentUpdate(
            name=name, code=code, role_prompt=role_prompt, status=AgentStatus(status_field)
        )
        agent_service.update_agent(db, agent_id, payload)
    except AgentNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Агент не найден") from exc
    except AgentCodeConflictError:
        return templates.TemplateResponse(
            request,
            "agent_form.html",
            {
                "title": "Редактирование агента",
                "agent": agent_service.get_agent(db, agent_id),
                "form": form_data,
                "errors": {"code": "Агент с таким кодом уже существует"},
                "statuses": STATUS_CHOICES,
                "action_url": f"/admin/agents/{agent_id}/edit",
            },
            status_code=status.HTTP_409_CONFLICT,
        )
    return RedirectResponse(url="/admin/agents", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/agents/{agent_id}/knowledge", response_class=HTMLResponse)
def agent_knowledge_page(
    request: Request,
    agent_id: uuid.UUID,
    error: str | None = None,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    try:
        agent = agent_service.get_agent(db, agent_id)
        files = knowledge_service.list_agent_files(db, agent_id)
        chunks = knowledge_service.list_agent_chunks_preview(db, agent_id)
    except AgentNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Агент не найден") from exc

    return templates.TemplateResponse(
        request,
        "agent_knowledge.html",
        {
            "title": f"База знаний — {agent.name}",
            "agent": agent,
            "files": files,
            "chunks": chunks,
            "error": error,
        },
    )


@router.post("/agents/{agent_id}/knowledge/upload", response_class=HTMLResponse)
def agent_knowledge_upload(
    agent_id: uuid.UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    data = file.file.read()
    try:
        knowledge_service.create_agent_file_with_chunks(db, agent_id, file.filename or "", data)
    except (
        InvalidFileExtension,
        EmptyFile,
        InvalidEncoding,
        DuplicateFileHash,
        FileTooLarge,
        AgentNotFoundError,
    ) as exc:
        return _redirect_to_knowledge(agent_id, _knowledge_error_message(exc))
    return _redirect_to_knowledge(agent_id)


@router.post("/agents/{agent_id}/knowledge/files/{file_id}/delete", response_class=HTMLResponse)
def agent_knowledge_delete_file(
    agent_id: uuid.UUID,
    file_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    try:
        knowledge_service.delete_agent_file(db, agent_id, file_id)
    except AgentFileNotFound as exc:
        return _redirect_to_knowledge(agent_id, _knowledge_error_message(exc))
    return _redirect_to_knowledge(agent_id)


@router.post("/agents/{agent_id}/knowledge/files/{file_id}/reindex", response_class=HTMLResponse)
def agent_knowledge_reindex_file(
    agent_id: uuid.UUID,
    file_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    try:
        knowledge_service.reindex_agent_file(db, agent_id, file_id)
    except AgentFileNotFound as exc:
        return _redirect_to_knowledge(agent_id, _knowledge_error_message(exc))
    return _redirect_to_knowledge(agent_id)


@router.get("/agents/{agent_id}/test", response_class=HTMLResponse)
def agent_test_page(
    request: Request,
    agent_id: uuid.UUID,
    error: str | None = None,
    db: Session = Depends(get_db),
) -> HTMLResponse:
    try:
        agent = agent_service.get_agent(db, agent_id)
        conversation = get_admin_test_conversation_with_messages(db, agent_id)
    except AgentNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Агент не найден") from exc

    messages = conversation.messages if conversation is not None else []
    lead_data = conversation.lead_data if conversation is not None else None
    latest_handoff = _latest_handoff(messages)
    return templates.TemplateResponse(
        request,
        "agent_test.html",
        {
            "title": f"Тестовый чат — {agent.name}",
            "agent": agent,
            "conversation": conversation,
            "messages": messages,
            "lead_data": lead_data,
            "latest_handoff": latest_handoff,
            "error": error,
        },
    )


@router.post("/agents/{agent_id}/test/send", response_class=HTMLResponse)
def agent_test_send(
    agent_id: uuid.UUID,
    message: str = Form(...),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    if not (message or "").strip():
        return _redirect_to_test(agent_id, "Сообщение не должно быть пустым")
    try:
        run_agent_message(db, agent_id, message)
    except (ValueError, AgentNotFoundError, AgentInactiveError, RuntimeLLMError) as exc:
        return _redirect_to_test(agent_id, _runtime_error_message(exc))
    return _redirect_to_test(agent_id)


@router.post("/agents/{agent_id}/test/reset", response_class=HTMLResponse)
def agent_test_reset(
    agent_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    try:
        reset_admin_test_conversation(db, agent_id)
    except AgentNotFoundError as exc:
        return _redirect_to_test(agent_id, _runtime_error_message(exc))
    return _redirect_to_test(agent_id)


def _redirect_to_knowledge(agent_id: uuid.UUID, error: str | None = None) -> RedirectResponse:
    url = f"/admin/agents/{agent_id}/knowledge"
    if error:
        url = f"{url}?error={quote(error)}"
    return RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)


def _redirect_to_test(agent_id: uuid.UUID, error: str | None = None) -> RedirectResponse:
    url = f"/admin/agents/{agent_id}/test"
    if error:
        url = f"{url}?error={quote(error)}"
    return RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)


def _knowledge_error_message(exc: Exception) -> str:
    if isinstance(exc, InvalidFileExtension):
        return "Файл должен быть в формате .md"
    if isinstance(exc, EmptyFile):
        return "Файл пустой"
    if isinstance(exc, InvalidEncoding):
        return "Файл должен быть в кодировке UTF-8"
    if isinstance(exc, DuplicateFileHash):
        return "Файл с таким содержимым уже загружен для этого агента"
    if isinstance(exc, FileTooLarge):
        return "Файл слишком большой. Максимальный размер — 2 MiB"
    if isinstance(exc, AgentNotFoundError):
        return "Агент не найден"
    if isinstance(exc, AgentFileNotFound):
        return "Файл базы знаний не найден"
    return "Не удалось выполнить действие с базой знаний"


def _runtime_error_message(exc: Exception) -> str:
    if isinstance(exc, AgentNotFoundError):
        return "Агент не найден"
    if isinstance(exc, AgentInactiveError):
        return "Агент выключен и не может отвечать"
    if isinstance(exc, RuntimeLLMError):
        return str(exc)
    if isinstance(exc, ValueError):
        return str(exc)
    return "Не удалось получить ответ агента"


def _latest_handoff(messages) -> dict | None:
    for message in reversed(messages):
        raw_payload = message.raw_payload or {}
        parsed = raw_payload.get("parsed") or {}
        if parsed.get("should_handoff"):
            return {
                "should_handoff": True,
                "handoff_reason": parsed.get("handoff_reason"),
            }
    return None
