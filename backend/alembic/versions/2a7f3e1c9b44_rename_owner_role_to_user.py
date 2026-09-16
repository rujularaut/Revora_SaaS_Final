"""rename customer role to user

Revision ID: 2a7f3e1c9b44
Revises: 0ad179162ca9
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2a7f3e1c9b44"
down_revision: Union[str, None] = "0ad179162ca9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.text("UPDATE users SET role = 'USER' WHERE role = 'OWNER'"))


def downgrade() -> None:
    op.execute(sa.text("UPDATE users SET role = 'OWNER' WHERE role = 'USER'"))