"""Pydantic-схемы для данных квалификации заявки."""
from pydantic import BaseModel, ConfigDict


class LeadUpdate(BaseModel):
    """Данные заявки, которые агент извлекает из тестового диалога."""

    client_name: str | None = None
    phone: str | None = None
    city: str | None = None
    service: str | None = None
    budget: str | None = None
    comment: str | None = None

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)
