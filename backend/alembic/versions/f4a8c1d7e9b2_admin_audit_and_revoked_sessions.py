"""record administrator actions permanently, and sessions ended by signing out

Adds two empty tables; no existing row is read or changed. The database refuses to change
or delete audit entries, whatever the application asks for.

Revision ID: f4a8c1d7e9b2
Revises: e2f7b9c4a6d8
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f4a8c1d7e9b2"
down_revision: Union[str, None] = "e2f7b9c4a6d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "admin_audit_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("target_type", sa.String(30), nullable=True),
        sa.Column("target_id", sa.String(100), nullable=True),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.CheckConstraint("outcome IN ('success', 'unchanged', 'refused', 'failed')", name="ck_admin_audit_outcome"),
    )
    op.execute("""
        CREATE FUNCTION refuse_admin_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'admin_audit_events is append-only';
        END $$
    """)
    op.execute("""
        CREATE TRIGGER admin_audit_events_append_only
        BEFORE UPDATE OR DELETE OR TRUNCATE ON admin_audit_events
        FOR EACH STATEMENT EXECUTE FUNCTION refuse_admin_audit_change()
    """)
    op.create_table(
        "revoked_sessions",
        sa.Column("session_id", sa.String(64), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_revoked_sessions_expires_at", "revoked_sessions", ["expires_at"])


def downgrade() -> None:
    op.drop_table("revoked_sessions")
    op.drop_table("admin_audit_events")
    op.execute("DROP FUNCTION refuse_admin_audit_change()")
