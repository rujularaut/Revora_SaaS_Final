import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.core.database import get_db
from app.core.razorpay_client import (
    RazorpayError,
    RazorpayNotConfiguredError,
    RazorpaySDKUnavailableError,
    create_razorpay_order,
    fetch_razorpay_payment,
    get_razorpay_key_id,
    verify_razorpay_signature,
)
from app.routers.auth import get_current_user
from app.models.user import User
from app.models.admin import Plan, Coupon
from app.models.billing import Invoice
from app.routers.plans import ensure_plans_exist

router = APIRouter(prefix="/billing", tags=["Billing"])

# Phase 1: Razorpay settlement is INR-only for every user, regardless of the
# localized (USD) prices still shown on the plan cards.
RAZORPAY_CURRENCY = "INR"
ANNUAL_MONTHS = 12
ANNUAL_DISCOUNT_FACTOR = 0.8
MONTHLY_RENEWAL_DAYS = 30
ANNUAL_RENEWAL_DAYS = 365
VALID_BILLING_CYCLES = ("monthly", "annual")

INVOICE_STATUS_CREATED = "created"
INVOICE_STATUS_PAID = "Paid"
INVOICE_STATUS_FAILED = "failed"


class PaymentError(HTTPException):
    """
    HTTPException that carries a stable, machine-readable error `code`.

    `main.py`'s HTTPException handler already understands a dict `detail`
    (`{"detail", "code", "fields"}`), which is exactly what the frontend consumes.
    """

    def __init__(self, status_code: int, code: str, detail: str, fields: Any = None):
        super().__init__(
            status_code=status_code,
            detail={"detail": detail, "code": code, "fields": fields},
        )


def razorpay_http_error(exc: Exception) -> PaymentError:
    """Map a Razorpay helper failure onto a stable API error."""
    if isinstance(exc, RazorpayNotConfiguredError):
        return PaymentError(
            status.HTTP_503_SERVICE_UNAVAILABLE, "RAZORPAY_NOT_CONFIGURED", str(exc)
        )
    if isinstance(exc, RazorpaySDKUnavailableError):
        return PaymentError(
            status.HTTP_503_SERVICE_UNAVAILABLE, "RAZORPAY_SDK_UNAVAILABLE", str(exc)
        )
    return PaymentError(
        status.HTTP_502_BAD_GATEWAY,
        "RAZORPAY_ORDER_FAILED",
        f"Razorpay could not create the order: {exc}",
    )


class SubscribeRequest(BaseModel):
    plan_slug: str = Field(min_length=1)
    billing_cycle: str = Field(default="monthly")  # "monthly" or "annual"
    coupon_code: Optional[str] = None
    payment_method: Optional[str] = "Razorpay / Card"


class InvoiceResponse(BaseModel):
    id: int
    invoice_number: str
    plan_name: str
    plan_slug: str
    billing_cycle: str
    currency: str
    amount: float
    amount_paise: Optional[int] = None
    discount_amount: float
    coupon_applied: Optional[str] = None
    payment_method: str
    status: str
    created_at: datetime
    # Razorpay fields (Phase 1) - optional, so pre-existing invoices stay compatible
    razorpay_order_id: Optional[str] = None
    razorpay_payment_id: Optional[str] = None
    razorpay_method: Optional[str] = None
    paid_at: Optional[datetime] = None
    error_code: Optional[str] = None
    error_description: Optional[str] = None

    class Config:
        from_attributes = True


class SubscriptionStatusResponse(BaseModel):
    current_plan_slug: str
    plan_name: str
    billing_cycle: str
    subscription_status: str
    subscription_renews_at: Optional[datetime] = None
    locations_limit: int
    reviews_limit: int
    features: List[str]


class RazorpayOrderRequest(BaseModel):
    """
    Phase 1 checkout, step 1.

    Intentionally accepts NO amount: the payable total is always recomputed on the
    server from the selected plan, billing cycle and coupon.
    """
    plan_slug: str = Field(min_length=1)
    billing_cycle: str = Field(default="monthly")
    coupon_code: Optional[str] = None


class RazorpayOrderResponse(BaseModel):
    order_id: str
    amount: int
    currency: str
    key_id: str
    invoice_number: str
    plan_slug: str
    billing_cycle: str
    amount_display: float
    discount_amount: float
    coupon_applied: Optional[str] = None
    prefill: Dict[str, Any]


class RazorpayVerifyRequest(BaseModel):
    razorpay_order_id: str = Field(min_length=1)
    razorpay_payment_id: str = Field(min_length=1)
    razorpay_signature: str = Field(min_length=1)


class RazorpayVerifyResponse(BaseModel):
    success: bool
    message: str
    invoice: InvoiceResponse
    subscription: SubscriptionStatusResponse


def calculate_plan_amount(
    plan: Plan, billing_cycle: str, coupon: Optional[Coupon]
) -> Dict[str, float]:
    """
    Authoritative server-side pricing.

    Mirrors the original billing rules (annual = 12 months at 20% off, coupon =
    percentage off), but Phase 1 always prices in INR from `plan.price_inr`.
    """
    base_amount = float(plan.price_inr)
    if billing_cycle == "annual":
        base_amount = round(base_amount * ANNUAL_MONTHS * ANNUAL_DISCOUNT_FACTOR, 2)

    discount_amount = 0.0
    if coupon is not None:
        discount_amount = round(base_amount * (coupon.discount_percent / 100.0), 2)

    return {
        "base_amount": base_amount,
        "discount_amount": discount_amount,
        "final_amount": max(0.0, round(base_amount - discount_amount, 2)),
    }


def rupees_to_paise(amount: float) -> int:
    """Razorpay expects the smallest currency unit; integer rounding avoids float drift."""
    return int(round(amount * 100))


def generate_invoice_number() -> str:
    return f"REV-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def renewal_date_for(billing_cycle: str) -> datetime:
    days = ANNUAL_RENEWAL_DAYS if billing_cycle == "annual" else MONTHLY_RENEWAL_DAYS
    return datetime.now(timezone.utc) + timedelta(days=days)


async def resolve_plan(db: AsyncSession, slug: str) -> Optional[Plan]:
    res = await db.execute(select(Plan).where(Plan.slug == slug))
    return res.scalar_one_or_none()


async def build_subscription_response(db: AsyncSession, user: User) -> SubscriptionStatusResponse:
    """Shared by GET /subscription and POST /razorpay/verify so both stay consistent."""
    await ensure_plans_exist(db)
    plan = await resolve_plan(db, user.current_plan_slug or "starter")
    if not plan:
        plan = await resolve_plan(db, "starter")
    if not plan:
        raise PaymentError(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "PLAN_CATALOG_EMPTY",
            "No subscription plans are available.",
        )

    return SubscriptionStatusResponse(
        current_plan_slug=plan.slug,
        plan_name=plan.name,
        billing_cycle=user.billing_cycle or "monthly",
        subscription_status=user.subscription_status or "trial",
        subscription_renews_at=user.subscription_renews_at,
        locations_limit=plan.locations_limit,
        reviews_limit=plan.reviews_limit,
        features=plan.features or [],
    )


def build_checkout_prefill(user: User) -> Dict[str, Any]:
    """Prefill data for Razorpay Checkout. Contains no secrets."""
    prefill: Dict[str, Any] = {
        "name": user.full_name,
        "email": user.email,
    }
    if user.phone:
        prefill["contact"] = user.phone
    return prefill


@router.get("/subscription", response_model=SubscriptionStatusResponse)
async def get_subscription_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get user's live subscription details from PostgreSQL.
    """
    return await build_subscription_response(db, current_user)


@router.post("/subscribe", deprecated=True)
async def subscribe_plan(
    req: SubscribeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    DEPRECATED - no longer grants a paid plan.

    This endpoint used to activate a plan (and mint a "Paid" invoice) without any
    payment being taken. In Phase 1 it is intentionally disabled so that a paid
    plan can only be activated after Razorpay verifies the payment:

        POST /billing/razorpay/order  ->  Razorpay Checkout  ->  POST /billing/razorpay/verify

    Authentication is still required so unauthenticated callers keep receiving a 401.
    """
    raise PaymentError(
        status.HTTP_400_BAD_REQUEST,
        "RAZORPAY_CHECKOUT_REQUIRED",
        "Subscriptions can no longer be activated directly. "
        "Start a Razorpay checkout with POST /billing/razorpay/order and confirm it with POST /billing/razorpay/verify.",
    )


@router.post("/razorpay/order", response_model=RazorpayOrderResponse)
async def create_payment_order(
    req: RazorpayOrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Phase 1 checkout, step 1: create a Razorpay order for the server-computed amount.

    Security rules enforced here:
    - no amount is accepted from the client (the request body has no amount field)
    - the plan, billing cycle and coupon are re-validated against the database
    - the payable total is recomputed server-side and sent to Razorpay in paise
    - the user's plan is NOT activated and coupon usage is NOT incremented
      (both happen only in POST /razorpay/verify)
    """
    await ensure_plans_exist(db)

    billing_cycle = (req.billing_cycle or "monthly").strip().lower()
    if billing_cycle not in VALID_BILLING_CYCLES:
        raise PaymentError(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_BILLING_CYCLE",
            "Billing cycle must be either 'monthly' or 'annual'.",
        )

    plan_slug = req.plan_slug.strip().lower()
    plan = await resolve_plan(db, plan_slug)
    if not plan or not plan.is_active:
        raise PaymentError(
            status.HTTP_404_NOT_FOUND,
            "PLAN_NOT_FOUND",
            f"Plan '{plan_slug}' is not available.",
        )

    coupon: Optional[Coupon] = None
    coupon_code: Optional[str] = None
    if req.coupon_code and req.coupon_code.strip():
        coupon_code = req.coupon_code.strip().upper()
        c_res = await db.execute(
            select(Coupon).where(Coupon.code == coupon_code, Coupon.is_active == True)  # noqa: E712
        )
        coupon = c_res.scalar_one_or_none()
        if not coupon:
            raise PaymentError(
                status.HTTP_400_BAD_REQUEST,
                "COUPON_INVALID",
                f"Coupon code '{coupon_code}' is invalid or inactive.",
            )

    pricing = calculate_plan_amount(plan, billing_cycle, coupon)
    amount_paise = rupees_to_paise(pricing["final_amount"])

    if amount_paise <= 0:
        raise PaymentError(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_PAYMENT_AMOUNT",
            "This plan/coupon combination results in a zero payable amount and cannot be paid online.",
        )

    # Fail fast (and clearly) when the gateway is not configured, before hitting the API.
    try:
        key_id = get_razorpay_key_id()
    except (RazorpayNotConfiguredError, RazorpaySDKUnavailableError) as exc:
        raise razorpay_http_error(exc)

    invoice_number = generate_invoice_number()
    notes = {
        "user_id": str(current_user.id),
        "invoice_number": invoice_number,
        "plan_slug": plan.slug,
        "billing_cycle": billing_cycle,
        "coupon_code": coupon_code or "",
    }

    try:
        # The Razorpay SDK is synchronous - keep the event loop free.
        order = await asyncio.to_thread(
            create_razorpay_order,
            amount_paise,
            invoice_number,
            notes,
            RAZORPAY_CURRENCY,
        )
    except (RazorpayNotConfiguredError, RazorpaySDKUnavailableError, RazorpayError) as exc:
        raise razorpay_http_error(exc)

    business_id = current_user.businesses[0].id if current_user.businesses else None
    invoice = Invoice(
        invoice_number=invoice_number,
        user_id=current_user.id,
        business_id=business_id,
        plan_name=plan.name,
        plan_slug=plan.slug,
        billing_cycle=billing_cycle,
        currency=RAZORPAY_CURRENCY,
        amount=pricing["final_amount"],
        amount_paise=amount_paise,
        discount_amount=pricing["discount_amount"],
        coupon_applied=coupon_code,
        payment_method="Razorpay",
        status=INVOICE_STATUS_CREATED,
        razorpay_order_id=order["id"],
    )
    db.add(invoice)
    await db.commit()
    await db.refresh(invoice)

    return RazorpayOrderResponse(
        order_id=order["id"],
        amount=amount_paise,
        currency=RAZORPAY_CURRENCY,
        key_id=key_id,
        invoice_number=invoice.invoice_number,
        plan_slug=plan.slug,
        billing_cycle=billing_cycle,
        amount_display=float(invoice.amount),
        discount_amount=float(invoice.discount_amount),
        coupon_applied=invoice.coupon_applied,
        prefill=build_checkout_prefill(current_user),
    )


@router.post("/razorpay/verify", response_model=RazorpayVerifyResponse)
async def verify_payment(
    req: RazorpayVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Phase 1 checkout, step 2: verify the Razorpay signature and only then activate the plan.

    - The invoice is matched by `razorpay_order_id` AND the current user, so a user can
      never verify (or read) somebody else's order.
    - The signature is checked with the Razorpay SDK (HMAC-SHA256 of order|payment
      keyed with RAZORPAY_KEY_SECRET, which never leaves the server).
    - A failed signature marks the invoice as `failed`, leaves the plan untouched and
      does not consume coupon usage.
    - Idempotent: re-verifying the same successful payment returns the existing
      result without creating another invoice, re-extending the subscription or
      incrementing coupon usage again.
    """
    try:
        get_razorpay_key_id()
    except (RazorpayNotConfiguredError, RazorpaySDKUnavailableError) as exc:
        raise razorpay_http_error(exc)

    # Lock the row so two concurrent verifications cannot both activate the plan.
    invoice_res = await db.execute(
        select(Invoice)
        .where(
            Invoice.razorpay_order_id == req.razorpay_order_id,
            Invoice.user_id == current_user.id,
        )
        .with_for_update()
    )
    invoice = invoice_res.scalar_one_or_none()

    if not invoice:
        raise PaymentError(
            status.HTTP_404_NOT_FOUND,
            "INVOICE_NOT_FOUND",
            "No pending payment was found for this Razorpay order.",
        )

    # Idempotency guard: the payment was already verified successfully.
    if (invoice.status or "").lower() == INVOICE_STATUS_PAID.lower():
        if not invoice.razorpay_payment_id or invoice.razorpay_payment_id == req.razorpay_payment_id:
            return RazorpayVerifyResponse(
                success=True,
                message=f"{invoice.plan_name} plan is already active for this payment.",
                invoice=InvoiceResponse.model_validate(invoice, from_attributes=True),
                subscription=await build_subscription_response(db, current_user),
            )
        raise PaymentError(
            status.HTTP_409_CONFLICT,
            "ORDER_ALREADY_PAID",
            "This order has already been paid with a different payment id.",
        )

    try:
        signature_valid = await asyncio.to_thread(
            verify_razorpay_signature,
            req.razorpay_order_id,
            req.razorpay_payment_id,
            req.razorpay_signature,
        )
    except (RazorpayNotConfiguredError, RazorpaySDKUnavailableError, RazorpayError) as exc:
        raise razorpay_http_error(exc)

    if not signature_valid:
        invoice.status = INVOICE_STATUS_FAILED
        invoice.razorpay_payment_id = req.razorpay_payment_id
        invoice.razorpay_signature = req.razorpay_signature
        invoice.error_code = "PAYMENT_SIGNATURE_INVALID"
        invoice.error_description = "Razorpay signature verification failed for this payment."
        await db.commit()
        raise PaymentError(
            status.HTTP_400_BAD_REQUEST,
            "PAYMENT_SIGNATURE_INVALID",
            "Payment verification failed. The plan was not activated and you have not been charged.",
        )

    # Signature is genuine - record the payment details.
    payment = await asyncio.to_thread(fetch_razorpay_payment, req.razorpay_payment_id)
    payment_method = None
    if isinstance(payment, dict):
        payment_method = payment.get("method")

    invoice.status = INVOICE_STATUS_PAID
    invoice.razorpay_payment_id = req.razorpay_payment_id
    invoice.razorpay_signature = req.razorpay_signature
    invoice.razorpay_method = (payment_method or "Razorpay")[:50]
    invoice.paid_at = datetime.now(timezone.utc)
    invoice.error_code = None
    invoice.error_description = None

    # Activate the purchased plan - only now that the payment has been verified.
    current_user.current_plan_slug = invoice.plan_slug
    current_user.billing_cycle = invoice.billing_cycle
    current_user.subscription_status = "active"
    current_user.subscription_renews_at = renewal_date_for(invoice.billing_cycle)

    # Consume the coupon exactly once (this branch can only run once per invoice).
    if invoice.coupon_applied:
        coupon_res = await db.execute(
            select(Coupon).where(Coupon.code == invoice.coupon_applied).with_for_update()
        )
        coupon = coupon_res.scalar_one_or_none()
        if coupon:
            coupon.uses_count = (coupon.uses_count or 0) + 1

    await db.commit()
    await db.refresh(invoice)

    return RazorpayVerifyResponse(
        success=True,
        message=f"Payment verified. {invoice.plan_name} plan activated successfully.",
        invoice=InvoiceResponse.model_validate(invoice, from_attributes=True),
        subscription=await build_subscription_response(db, current_user),
    )


@router.get("/invoices", response_model=List[InvoiceResponse])
async def list_invoices(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all billing invoices for the current user.
    """
    res = await db.execute(
        select(Invoice)
        .where(Invoice.user_id == current_user.id)
        .order_by(desc(Invoice.created_at))
    )
    return res.scalars().all()


@router.get("/invoices/{invoice_id}/pdf")
async def download_invoice_pdf(
    invoice_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Generate a printable HTML/PDF receipt statement for an invoice.
    """
    res = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.user_id == current_user.id)
    )
    invoice = res.scalar_one_or_none()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    symbol = "₹" if invoice.currency == "INR" else "$"
    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Invoice {invoice.invoice_number}</title>
    <style>
        body {{ font-family: 'Helvetica Neue', Arial, sans-serif; padding: 40px; color: #1e293b; max-width: 800px; margin: 0 auto; }}
        .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #e2e8f0; padding-bottom: 20px; }}
        .logo {{ font-size: 24px; font-weight: bold; color: #0f172a; letter-spacing: -0.5px; }}
        .badge {{ background: #dcfce7; color: #166534; padding: 4px 12px; border-radius: 9999px; font-size: 12px; font-weight: 600; }}
        .details {{ margin-top: 30px; display: grid; grid-template-columns: 1fr 1fr; gap: 20px; font-size: 14px; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 30px; }}
        th {{ background: #f8fafc; text-align: left; padding: 12px; font-size: 12px; text-transform: uppercase; color: #64748b; border-bottom: 1px solid #e2e8f0; }}
        td {{ padding: 16px 12px; border-bottom: 1px solid #f1f5f9; font-size: 14px; }}
        .total-row {{ font-weight: bold; font-size: 16px; border-top: 2px solid #e2e8f0; }}
        .footer {{ margin-top: 50px; text-align: center; font-size: 12px; color: #94a3b8; border-top: 1px solid #e2e8f0; padding-top: 20px; }}
    </style>
</head>
<body>
    <div class="header">
        <div>
            <div class="logo">TICKREPLY AI</div>
            <div style="font-size: 12px; color: #64748b; margin-top: 4px;">Automated Review & Customer Growth Platform</div>
        </div>
        <div>
            <span class="badge">STATUS: {invoice.status.upper()}</span>
        </div>
    </div>

    <div class="details">
        <div>
            <strong>Billed To:</strong><br>
            {current_user.full_name}<br>
            {current_user.email}<br>
            {current_user.country or 'India'}
        </div>
        <div style="text-align: right;">
            <strong>Invoice Number:</strong> {invoice.invoice_number}<br>
            <strong>Date:</strong> {invoice.created_at.strftime('%B %d, %Y')}<br>
            <strong>Payment Method:</strong> {invoice.payment_method}
            {f'<br><strong>Payment Reference:</strong> {invoice.razorpay_payment_id}' if invoice.razorpay_payment_id else ''}
            {f'<br><strong>Paid On:</strong> {invoice.paid_at.strftime("%B %d, %Y %H:%M UTC")}' if invoice.paid_at else ''}
            {f'<br><strong>Razorpay Order:</strong> {invoice.razorpay_order_id}' if invoice.razorpay_order_id else ''}
        </div>
    </div>

    <table>
        <thead>
            <tr>
                <th>Description</th>
                <th>Cycle</th>
                <th style="text-align: right;">Amount</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td><strong>{invoice.plan_name} Plan</strong> Subscription</td>
                <td>{invoice.billing_cycle.capitalize()}</td>
                <td style="text-align: right;">{symbol}{invoice.amount:.2f}</td>
            </tr>
            {f'<tr><td colspan="2" style="color: #166534;">Coupon Discount ({invoice.coupon_applied})</td><td style="text-align: right; color: #166534;">-{symbol}{invoice.discount_amount:.2f}</td></tr>' if invoice.discount_amount > 0 else ''}
            <tr class="total-row">
                <td colspan="2">{'Total Paid' if invoice.status.lower() == 'paid' else 'Total Due'}</td>
                <td style="text-align: right; color: #0f172a;">{symbol}{invoice.amount:.2f} {invoice.currency}</td>
            </tr>
        </tbody>
    </table>

    <div class="footer">
        Thank you for trusting TickReply to power your business growth.<br>
        Questions? Contact support@tickreply.ai
    </div>
</body>
</html>"""
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html_content, headers={"Content-Disposition": f"inline; filename={invoice.invoice_number}.html"})


@router.post("/webhook")
async def payment_webhook(payload: dict):
    """
    NOT IMPLEMENTED YET (Phase 2).

    This route is intentionally a no-op placeholder: it performs NO signature
    verification and NO payment state changes, so it must never be treated as a
    source of truth for payment confirmation. Phase 1 confirms payments exclusively
    through POST /billing/razorpay/verify (server-side signature check).

    Phase 2 will verify the `X-Razorpay-Signature` header with RAZORPAY_WEBHOOK_SECRET
    and reconcile payment.captured / payment.failed events idempotently.
    """
    return {
        "status": "not_implemented",
        "phase": 2,
        "received_event": payload.get("event") if isinstance(payload, dict) else None,
        "note": "Razorpay webhooks are not implemented yet. Payment state is never changed by this endpoint.",
    }

