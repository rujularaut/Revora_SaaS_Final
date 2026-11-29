"""rename scale plan display name to pro

Renames ONLY the user-facing plan name of the existing top tier from "Scale" to
"Pro". The slug stays "scale" on purpose:

- users.current_plan_slug and invoices.plan_slug keep referring to "scale"
- resolve_plan() lookups, Razorpay order creation/verification and entitlement
  limits are all keyed on the slug, so existing subscribers are unaffected
- plan id, pricing (INR 9999 / USD 139), limits and features are untouched
- historical invoices keep their original plan_name snapshot

Revision ID: f1c2d3e4a5b6
Revises: d5e6f7a8b9c0
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f1c2d3e4a5b6"
down_revision: Union[str, None] = "d5e6f7a8b9c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _plan_exists() -> bool:
    """The plans table may not exist yet on a brand new database."""
    inspector = sa.inspect(op.get_bind())
    return "plans" in inspector.get_table_names()


def upgrade() -> None:
    if not _plan_exists():
        return
    # Idempotent: only touches the row currently displaying "Scale".
    op.execute(
        sa.text("UPDATE plans SET name = 'Pro' WHERE slug = 'scale' AND name <> 'Pro'")
    )


def downgrade() -> None:
    if not _plan_exists():
        return
    op.execute(
        sa.text("UPDATE plans SET name = 'Scale' WHERE slug = 'scale' AND name <> 'Scale'")
    )