"""complete the schema so Alembic alone can build it; add revocable sessions

Until now offers, support_tickets and several columns were created by application
startup code, not by a migration. They are added here only where missing, because
databases that were used before already have them.

Revision ID: b8d5f0e3c2a4
Revises: a7c4e9d2b1f3
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b8d5f0e3c2a4"
down_revision: Union[str, None] = "a7c4e9d2b1f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list:
    return [
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())

    if "support_tickets" not in tables:
        op.create_table(
            "support_tickets",
            *_timestamps(),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("business_id", sa.Integer(), sa.ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True),
            sa.Column("subject", sa.String(255), nullable=False),
            sa.Column("category", sa.String(100), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("priority", sa.String(50), nullable=False),
            sa.Column("status", sa.String(50), nullable=False),
            sa.Column("user_email", sa.String(255), nullable=True),
        )
        op.create_index("ix_support_tickets_id", "support_tickets", ["id"])
        op.create_index("ix_support_tickets_user_id", "support_tickets", ["user_id"])

    if "offers" not in tables:
        op.create_table(
            "offers",
            *_timestamps(),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("description", sa.String(1000), nullable=True),
            sa.Column("discount", sa.String(100), nullable=False),
            sa.Column("code", sa.String(50), nullable=False),
            sa.Column("valid_until", sa.String(100), nullable=True),
            sa.Column("platform", sa.String(50), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=True),
            sa.Column("business_id", sa.Integer(), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        )
        op.create_index("ix_offers_id", "offers", ["id"])
        op.create_index("ix_offers_code", "offers", ["code"])
        op.create_index("ix_offers_is_active", "offers", ["is_active"])

    user_columns = {c["name"] for c in inspector.get_columns("users")}
    for column in (
        sa.Column("current_plan_slug", sa.String(50), nullable=True),
        sa.Column("billing_cycle", sa.String(20), nullable=True),
        sa.Column("subscription_status", sa.String(50), nullable=True),
        sa.Column("subscription_renews_at", sa.DateTime(timezone=True), nullable=True),
    ):
        if column.name not in user_columns:
            op.add_column("users", column)

    if "alert_template" not in {c["name"] for c in inspector.get_columns("whatsapp_settings")}:
        op.add_column("whatsapp_settings", sa.Column("alert_template", sa.Text(), nullable=True))

    # Startup code added these as nullable where the app ran before its migration did.
    for column, default in (("action_status", "WAITING"), ("google_posting_status", "NOT_CONNECTED")):
        op.execute(f"UPDATE reviews SET {column} = '{default}' WHERE {column} IS NULL")
        op.alter_column("reviews", column, nullable=False)

    # A random value per user; existing sessions do not carry it, so everyone signs in once.
    op.add_column("users", sa.Column("session_key", sa.String(64), nullable=True))
    op.execute("UPDATE users SET session_key = replace(gen_random_uuid()::text, '-', '')")
    op.alter_column("users", "session_key", nullable=False)


def downgrade() -> None:
    # The other objects stay: they hold data, and may be older than this migration.
    op.drop_column("users", "session_key")
