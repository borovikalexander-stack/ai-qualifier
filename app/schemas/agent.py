"""Pydantic-схемы для агента."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.agent import AgentStatus


class AgentBase(BaseModel):
    """Общие поля агента."""

    name: str = Field(..., min_length=1, max_length=255)
    code: str = Field(..., min_length=1, max_length=100)
    role_prompt: str = Field(..., min_length=1)
    status: AgentStatus = AgentStatus.draft


class AgentCreate(AgentBase):
    """Схема создания агента."""


class AgentUpdate(BaseModel):
    """Схема частичного обновления агента."""

    name: str | None = Field(None, min_length=1, max_length=255)
    code: str | None = Field(None, min_length=1, max_length=100)
    role_prompt: str | None = Field(None, min_length=1)
    status: AgentStatus | None = None


class AgentRead(AgentBase):
    """Схема для отдачи агента наружу."""

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
