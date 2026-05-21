"""REST API для управления агентами."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.agent import AgentCreate, AgentRead, AgentUpdate
from app.services import agent_service
from app.services.agent_service import AgentCodeConflictError, AgentNotFoundError

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("", response_model=list[AgentRead])
def list_agents(db: Session = Depends(get_db)) -> list[AgentRead]:
    return [AgentRead.model_validate(a) for a in agent_service.list_agents(db)]


@router.get("/{agent_id}", response_model=AgentRead)
def get_agent(agent_id: uuid.UUID, db: Session = Depends(get_db)) -> AgentRead:
    try:
        return AgentRead.model_validate(agent_service.get_agent(db, agent_id))
    except AgentNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Агент не найден") from exc


@router.post("", response_model=AgentRead, status_code=status.HTTP_201_CREATED)
def create_agent(payload: AgentCreate, db: Session = Depends(get_db)) -> AgentRead:
    try:
        return AgentRead.model_validate(agent_service.create_agent(db, payload))
    except AgentCodeConflictError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Агент с таким кодом уже существует"
        ) from exc


@router.patch("/{agent_id}", response_model=AgentRead)
def update_agent(
    agent_id: uuid.UUID, payload: AgentUpdate, db: Session = Depends(get_db)
) -> AgentRead:
    try:
        return AgentRead.model_validate(agent_service.update_agent(db, agent_id, payload))
    except AgentNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Агент не найден") from exc
    except AgentCodeConflictError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Агент с таким кодом уже существует"
        ) from exc


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(agent_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    try:
        agent_service.delete_agent(db, agent_id)
    except AgentNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Агент не найден") from exc
