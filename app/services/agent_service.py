"""Сервисный слой для управления агентами."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.schemas.agent import AgentCreate, AgentUpdate


class AgentNotFoundError(Exception):
    """Агент не найден."""


class AgentCodeConflictError(Exception):
    """Агент с таким code уже существует."""


def list_agents(db: Session) -> list[Agent]:
    """Возвращает список всех агентов, отсортированных по дате создания."""
    stmt = select(Agent).order_by(Agent.created_at.desc())
    return list(db.scalars(stmt).all())


def get_agent(db: Session, agent_id: uuid.UUID) -> Agent:
    """Возвращает агента по идентификатору или бросает AgentNotFoundError."""
    agent = db.get(Agent, agent_id)
    if agent is None:
        raise AgentNotFoundError(str(agent_id))
    return agent


def _ensure_code_unique(db: Session, code: str, exclude_id: uuid.UUID | None = None) -> None:
    stmt = select(Agent).where(Agent.code == code)
    if exclude_id is not None:
        stmt = stmt.where(Agent.id != exclude_id)
    if db.scalar(stmt) is not None:
        raise AgentCodeConflictError(code)


def create_agent(db: Session, payload: AgentCreate) -> Agent:
    """Создаёт нового агента."""
    _ensure_code_unique(db, payload.code)
    agent = Agent(
        name=payload.name,
        code=payload.code,
        role_prompt=payload.role_prompt,
        status=payload.status,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def update_agent(db: Session, agent_id: uuid.UUID, payload: AgentUpdate) -> Agent:
    """Частично обновляет агента."""
    agent = get_agent(db, agent_id)
    data = payload.model_dump(exclude_unset=True)
    if "code" in data and data["code"] != agent.code:
        _ensure_code_unique(db, data["code"], exclude_id=agent.id)
    for field, value in data.items():
        setattr(agent, field, value)
    db.commit()
    db.refresh(agent)
    return agent


def delete_agent(db: Session, agent_id: uuid.UUID) -> None:
    """Удаляет агента."""
    agent = get_agent(db, agent_id)
    db.delete(agent)
    db.commit()
