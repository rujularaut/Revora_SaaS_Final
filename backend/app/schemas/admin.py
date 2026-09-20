"""
Revora SaaS — Admin Dashboard Schemas (Engineer 2).

Response models for the admin monitoring endpoints.
All data is currently **mock** — schemas are locked in so the
frontend team can start building the Admin UI immediately.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserListResponse(BaseModel):
    """A user record as seen by the admin dashboard."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    is_active: bool
    created_at: datetime


class BusinessListResponse(BaseModel):
    """A business record as seen by the admin dashboard."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    owner_email: str
    location_count: int
    subscription_plan: str | None
    is_active: bool
    created_at: datetime


class AdminStatsResponse(BaseModel):
    """High-level platform statistics for the admin dashboard."""

    total_users: int
    total_businesses: int
    active_subscriptions: int
    monthly_revenue_inr: int  # in paise
