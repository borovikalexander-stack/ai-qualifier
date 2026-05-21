"""Pydantic-схемы для базы знаний агента."""
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AgentFileRead(BaseModel):
    """Схема файла базы знаний для REST API."""

    id: uuid.UUID
    agent_id: uuid.UUID
    file_name: str
    original_file_name: str
    size_bytes: int
    content_hash: str
    status: str
    error_message: str | None
    chunks_count: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class KnowledgeChunkRead(BaseModel):
    """Схема фрагмента базы знаний для REST API."""

    id: uuid.UUID
    agent_id: uuid.UUID
    file_id: uuid.UUID
    chunk_index: int
    title: str | None
    heading_path: str | None
    content: str
    char_count: int
    meta: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
