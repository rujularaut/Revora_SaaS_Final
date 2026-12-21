"""manual reviews: where they came from, their date, and protection against saving one twice

Adds nullable columns only. No existing row is changed: reviews that were added before have no
known source and keep the date they show today. The downgrade drops the columns and what was
entered in them; the reviews themselves stay.

Revision ID: e5a9c2d7f1b4
Revises: c4e8b1f6d3a7
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "e5a9c2d7f1b4"
down_revision: Union[str, None] = "c4e8b1f6d3a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("reviews", sa.Column("manual_source", sa.String(30), nullable=True))
    op.add_column("reviews", sa.Column("manual_date", sa.Date(), nullable=True))
    op.add_column("reviews", sa.Column("manual_request_id", sa.String(36), nullable=True))
    op.create_unique_constraint("uq_reviews_manual_request", "reviews", ["business_id", "manual_request_id"])
    op.create_check_constraint(
        "ck_reviews_manual", "reviews",
        "(manual_source IS NULL OR manual_source IN "
        "('in_person', 'phone', 'email', 'message', 'feedback_form', 'other')) "
        "AND (google_review_id IS NULL OR "
        "(manual_source IS NULL AND manual_date IS NULL AND manual_request_id IS NULL))",
    )


def downgrade() -> None:
    op.drop_constraint("ck_reviews_manual", "reviews", type_="check")
    op.drop_constraint("uq_reviews_manual_request", "reviews", type_="unique")
    for name in ("manual_request_id", "manual_date", "manual_source"):
        op.drop_column("reviews", name)
