"""Tablas iniciales: messages y locations

Revision ID: 0001
Revises:
Create Date: 2026-11-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MESSAGE_STATUS_VALUES = ("received", "processing", "not_tourism", "qc_failed", "sent", "failed")


def timestamp_columns() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    message_status = postgresql.ENUM(*MESSAGE_STATUS_VALUES, name="message_status")

    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("wamid", sa.String(255), nullable=False),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("status", message_status, server_default="received", nullable=False),
        sa.Column("location", sa.String(120), nullable=True),
        sa.Column("video_url", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        *timestamp_columns(),
    )
    op.create_index("ix_messages_wamid", "messages", ["wamid"], unique=True)

    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("state", sa.String(100), nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("keywords_pexels", sa.JSON(), server_default="[]", nullable=False),
        *timestamp_columns(),
    )
    op.create_index("ix_locations_state", "locations", ["state"])


def downgrade() -> None:
    op.drop_index("ix_locations_state", table_name="locations")
    op.drop_table("locations")
    op.drop_index("ix_messages_wamid", table_name="messages")
    op.drop_table("messages")
    postgresql.ENUM(name="message_status").drop(op.get_bind(), checkfirst=True)
