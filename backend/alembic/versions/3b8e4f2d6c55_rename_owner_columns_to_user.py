"""rename ownership columns to user terminology

Revision ID: 3b8e4f2d6c55
Revises: 2a7f3e1c9b44
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3b8e4f2d6c55"
down_revision: Union[str, None] = "2a7f3e1c9b44"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table_name: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    return {column["name"] for column in inspector.get_columns(table_name)}


def upgrade() -> None:
    business_columns = _columns("businesses")
    if "owner_id" in business_columns and "user_id" not in business_columns:
        op.drop_index("ix_businesses_owner_id", table_name="businesses")
        op.alter_column("businesses", "owner_id", new_column_name="user_id")
        op.create_index("ix_businesses_user_id", "businesses", ["user_id"], unique=False)

    review_columns = _columns("reviews")
    if "owner_action" in review_columns and "user_action" not in review_columns:
        op.alter_column("reviews", "owner_action", new_column_name="user_action")


def downgrade() -> None:
    business_columns = _columns("businesses")
    if "user_id" in business_columns and "owner_id" not in business_columns:
        op.drop_index("ix_businesses_user_id", table_name="businesses")
        op.alter_column("businesses", "user_id", new_column_name="owner_id")
        op.create_index("ix_businesses_owner_id", "businesses", ["owner_id"], unique=False)

    review_columns = _columns("reviews")
    if "user_action" in review_columns and "owner_action" not in review_columns:
        op.alter_column("reviews", "user_action", new_column_name="owner_action")