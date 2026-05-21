"""REST API для базы знаний агента."""
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.knowledge import AgentFileRead, KnowledgeChunkRead
from app.services.agent_service import AgentNotFoundError
from app.services import knowledge_service
from app.services.knowledge_service import (
    AgentFileNotFound,
    DuplicateFileHash,
    EmptyFile,
    FileTooLarge,
    InvalidEncoding,
    InvalidFileExtension,
)

router = APIRouter(prefix="/api/agents/{agent_id}/knowledge", tags=["knowledge"])


@router.get("/files", response_model=list[AgentFileRead])
def list_files(agent_id: uuid.UUID, db: Session = Depends(get_db)) -> list[dict]:
    try:
        return knowledge_service.list_agent_files(db, agent_id)
    except AgentNotFoundError as exc:
        raise _http_error(exc) from exc


@router.post("/files", response_model=AgentFileRead, status_code=status.HTTP_201_CREATED)
def upload_file(
    agent_id: uuid.UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    data = file.file.read()
    try:
        agent_file = knowledge_service.create_agent_file_with_chunks(
            db, agent_id, file.filename or "", data
        )
        return _agent_file_to_response(agent_file)
    except (
        InvalidFileExtension,
        EmptyFile,
        InvalidEncoding,
        DuplicateFileHash,
        FileTooLarge,
        AgentNotFoundError,
    ) as exc:
        raise _http_error(exc) from exc


@router.delete("/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(
    agent_id: uuid.UUID, file_id: uuid.UUID, db: Session = Depends(get_db)
) -> None:
    try:
        knowledge_service.delete_agent_file(db, agent_id, file_id)
    except AgentFileNotFound as exc:
        raise _http_error(exc) from exc


@router.post("/files/{file_id}/reindex", response_model=AgentFileRead)
def reindex_file(
    agent_id: uuid.UUID, file_id: uuid.UUID, db: Session = Depends(get_db)
) -> dict:
    try:
        agent_file = knowledge_service.reindex_agent_file(db, agent_id, file_id)
        return _agent_file_to_response(agent_file)
    except AgentFileNotFound as exc:
        raise _http_error(exc) from exc


@router.get("/chunks", response_model=list[KnowledgeChunkRead])
def list_chunks(
    agent_id: uuid.UUID,
    file_id: uuid.UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> list[KnowledgeChunkRead]:
    try:
        return [
            KnowledgeChunkRead.model_validate(chunk)
            for chunk in knowledge_service.list_agent_chunks(
                db, agent_id, file_id=file_id, limit=limit, offset=offset
            )
        ]
    except (AgentNotFoundError, AgentFileNotFound) as exc:
        raise _http_error(exc) from exc


def _agent_file_to_response(agent_file) -> dict:
    return {
        "id": agent_file.id,
        "agent_id": agent_file.agent_id,
        "file_name": agent_file.file_name,
        "original_file_name": agent_file.original_file_name,
        "size_bytes": agent_file.size_bytes,
        "content_hash": agent_file.content_hash,
        "status": agent_file.status,
        "error_message": agent_file.error_message,
        "chunks_count": len(agent_file.chunks),
        "created_at": agent_file.created_at,
        "updated_at": agent_file.updated_at,
    }


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, InvalidFileExtension):
        return HTTPException(status.HTTP_400_BAD_REQUEST, "Файл должен быть в формате .md")
    if isinstance(exc, EmptyFile):
        return HTTPException(status.HTTP_400_BAD_REQUEST, "Файл пустой")
    if isinstance(exc, InvalidEncoding):
        return HTTPException(status.HTTP_400_BAD_REQUEST, "Файл должен быть в кодировке UTF-8")
    if isinstance(exc, DuplicateFileHash):
        return HTTPException(
            status.HTTP_409_CONFLICT,
            "Файл с таким содержимым уже загружен для этого агента",
        )
    if isinstance(exc, FileTooLarge):
        return HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "Файл слишком большой. Максимальный размер — 2 MiB",
        )
    if isinstance(exc, AgentNotFoundError):
        return HTTPException(status.HTTP_404_NOT_FOUND, "Агент не найден")
    if isinstance(exc, AgentFileNotFound):
        return HTTPException(status.HTTP_404_NOT_FOUND, "Файл базы знаний не найден")
    return HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Неизвестная ошибка")
