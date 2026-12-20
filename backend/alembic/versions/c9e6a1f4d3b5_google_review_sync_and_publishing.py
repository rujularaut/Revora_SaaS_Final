"""columns and constraints for synchronizing Google reviews and publishing replies

Only adds nullable columns and constraints: no existing row is changed.

Revision ID: c9e6a1f4d3b5
Revises: b8d5f0e3c2a4
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c9e6a1f4d3b5"
down_revision: Union[str, None] = "b8d5f0e3c2a4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TIMESTAMP = sa.DateTime(timezone=True)

REVIEW_COLUMNS = (
    ("google_location_name", sa.String(100)),
    ("google_review_id", sa.String(255)),
    ("google_created_at", TIMESTAMP),
    ("google_updated_at", TIMESTAMP),
    ("google_synced_at", TIMESTAMP),
    ("google_removed_at", TIMESTAMP),
    ("google_reply_text", sa.Text()),
    ("google_reply_updated_at", TIMESTAMP),
    ("google_reply_state", sa.String(20)),
    ("google_reply_violation", sa.String(100)),
    ("google_posting_attempted_at", TIMESTAMP),
    ("google_posting_error", sa.String(50)),
    ("google_posting_user_id", sa.Integer()),
)

LINK_COLUMNS = (
    ("reviews_sync_started_at", TIMESTAMP),
    ("reviews_sync_finished_at", TIMESTAMP),
    ("reviews_synced_at", TIMESTAMP),
    ("reviews_sync_error", sa.String(50)),
)

# Same names and text as in app/models/review.py and app/models/google.py.
REVIEW_CHECKS = {
    "ck_reviews_rating": "rating BETWEEN 1 AND 5",
    "ck_reviews_google_identity": (
        "(google_review_id IS NULL AND google_location_name IS NULL AND google_created_at IS NULL "
        "AND google_updated_at IS NULL AND google_synced_at IS NULL AND google_removed_at IS NULL "
        "AND google_reply_text IS NULL) OR "
        "(google_review_id <> '' AND google_location_name ~ '^locations/[0-9]+$' "
        "AND google_review_id IS NOT NULL AND google_location_name IS NOT NULL "
        "AND google_created_at IS NOT NULL AND google_updated_at IS NOT NULL AND google_synced_at IS NOT NULL)"
    ),
    "ck_reviews_google_reply": (
        "(google_reply_text IS NOT NULL OR (google_reply_updated_at IS NULL AND google_reply_state IS NULL)) "
        "AND (google_reply_state IS NULL OR google_reply_state IN ('PENDING', 'APPROVED', 'REJECTED')) "
        "AND (google_reply_violation IS NULL OR google_reply_state IS NOT DISTINCT FROM 'REJECTED')"
    ),
    "ck_reviews_google_posting": (
        "google_posting_status IN ('NOT_CONNECTED', 'NOT_AVAILABLE') "
        "OR (google_posting_status IN ('PENDING', 'POSTED', 'FAILED') "
        "AND google_review_id IS NOT NULL AND google_posting_attempted_at IS NOT NULL)"
    ),
}

LINK_CHECKS = {
    "ck_google_link_reviews_sync": (
        "(reviews_sync_finished_at IS NULL OR reviews_sync_started_at IS NOT NULL) "
        "AND (reviews_sync_error IS NULL OR reviews_sync_finished_at IS NOT NULL)"
    ),
}


def upgrade() -> None:
    for name, type_ in REVIEW_COLUMNS:
        op.add_column("reviews", sa.Column(name, type_, nullable=True))
    for name, type_ in LINK_COLUMNS:
        op.add_column("google_location_links", sa.Column(name, type_, nullable=True))

    op.create_foreign_key(
        "fk_reviews_google_posting_user", "reviews", "users", ["google_posting_user_id"], ["id"], ondelete="SET NULL"
    )
    op.create_unique_constraint(
        "uq_reviews_google_review", "reviews", ["business_id", "google_location_name", "google_review_id"]
    )
    op.create_index("ix_reviews_business_google_created", "reviews", ["business_id", "google_created_at"])
    for name, condition in REVIEW_CHECKS.items():
        op.create_check_constraint(name, "reviews", condition)
    for name, condition in LINK_CHECKS.items():
        op.create_check_constraint(name, "google_location_links", condition)

    # A review or link can only point to a location of its own business.
    op.create_unique_constraint("uq_locations_id_business", "locations", ["id", "business_id"])
    for table in ("reviews", "google_location_links"):
        op.drop_constraint(f"{table}_location_id_fkey", table, type_="foreignkey")
        op.create_foreign_key(
            f"fk_{table}_location_business", table, "locations",
            ["location_id", "business_id"], ["id", "business_id"], ondelete="CASCADE",
        )


def downgrade() -> None:
    """Loses what was read from Google; the reviews themselves stay."""
    for table in ("reviews", "google_location_links"):
        op.drop_constraint(f"fk_{table}_location_business", table, type_="foreignkey")
        op.create_foreign_key(
            f"{table}_location_id_fkey", table, "locations", ["location_id"], ["id"], ondelete="CASCADE"
        )
    op.drop_constraint("uq_locations_id_business", "locations", type_="unique")

    for name in LINK_CHECKS:
        op.drop_constraint(name, "google_location_links", type_="check")
    for name in REVIEW_CHECKS:
        op.drop_constraint(name, "reviews", type_="check")
    op.drop_index("ix_reviews_business_google_created", table_name="reviews")
    op.drop_constraint("uq_reviews_google_review", "reviews", type_="unique")
    op.drop_constraint("fk_reviews_google_posting_user", "reviews", type_="foreignkey")

    for name, _ in LINK_COLUMNS:
        op.drop_column("google_location_links", name)
    for name, _ in REVIEW_COLUMNS:
        op.drop_column("reviews", name)
