"""add whatsapp review approval flow

Revision ID: d5e6f7a8b9c0
Revises: c1a2b3d4e5f6
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d5e6f7a8b9c0"
down_revision: Union[str, None] = "c1a2b3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table: str) -> set:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {c["name"] for c in inspector.get_columns(table)}


def upgrade() -> None:
    # 1. Correlates an outbound WhatsApp alert with the exact review it belongs to.
    op.create_table(
        "whatsapp_review_alerts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("review_id", sa.Integer(), nullable=False),
        sa.Column("business_id", sa.Integer(), nullable=False),
        sa.Column("recipient_phone", sa.String(length=50), nullable=False),
        sa.Column("alert_state", sa.String(length=30), nullable=False),
        sa.Column("twilio_message_sid", sa.String(length=64), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["review_id"], ["reviews.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_whatsapp_review_alerts_review_id"), "whatsapp_review_alerts", ["review_id"], unique=False)
    op.create_index(op.f("ix_whatsapp_review_alerts_business_id"), "whatsapp_review_alerts", ["business_id"], unique=False)
    op.create_index(op.f("ix_whatsapp_review_alerts_recipient_phone"), "whatsapp_review_alerts", ["recipient_phone"], unique=False)
    op.create_index(op.f("ix_whatsapp_review_alerts_alert_state"), "whatsapp_review_alerts", ["alert_state"], unique=False)
    op.create_index(op.f("ix_whatsapp_review_alerts_id"), "whatsapp_review_alerts", ["id"], unique=False)
    # Inbound lookup is always "newest alert for this phone in this state".
    op.create_index("ix_whatsapp_alert_phone_state", "whatsapp_review_alerts", ["recipient_phone", "alert_state"], unique=False)

    # 2. Review lifecycle columns. google_posting_status defaults to NOT_CONNECTED and
    #    is never set to POSTED until the Google Business Profile API is integrated.
    existing = _columns("reviews")
    if "whatsapp_action" not in existing:
        op.add_column("reviews", sa.Column("whatsapp_action", sa.String(length=20), nullable=True))
    if "action_status" not in existing:
        op.add_column(
            "reviews",
            sa.Column("action_status", sa.String(length=20), nullable=False, server_default="WAITING"),
        )
    if "google_posting_status" not in existing:
        op.add_column(
            "reviews",
            sa.Column(
                "google_posting_status",
                sa.String(length=30),
                nullable=False,
                server_default="NOT_CONNECTED",
            ),
        )


def downgrade() -> None:
    existing = _columns("reviews")
    for column in ("google_posting_status", "action_status", "whatsapp_action"):
        if column in existing:
            op.drop_column("reviews", column)

    op.drop_index("ix_whatsapp_alert_phone_state", table_name="whatsapp_review_alerts")
    for index in (
        "ix_whatsapp_review_alerts_id",
        "ix_whatsapp_review_alerts_alert_state",
        "ix_whatsapp_review_alerts_recipient_phone",
        "ix_whatsapp_review_alerts_business_id",
        "ix_whatsapp_review_alerts_review_id",
    ):
        op.drop_index(index, table_name="whatsapp_review_alerts")
    op.drop_table("whatsapp_review_alerts")