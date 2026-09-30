"""
Revora SaaS — Subscription Models (Engineer 2).
Re-exports Plan and Coupon from app.models.admin to maintain single source of truth for ORM models.
"""

from app.models.admin import Plan, Coupon

__all__ = ["Plan", "Coupon"]
