"""Создание таблицы agents.

Revision ID: 0001_create_agents
Revises:
Create Date: 2026-05-20

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "0001_create_agents"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("role_prompt", sa.Text(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM("draft", "active", "disabled", name="agent_status"),
            nullable=False,
            server_default="draft",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("code", name="uq_agents_code"),
    )
    op.create_index("ix_agents_code", "agents", ["code"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_agents_code", table_name="agents")
    op.drop_table("agents")
    sa.Enum(name="agent_status").drop(op.get_bind(), checkfirst=True)