"""remember handled webhook messages, so that a repeated delivery has no effect

Adds one empty table; no existing row is read or changed.

Revision ID: e2f7b9c4a6d8
Revises: c9e6a1f4d3b5
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "e2f7b9c4a6d8"
down_revision: Union[str, None] = "c9e6a1f4d3b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "webhook_messages",
        sa.Column("message_id", sa.String(64), primary_key=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("webhook_messages")
