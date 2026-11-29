"""add razorpay payment fields to billing_invoices

Revision ID: b7d41c9f0a52
Revises: 3b8e4f2d6c55

Phase 1 of the Razorpay integration reuses `billing_invoices` as the pending
payment/order record, so this migration adds the gateway columns plus
NULL-friendly unique indexes on the two Razorpay identifiers.

The pre-existing project state means `billing_invoices` may have been created by
the application's startup (`Base.metadata.create_all`) instead of a migration, so
every statement here is guarded: the table is created in full when missing, and
only the missing columns/indexes are added when it already exists. Existing
invoice rows are never modified or deleted.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b7d41c9f0a52"
down_revision: Union[str, None] = "3b8e4f2d6c55"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "billing_invoices"

# column name -> PostgreSQL type (all nullable so pre-existing rows stay valid)
RAZORPAY_COLUMNS = {
    "razorpay_order_id": "VARCHAR(100)",
    "razorpay_payment_id": "VARCHAR(100)",
    "razorpay_signature": "VARCHAR(255)",
    "razorpay_method": "VARCHAR(50)",
    "error_code": "VARCHAR(100)",
    "error_description": "TEXT",
    "paid_at": "TIMESTAMP WITH TIME ZONE",
    "amount_paise": "INTEGER",
}

# index name -> column name (unique index; PostgreSQL allows repeated NULLs)
UNIQUE_INDEXES = {
    "ix_billing_invoices_razorpay_order_id": "razorpay_order_id",
    "ix_billing_invoices_razorpay_payment_id": "razorpay_payment_id",
}


def _has_table(table_name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table_name)


def _existing_columns(table_name: str) -> set:
    inspector = sa.inspect(op.get_bind())
    return {column["name"] for column in inspector.get_columns(table_name)}


def upgrade() -> None:
    if not _has_table(TABLE):
        # Fresh database: create the table exactly as the ORM model defines it.
        op.create_table(
            TABLE,
            sa.Column("invoice_number", sa.String(length=100), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("business_id", sa.Integer(), nullable=True),
            sa.Column("plan_name", sa.String(length=100), nullable=False),
            sa.Column("plan_slug", sa.String(length=50), nullable=False),
            sa.Column("billing_cycle", sa.String(length=20), nullable=False),
            sa.Column("currency", sa.String(length=10), nullable=False),
            sa.Column("amount", sa.Float(), nullable=False),
            sa.Column("coupon_applied", sa.String(length=50), nullable=True),
            sa.Column("discount_amount", sa.Float(), nullable=False),
            sa.Column("payment_method", sa.String(length=50), nullable=False),
            sa.Column("status", sa.String(length=50), nullable=False),
            sa.Column("receipt_url", sa.String(length=255), nullable=True),
            sa.Column("razorpay_order_id", sa.String(length=100), nullable=True),
            sa.Column("razorpay_payment_id", sa.String(length=100), nullable=True),
            sa.Column("razorpay_signature", sa.String(length=255), nullable=True),
            sa.Column("razorpay_method", sa.String(length=50), nullable=True),
            sa.Column("error_code", sa.String(length=100), nullable=True),
            sa.Column("error_description", sa.Text(), nullable=True),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("amount_paise", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_billing_invoices_id"), TABLE, ["id"], unique=False)
        op.create_index(
            op.f("ix_billing_invoices_invoice_number"), TABLE, ["invoice_number"], unique=True
        )
        op.create_index(op.f("ix_billing_invoices_user_id"), TABLE, ["user_id"], unique=False)
    else:
        existing = _existing_columns(TABLE)
        for column_name, column_type in RAZORPAY_COLUMNS.items():
            if column_name not in existing:
                op.execute(
                    sa.text(f"ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS {column_name} {column_type}")
                )

    for index_name, column_name in UNIQUE_INDEXES.items():
        op.execute(sa.text(f"CREATE UNIQUE INDEX IF NOT EXISTS {index_name} ON {TABLE} ({column_name})"))


def downgrade() -> None:
    if not _has_table(TABLE):
        return

    for index_name in UNIQUE_INDEXES:
        op.execute(sa.text(f"DROP INDEX IF EXISTS {index_name}"))

    existing = _existing_columns(TABLE)
    for column_name in RAZORPAY_COLUMNS:
        if column_name in existing:
            op.execute(sa.text(f"ALTER TABLE {TABLE} DROP COLUMN IF EXISTS {column_name}"))
