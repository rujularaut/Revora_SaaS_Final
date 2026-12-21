"""WhatsApp alerts: explicit opt-in, and a delivery state that makes the alert table an outbox

Nobody is opted in by this migration, so no alert is sent until a customer turns them on.
Alerts from before get a delivery state that is final: "ACCEPTED" if Twilio took the message,
otherwise "UNKNOWN". None of them can be sent (again). Nothing else in existing rows changes.

The downgrade drops the new columns. With the old version, which knows no opt-in, alerts would
be sent to every customer with a number again.

Revision ID: f7b1c3e5a9d2
Revises: e5a9c2d7f1b4
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "f7b1c3e5a9d2"
down_revision: Union[str, None] = "e5a9c2d7f1b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TIME = sa.DateTime(timezone=True)
ALERTS = "whatsapp_review_alerts"


def upgrade() -> None:
    op.add_column("whatsapp_settings", sa.Column("opted_in_phone", sa.String(20), nullable=True))
    op.add_column("whatsapp_settings", sa.Column("opted_in_at", TIME, nullable=True))

    op.add_column(ALERTS, sa.Column("event", sa.String(30), nullable=True))
    op.add_column(ALERTS, sa.Column("delivery_status", sa.String(20), server_default="UNKNOWN", nullable=False))
    op.add_column(ALERTS, sa.Column("attempts", sa.Integer(), server_default="0", nullable=False))
    op.add_column(ALERTS, sa.Column("next_attempt_at", TIME, nullable=True))
    op.add_column(ALERTS, sa.Column("last_attempt_at", TIME, nullable=True))
    op.add_column(ALERTS, sa.Column("delivered_at", TIME, nullable=True))
    op.add_column(ALERTS, sa.Column("error_code", sa.String(40), nullable=True))
    op.execute(f"UPDATE {ALERTS} SET delivery_status = 'ACCEPTED' WHERE sent_at IS NOT NULL")
    # The application always says it itself.
    op.alter_column(ALERTS, "delivery_status", server_default=None)
    op.alter_column(ALERTS, "attempts", server_default=None)

    op.create_unique_constraint("uq_whatsapp_alert_event", ALERTS, ["review_id", "event"])
    op.create_check_constraint(
        "ck_whatsapp_alert_delivery", ALERTS,
        "delivery_status IN ('QUEUED', 'SENDING', 'ACCEPTED', 'DELIVERED', 'FAILED', 'UNKNOWN', 'CANCELLED')",
    )
    op.create_index("ix_whatsapp_alert_delivery", ALERTS, ["delivery_status", "next_attempt_at"])


def downgrade() -> None:
    op.drop_index("ix_whatsapp_alert_delivery", table_name=ALERTS)
    op.drop_constraint("ck_whatsapp_alert_delivery", ALERTS, type_="check")
    op.drop_constraint("uq_whatsapp_alert_event", ALERTS, type_="unique")
    for name in ("error_code", "delivered_at", "last_attempt_at", "next_attempt_at", "attempts", "delivery_status", "event"):
        op.drop_column(ALERTS, name)
    op.drop_column("whatsapp_settings", "opted_in_at")
    op.drop_column("whatsapp_settings", "opted_in_phone")
