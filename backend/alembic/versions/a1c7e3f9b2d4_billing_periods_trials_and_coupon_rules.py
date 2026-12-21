"""paid periods, one trial per person, enforceable coupon rules, payment events

* Payments that Razorpay had confirmed get the period they paid for. Nobody loses access that
  is still running, and invoices without a payment stay marked as such.
* Trials keep their end date. The contact data of existing accounts is remembered as hashes,
  so that a new signup does not start another trial.
* Coupons: the free text in valid_till becomes a date. A coupon whose terms are unclear is
  switched off, never deleted: FOUNDER100 and SCALEFAST, one with a text that is no date, and
  one with an impossible percentage.

Revision ID: a1c7e3f9b2d4
Revises: f4a8c1d7e9b2
"""
import hashlib
import re
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a1c7e3f9b2d4"
down_revision: Union[str, None] = "f4a8c1d7e9b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TIME = sa.DateTime(timezone=True)
INVOICE_COLUMNS = {
    "verified_at": TIME, "amount_paid_paise": sa.Integer(), "dispute_id": sa.String(100),
    "dispute_status": sa.String(30), "period_start": TIME, "period_end": TIME,
}
COUPON_COLUMNS = {
    "discount_amount_inr": sa.Integer(), "valid_until": sa.Date(), "max_uses": sa.Integer(),
    "max_uses_per_user": sa.Integer(), "plan_slugs": sa.JSON(), "billing_cycles": sa.JSON(),
}


def _last_day(text: str):
    for pattern in ("%d %b %Y", "%d %B %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), pattern).date()
        except ValueError:
            pass
    return None


def _identifiers(email: str, phone):
    """As in app/core/trials.py."""
    name, _, domain = email.strip().lower().rpartition("@")
    name = name.split("+")[0]
    if domain in ("gmail.com", "googlemail.com"):
        name, domain = name.replace(".", ""), "gmail.com"
    values = [f"trial:email:{name}@{domain}"]
    digits = re.sub(r"\D", "", phone or "")
    if digits:
        values.append("trial:phone:+" + digits.removeprefix("00"))
    return [hashlib.sha256(value.encode()).hexdigest() for value in values]


def upgrade() -> None:
    connection = op.get_bind()

    # --- Payments and periods
    for name, type_ in INVOICE_COLUMNS.items():
        op.add_column("billing_invoices", sa.Column(name, type_, nullable=True))
    op.add_column("billing_invoices", sa.Column("amount_refunded_paise", sa.Integer(), server_default="0", nullable=False))
    op.execute("""
        UPDATE billing_invoices SET
            verified_at = COALESCE(paid_at, created_at),
            paid_at = COALESCE(paid_at, created_at),
            amount_paid_paise = COALESCE(amount_paise, round(amount * 100)::integer),
            period_start = COALESCE(paid_at, created_at),
            period_end = COALESCE(paid_at, created_at) + CASE billing_cycle WHEN 'annual' THEN interval '365 days' ELSE interval '30 days' END
        WHERE status = 'Paid' AND razorpay_payment_id IS NOT NULL AND razorpay_signature IS NOT NULL
    """)
    op.create_table(
        "payment_events",
        sa.Column("event_id", sa.String(100), primary_key=True),
        sa.Column("event", sa.String(60), nullable=False),
        sa.Column("payment_id", sa.String(100), nullable=True),
        sa.Column("outcome", sa.String(40), nullable=False),
        sa.Column("received_at", TIME, nullable=False),
    )
    op.create_index("ix_payment_events_payment_id", "payment_events", ["payment_id"])
    op.create_table(
        "monthly_usage",
        sa.Column("business_id", sa.Integer(), sa.ForeignKey("businesses.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("month", sa.Date(), primary_key=True),
        sa.Column("reviews", sa.Integer(), nullable=False),
    )

    # --- Trials
    op.add_column("users", sa.Column("trial_ends_at", TIME, nullable=True))
    op.execute("""
        UPDATE users SET trial_ends_at = CASE
            WHEN subscription_status IS DISTINCT FROM 'active' AND subscription_renews_at IS NOT NULL THEN subscription_renews_at
            ELSE created_at + interval '14 days' END
    """)
    claims = op.create_table(
        "trial_claims",
        sa.Column("identifier", sa.String(64), primary_key=True),
        sa.Column("trial_ends_at", TIME, nullable=False),
    )
    earliest = {}
    for email, phone, ends_at in connection.execute(sa.text("SELECT email, phone, trial_ends_at FROM users")):
        for identifier in _identifiers(email, phone):
            earliest[identifier] = min(ends_at, earliest.get(identifier, ends_at))
    if earliest:
        op.bulk_insert(claims, [{"identifier": i, "trial_ends_at": e} for i, e in earliest.items()])

    # --- Coupons
    for name, type_ in COUPON_COLUMNS.items():
        op.add_column("coupons", sa.Column(name, type_, nullable=True))
    op.add_column("coupons", sa.Column("discount_type", sa.String(10), server_default="percent", nullable=False))
    op.add_column("coupons", sa.Column("first_purchase_only", sa.Boolean(), server_default=sa.false(), nullable=False))
    for id_, valid_till in connection.execute(sa.text("SELECT id, valid_till FROM coupons")).all():
        last_day = _last_day(valid_till or "")
        unclear = last_day is None and (valid_till or "").strip() != ""
        connection.execute(
            sa.text("UPDATE coupons SET valid_until = :day, is_active = is_active AND NOT :unclear WHERE id = :id"),
            {"day": last_day, "unclear": unclear, "id": id_},
        )
    op.execute("UPDATE coupons SET is_active = false WHERE discount_percent NOT BETWEEN 1 AND 99 OR code IN ('FOUNDER100', 'SCALEFAST')")
    # What the text of these two always said, and what was never checked.
    op.execute("""UPDATE coupons SET billing_cycles = '["monthly"]', first_purchase_only = true WHERE code = 'WELCOME50'""")
    op.execute("""UPDATE coupons SET billing_cycles = '["annual"]' WHERE code = 'ANNUAL20'""")


def downgrade() -> None:
    op.drop_column("coupons", "first_purchase_only")
    op.drop_column("coupons", "discount_type")
    for name in COUPON_COLUMNS:
        op.drop_column("coupons", name)
    op.drop_table("trial_claims")
    op.drop_column("users", "trial_ends_at")
    op.drop_table("monthly_usage")
    op.drop_table("payment_events")
    op.drop_column("billing_invoices", "amount_refunded_paise")
    for name in INVOICE_COLUMNS:
        op.drop_column("billing_invoices", name)
