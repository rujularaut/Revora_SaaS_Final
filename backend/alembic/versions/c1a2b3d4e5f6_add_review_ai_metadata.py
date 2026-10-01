"""add nullable AI and sentiment metadata to reviews"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c1a2b3d4e5f6"
down_revision: Union[str, None] = "b7d41c9f0a52"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


COLUMNS = (
    ("ai_engine", sa.String(length=50)),
    ("ai_model", sa.String(length=100)),
    ("ai_tone", sa.String(length=50)),
    ("ai_status", sa.String(length=50)),
    ("ai_generated_at", sa.DateTime(timezone=True)),
    ("sentiment_source", sa.String(length=50)),
    ("sentiment_score", sa.Float()),
    ("sentiment_confidence", sa.Float()),
)


def _existing_columns() -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns("reviews")}


def upgrade() -> None:
    existing = _existing_columns()
    for name, column_type in COLUMNS:
        if name not in existing:
            op.add_column("reviews", sa.Column(name, column_type, nullable=True))


def downgrade() -> None:
    existing = _existing_columns()
    for name, _column_type in reversed(COLUMNS):
        if name in existing:
            op.drop_column("reviews", name)