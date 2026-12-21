"""upgrade credits, disputes that pause a plan, chosen locations; Starter is no longer sold

Existing rows change only as follows. Each change is written to billing_migration_changes and
to the log of the migration, and the downgrade takes back exactly these:

* plan: Starter is switched off for new customers. Prices and limits stay as they are.
* coupon: ANNUAL20, and coupons only for annual billing, are switched off. None is deleted.
* usage: the monthly number of reviews no longer contains reviews from Google. It never rises.

New columns are filled for old invoices: base_paise, and disputed_since if a dispute has no
outcome yet. No user, period, amount or payment is changed. Accounts whose running plan was paid
with a disputed payment are paused from now on; they are recorded too (kind "account").

The downgrade drops what only the new version knows: calculated credits, the history, and all but
one dispute per payment. Before that it moves the end of plans that were ended early to the day
they ended, and gives paused plans their time back, so that the old version neither revives nor
shortens a plan.

Revision ID: c4e8b1f6d3a7
Revises: a1c7e3f9b2d4
"""
import logging
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c4e8b1f6d3a7"
down_revision: Union[str, None] = "a1c7e3f9b2d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

logger = logging.getLogger("alembic.runtime.migration")

TIME = sa.DateTime(timezone=True)
NO_OUTCOME = "('open', 'under_review', 'action_required', 'closed')"
#: As Invoice.entitles.
ENTITLES = "{0}.status = 'Paid' AND {0}.verified_at IS NOT NULL AND {0}.dispute_status IS DISTINCT FROM 'lost'"


def _invoice(name: str = "invoice_id") -> sa.Column:
    return sa.Column(name, sa.Integer(), sa.ForeignKey("billing_invoices.id", ondelete="CASCADE"), nullable=False)


def _record(kind: str, select: str) -> None:
    """`select` returns id, name, before and after of the rows that are about to change."""
    op.execute(f"INSERT INTO billing_migration_changes (kind, record_id, name, before, after) SELECT '{kind}', c.* FROM ({select}) c")


def upgrade() -> None:
    # --- New columns and tables
    op.add_column("users", sa.Column("billing_held_since", TIME, nullable=True))
    op.add_column("billing_invoices", sa.Column("base_paise", sa.Integer(), nullable=True))
    op.add_column("billing_invoices", sa.Column("credit_paise", sa.Integer(), server_default="0", nullable=False))
    op.add_column("billing_invoices", sa.Column("extra_seconds", sa.Integer(), server_default="0", nullable=False))
    op.add_column("billing_invoices", sa.Column("location_ids", sa.JSON(), nullable=True))
    op.add_column("billing_invoices", sa.Column("ended_at", TIME, nullable=True))
    op.add_column("billing_invoices", sa.Column("end_reason", sa.String(30), nullable=True))
    op.add_column("billing_invoices", sa.Column("disputed_since", TIME, nullable=True))

    op.create_table(
        "upgrade_credits",
        sa.Column("id", sa.Integer(), primary_key=True),
        _invoice(),
        _invoice("source_invoice_id"),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("value_paise", sa.Integer(), nullable=False),
        sa.Column("remaining_seconds", sa.Integer(), nullable=False),
        sa.Column("total_seconds", sa.Integer(), nullable=False),
        sa.Column("calculated_at", TIME, nullable=False),
        sa.Column("applied_at", TIME, nullable=True),
    )
    op.create_index("ix_upgrade_credits_invoice_id", "upgrade_credits", ["invoice_id"])
    op.create_index(
        "uq_upgrade_credits_used_once", "upgrade_credits", ["source_invoice_id"], unique=True,
        postgresql_where=sa.text("applied_at IS NOT NULL"),
    )

    op.create_table(
        "billing_disputes",
        sa.Column("dispute_id", sa.String(100), primary_key=True),
        _invoice(),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("opened_at", TIME, nullable=False),
        sa.Column("updated_at", TIME, nullable=False),
    )
    op.create_index("ix_billing_disputes_invoice_id", "billing_disputes", ["invoice_id"])

    op.create_table(
        "billing_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("billing_invoices.id", ondelete="CASCADE"), nullable=True),
        sa.Column("occurred_at", TIME, nullable=False),
        sa.Column("event", sa.String(40), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
    )
    op.create_index("ix_billing_history_user_id", "billing_history", ["user_id"])

    # What this migration changed. Ids and codes only, no personal data.
    op.create_table(
        "billing_migration_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("record_id", sa.String(100), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("before", sa.String(30), nullable=False),
        sa.Column("after", sa.String(30), nullable=False),
    )

    # --- New columns of old invoices
    op.execute("""
        UPDATE billing_invoices
        SET base_paise = COALESCE(amount_paise, round(amount * 100)::integer) + round(discount_amount * 100)::integer
    """)
    op.execute("""
        INSERT INTO billing_disputes (dispute_id, invoice_id, status, opened_at, updated_at)
        SELECT dispute_id, id, dispute_status, now(), now() FROM billing_invoices
        WHERE dispute_id IS NOT NULL AND dispute_status IS NOT NULL
        ORDER BY id ON CONFLICT DO NOTHING
    """)
    op.execute(f"""
        UPDATE billing_invoices i SET disputed_since = now()
        WHERE verified_at IS NOT NULL AND EXISTS (
            SELECT 1 FROM billing_disputes d WHERE d.invoice_id = i.id AND d.status IN {NO_OUTCOME})
    """)

    # --- Changes of existing data, each recorded first
    _record("plan", "SELECT id, slug, 'sold', 'renewals only' FROM plans WHERE slug = 'starter' AND is_active")
    op.execute("UPDATE plans SET is_active = false WHERE slug = 'starter' AND is_active")

    annual_only = """is_active AND (code = 'ANNUAL20' OR billing_cycles::jsonb = '["annual"]'::jsonb)"""
    _record("coupon", f"SELECT id, code, 'active', 'off' FROM coupons WHERE {annual_only} ORDER BY code")
    op.execute(f"UPDATE coupons SET is_active = false WHERE {annual_only}")

    _record("usage", """
        SELECT u.business_id::text, u.month::text, u.reviews::text, LEAST(u.reviews, (
            SELECT count(*) FROM reviews r WHERE r.business_id = u.business_id AND r.google_review_id IS NULL
            AND (r.created_at AT TIME ZONE 'UTC') >= u.month
            AND (r.created_at AT TIME ZONE 'UTC') < u.month + interval '1 month'))::text
        FROM monthly_usage u
        WHERE EXISTS (SELECT 1 FROM reviews r WHERE r.business_id = u.business_id AND r.google_review_id IS NOT NULL)
        ORDER BY 1, 2
    """)
    op.execute("DELETE FROM billing_migration_changes WHERE kind = 'usage' AND before = after")
    op.execute("""
        UPDATE monthly_usage u SET reviews = c.after::integer FROM billing_migration_changes c
        WHERE c.kind = 'usage' AND c.record_id = u.business_id::text AND c.name = u.month::text
    """)

    # --- Accounts that are paused from now on: the payment behind the running plan is disputed
    _record("account", f"""
        SELECT user_id::text, 'invoice ' || id, 'running', 'paused' FROM (
            SELECT DISTINCT ON (i.user_id) i.user_id, i.id, i.disputed_since
            FROM billing_invoices i LEFT JOIN plans p ON p.slug = i.plan_slug
            WHERE {ENTITLES.format('i')} AND i.period_start <= now() AND i.period_end > now()
            ORDER BY i.user_id, COALESCE(p.price_inr, 0) DESC, i.period_end DESC, i.id DESC
        ) running WHERE disputed_since IS NOT NULL ORDER BY user_id
    """)

    changes = op.get_bind().execute(sa.text("SELECT kind, record_id, name, before, after FROM billing_migration_changes ORDER BY id")).all()
    logger.info("%s records change their state:", len(changes))
    for change in changes:
        logger.info("  %s %s (%s): %s -> %s", *change)


def downgrade() -> None:
    entitles = ENTITLES + " AND {0}.ended_at IS NULL"
    # Paused plans get their time back, as when a dispute is won.
    op.execute(f"""
        WITH held AS (
            SELECT u.id, COALESCE(u.billing_held_since, (
                SELECT min(GREATEST(i.disputed_since, i.period_start)) FROM billing_invoices i LEFT JOIN plans p ON p.slug = i.plan_slug
                WHERE i.user_id = u.id AND {entitles.format('i')} AND i.disputed_since IS NOT NULL
                AND GREATEST(i.disputed_since, i.period_start) <= now() AND i.period_end > GREATEST(i.disputed_since, i.period_start)
                AND NOT EXISTS (
                    SELECT 1 FROM billing_invoices o JOIN plans q ON q.slug = o.plan_slug
                    WHERE o.user_id = u.id AND {entitles.format('o')} AND q.price_inr > COALESCE(p.price_inr, 0)
                    AND o.period_start <= GREATEST(i.disputed_since, i.period_start)
                    AND o.period_end > GREATEST(i.disputed_since, i.period_start))
            )) AS since FROM users u
        )
        UPDATE billing_invoices i SET
            period_end = i.period_end + (now() - held.since),
            period_start = i.period_start + CASE WHEN i.period_start > held.since THEN now() - held.since ELSE interval '0' END
        FROM held WHERE held.id = i.user_id AND held.since IS NOT NULL AND {entitles.format('i')} AND i.period_end > held.since
    """)
    # The old version does not know that a plan ended early.
    op.execute("""
        UPDATE billing_invoices SET period_start = LEAST(period_start, ended_at), period_end = LEAST(period_end, ended_at)
        WHERE ended_at IS NOT NULL AND period_end > ended_at
    """)

    op.execute("""
        UPDATE plans SET is_active = true FROM billing_migration_changes c WHERE c.kind = 'plan' AND c.record_id = plans.id
    """)
    op.execute("""
        UPDATE coupons SET is_active = true FROM billing_migration_changes c WHERE c.kind = 'coupon' AND c.record_id = coupons.id
    """)
    # Reviews that were added since then stay counted.
    op.execute("""
        UPDATE monthly_usage u SET reviews = u.reviews + c.before::integer - c.after::integer FROM billing_migration_changes c
        WHERE c.kind = 'usage' AND c.record_id = u.business_id::text AND c.name = u.month::text
    """)

    op.drop_table("billing_migration_changes")
    op.drop_table("billing_history")
    op.drop_table("billing_disputes")
    op.drop_table("upgrade_credits")
    for name in ("disputed_since", "end_reason", "ended_at", "location_ids", "extra_seconds", "credit_paise", "base_paise"):
        op.drop_column("billing_invoices", name)
    op.drop_column("users", "billing_held_since")
