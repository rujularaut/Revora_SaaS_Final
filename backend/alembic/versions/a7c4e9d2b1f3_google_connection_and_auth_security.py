"""google business profile connection, phone verification and rate limiting

Also corrects locations.status: every row was created as "Connected" although no
Google integration existed, so no existing location can really be connected.

Revision ID: a7c4e9d2b1f3
Revises: f1c2d3e4a5b6
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a7c4e9d2b1f3"
down_revision: Union[str, None] = "f1c2d3e4a5b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list:
    return [
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _fk(name: str, target: str, **kwargs) -> sa.Column:
    return sa.Column(name, sa.Integer(), sa.ForeignKey(f"{target}.id", ondelete="CASCADE"), nullable=False, **kwargs)


def upgrade() -> None:
    # The app runs metadata.create_all on startup, so a database whose backend was
    # started before this migration already has these tables in identical form.
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    if "google_connections" not in existing:
        op.create_table(
            "google_connections",
            *_timestamps(),
            _fk("business_id", "businesses", unique=True),
            sa.Column("google_subject", sa.String(255), nullable=False),
            sa.Column("google_email", sa.String(255), nullable=True),
            sa.Column("refresh_token_encrypted", sa.Text(), nullable=False),
            sa.Column("access_token_encrypted", sa.Text(), nullable=False),
            sa.Column("access_token_expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("refresh_token_expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("scopes", sa.Text(), nullable=False),
            sa.Column("status", sa.String(30), nullable=False),
            sa.Column("status_reason", sa.String(50), nullable=True),
            sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_google_connections_id", "google_connections", ["id"])
        op.create_index("ix_google_connections_google_subject", "google_connections", ["google_subject"])

    if "google_location_links" not in existing:
        op.create_table(
            "google_location_links",
            *_timestamps(),
            _fk("business_id", "businesses"),
            _fk("connection_id", "google_connections"),
            _fk("location_id", "locations", unique=True),
            sa.Column("google_account_name", sa.String(100), nullable=False),
            sa.Column("google_location_name", sa.String(100), nullable=False),
            sa.Column("title", sa.String(255), nullable=False),
            sa.UniqueConstraint("business_id", "google_location_name", name="uq_google_link_business_location"),
        )
        op.create_index("ix_google_location_links_id", "google_location_links", ["id"])
        op.create_index("ix_google_location_links_connection_id", "google_location_links", ["connection_id"])

    if "google_oauth_states" not in existing:
        op.create_table(
            "google_oauth_states",
            *_timestamps(),
            sa.Column("state_hash", sa.String(64), unique=True, nullable=False),
            _fk("user_id", "users"),
            _fk("business_id", "businesses"),
            sa.Column("code_verifier_encrypted", sa.Text(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_google_oauth_states_id", "google_oauth_states", ["id"])
        op.create_index("ix_google_oauth_states_user_id", "google_oauth_states", ["user_id"])

    if "phone_verifications" not in existing:
        op.create_table(
            "phone_verifications",
            *_timestamps(),
            sa.Column("phone", sa.String(20), unique=True, nullable=False),
            sa.Column("code_hash", sa.String(64), nullable=True),
            sa.Column("attempts", sa.Integer(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("proof_hash", sa.String(64), nullable=True),
        )
        op.create_index("ix_phone_verifications_id", "phone_verifications", ["id"])

    if "rate_limit_counters" not in existing:
        op.create_table(
            "rate_limit_counters",
            sa.Column("key", sa.String(64), primary_key=True),
            sa.Column("count", sa.Integer(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_rate_limit_counters_expires_at", "rate_limit_counters", ["expires_at"])

    # Rows with a real link (backend started and used before migrating) keep their status.
    op.execute(
        "UPDATE locations SET status = 'Not connected' "
        "WHERE id NOT IN (SELECT location_id FROM google_location_links)"
    )


def downgrade() -> None:
    for table in (
        "rate_limit_counters",
        "phone_verifications",
        "google_oauth_states",
        "google_location_links",
        "google_connections",
    ):
        op.drop_table(table)
    op.execute("UPDATE locations SET status = 'Connected'")
