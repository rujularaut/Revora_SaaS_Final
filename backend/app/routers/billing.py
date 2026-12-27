"""Plans, checkout, payments and receipts of the signed-in customer, and Razorpay's webhook.

A purchase: POST /billing/razorpay/order creates an order for an amount that only the server
calculates. The customer pays at Razorpay. The plan starts once Razorpay itself confirms the
payment, through POST /billing/webhook or when we ask it in POST /billing/razorpay/verify.
See app/core/payments.py and app/core/subscription.py.
"""
import asyncio
import hashlib
import html
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import coupons, credits, disputes, payments
from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import coded_error
from app.core.plans import TRIAL_PLAN, ensure_plans_exist, plans_by_slug, rupees
from app.core.rate_limit import enforce
from app.core.razorpay_client import (
    RazorpayError,
    RazorpayNotConfiguredError,
    RazorpaySDKUnavailableError,
    create_razorpay_order,
    fetch_razorpay_payment,
    get_razorpay_key_id,
    is_live_mode,
    is_valid_webhook_signature,
    verify_razorpay_signature,
    webhook_secret,
)
from app.core.subscription import (
    Entitlement, confirmed_payments, location_ids_of, locations_to_keep, may_renew_starter, now_utc, rank_of,
    reviews_used,
)
from app.models.admin import Coupon, Plan
from app.models.billing import INVOICE_CREATED, INVOICE_FAILED, INVOICE_PENDING, Invoice
from app.models.user import User
from app.routers.auth import get_current_user
from app.routers.plan_access import current_entitlement
from app.schemas.ids import RowId

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/billing", tags=["Billing"])

#: Razorpay settles in rupees only, for every customer.
CURRENCY = "INR"
MAX_WEBHOOK_BYTES = 256 * 1024
BillingCycle = Literal["monthly", "annual"]


def razorpay_http_error(exc: Exception) -> HTTPException:
    """The reason can name server settings, so it is not part of the answer."""
    logger.error("Razorpay is not usable: %s", type(exc).__name__)
    unavailable = "Online payments are not available right now. Please try again later."
    if isinstance(exc, RazorpayNotConfiguredError):
        return coded_error(503, "RAZORPAY_NOT_CONFIGURED", unavailable)
    if isinstance(exc, RazorpaySDKUnavailableError):
        return coded_error(503, "RAZORPAY_SDK_UNAVAILABLE", unavailable)
    return coded_error(502, "RAZORPAY_UNAVAILABLE", "Razorpay could not process the request. Please try again.")


# --- Requests and responses -----------------------------------------------------


class PurchaseRequest(BaseModel):
    """Has no amount on purpose: it is always calculated here."""
    plan_slug: str = Field(min_length=1, max_length=50)
    billing_cycle: BillingCycle = "monthly"
    coupon_code: Optional[str] = Field(default=None, max_length=50)


class OrderRequest(PurchaseRequest):
    #: The total that the customer saw. If it is no longer right, nothing is ordered.
    expected_total_paise: Optional[int] = Field(default=None, ge=0)
    #: Which locations to keep, if the plan covers fewer than there are. Default: the oldest.
    location_ids: Optional[List[RowId]] = Field(default=None, max_length=1000)


class LocationChoice(BaseModel):
    location_ids: List[RowId] = Field(max_length=1000)


class AppliedCoupon(BaseModel):
    code: str
    description: str


class QuoteResponse(BaseModel):
    plan_slug: str
    plan_name: str
    billing_cycle: str
    currency: str = CURRENCY
    base_paise: int
    discount_paise: int
    total_paise: int
    #: For the unused time of smaller plans. What the price does not need becomes extra time.
    credit_paise: int
    extra_seconds: int
    coupon: Optional[AppliedCoupon] = None
    prices_confirmed: bool
    #: False: live payments are blocked until the prices are confirmed.
    can_pay: bool
    #: True if the plan begins as soon as the payment is confirmed, else after the current one.
    starts_now: bool
    #: More locations than the plan covers: these will be paused. The customer chooses which.
    locations_paused: int


class OrderResponse(BaseModel):
    #: None if the credit covers the price: then there is nothing to pay and the plan has started.
    order_id: Optional[str]
    amount: int
    currency: str
    key_id: str
    invoice_id: int
    invoice_number: str
    plan_slug: str
    billing_cycle: str
    prefill: Dict[str, Any]


class VerifyRequest(BaseModel):
    razorpay_order_id: str = Field(min_length=1, max_length=100)
    razorpay_payment_id: str = Field(min_length=1, max_length=100)
    razorpay_signature: str = Field(min_length=1, max_length=255)


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_number: str
    plan_name: str
    plan_slug: str
    billing_cycle: str
    currency: str
    amount: float
    discount_amount: float
    coupon_applied: Optional[str] = None
    state: str  # See Invoice.state
    amount_refunded: float
    credit: float
    razorpay_method: Optional[str] = None
    razorpay_payment_id: Optional[str] = None
    created_at: datetime
    paid_at: Optional[datetime] = None
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None
    #: Why a payment failed or is being checked.
    message: Optional[str] = None
    can_check: bool
    has_receipt: bool


class PeriodResponse(BaseModel):
    plan_name: str
    starts_at: datetime
    ends_at: datetime


class LocationsToChoose(BaseModel):
    """A paid period that has not begun and covers fewer locations than there are."""
    invoice_id: int
    plan_name: str
    starts_at: datetime
    limit: int
    location_ids: List[int]  # Those that will be kept


class SubscriptionResponse(BaseModel):
    kind: str  # trial | paid | unverified
    has_access: bool
    #: The payment for the running plan is disputed: the plan and its time are paused.
    on_hold: bool
    plan_slug: str
    plan_name: str
    billing_cycle: Optional[str]
    ends_at: Optional[datetime]
    upcoming: List[PeriodResponse]
    choices: List[LocationsToChoose]
    locations_limit: int
    locations_used: int
    reviews_limit: int
    #: Manual reviews and newly imported Google reviews used this month.
    reviews_used: int
    prices_confirmed: bool
    features: List[str]


class PaymentResultResponse(BaseModel):
    #: "active": confirmed by Razorpay. "pending": not yet. Otherwise the state of the invoice.
    result: str
    message: str
    invoice: InvoiceResponse


def invoice_response(invoice: Invoice) -> InvoiceResponse:
    return InvoiceResponse.model_validate(invoice)


# --- The current plan -----------------------------------------------------------


@router.get("/subscription", response_model=SubscriptionResponse)
async def get_subscription(
    current_user: User = Depends(get_current_user),
    entitlement: Entitlement = Depends(current_entitlement),
    db: AsyncSession = Depends(get_db),
):
    plans = await plans_by_slug(db)
    business = current_user.businesses[0] if current_user.businesses else None
    locations = await location_ids_of(db, business.id) if business else []

    def limit_of(period: Invoice) -> int:
        return plans[period.plan_slug].locations_limit if period.plan_slug in plans else len(locations)

    return SubscriptionResponse(
        kind=entitlement.kind,
        has_access=entitlement.has_access,
        on_hold=entitlement.on_hold,
        plan_slug=entitlement.plan.slug,
        plan_name=entitlement.plan.name,
        billing_cycle=entitlement.billing_cycle,
        ends_at=entitlement.ends_at,
        upcoming=[
            PeriodResponse(
                plan_name=plans[p.plan_slug].name if p.plan_slug in plans else p.plan_name,
                starts_at=p.period_start, ends_at=p.period_end,
            )
            for p in entitlement.upcoming
        ],
        choices=[
            LocationsToChoose(
                invoice_id=p.id, plan_name=p.plan_name, starts_at=p.period_start, limit=limit_of(p),
                location_ids=locations_to_keep(locations, p.location_ids, limit_of(p)),
            )
            for p in entitlement.future if limit_of(p) < len(locations) and not entitlement.on_hold
        ],
        locations_limit=entitlement.plan.locations_limit,
        locations_used=len(locations),
        reviews_limit=entitlement.plan.reviews_limit,
        reviews_used=await reviews_used(db, business.id) if business else 0,
        prices_confirmed=settings.PRICES_CONFIRMED,
        features=entitlement.plan.features or [],
    )


# --- Buying ---------------------------------------------------------------------


async def _plan_for_sale(db: AsyncSession, slug: str, user: User) -> Plan:
    await ensure_plans_exist(db)
    plan = (await db.execute(select(Plan).where(Plan.slug == slug.strip().lower()))).scalar_one_or_none()
    if plan is not None and not plan.is_active and plan.slug == TRIAL_PLAN:
        if may_renew_starter(await confirmed_payments(db, [user.id])):
            return plan
    if plan is None or not plan.is_active:
        raise coded_error(404, "PLAN_NOT_FOUND", "This plan is not available.")
    return plan


async def _coupon_for(
    db: AsyncSession, req: PurchaseRequest, user: User, plan: Plan, lock: bool = False
) -> Optional[Coupon]:
    if not (req.coupon_code or "").strip():
        return None
    return await coupons.require_usable(
        db, req.coupon_code, user.id, plan, req.billing_cycle, now_utc(), lock=lock)


def _not_paused(paused: bool) -> None:
    if paused:
        raise coded_error(
            409, "PAYMENT_DISPUTED",
            "The payment for your current plan is disputed. Please wait until that is decided before you buy a plan.",
        )


async def _charge(
    db: AsyncSession, user: User, plan: Plan, cycle: str, coupon: Optional[Coupon]
) -> Tuple[coupons.Quote, credits.Charge, List[credits.Unused]]:
    """The one calculation behind both the shown and the charged price."""
    price = coupons.quote(plan, cycle, coupon)
    unused = credits.unused(await confirmed_payments(db, [user.id]), await plans_by_slug(db), plan, now_utc())
    return price, credits.charge(price.base_paise, price.discount_paise, cycle, sum(u.amount_paise for u in unused)), unused


def _can_pay() -> bool:
    return settings.PRICES_CONFIRMED or not is_live_mode()


@router.post("/quote", response_model=QuoteResponse)
async def get_quote(
    req: PurchaseRequest,
    current_user: User = Depends(get_current_user),
    entitlement: Entitlement = Depends(current_entitlement),
    db: AsyncSession = Depends(get_db),
):
    """Exactly what the checkout would charge. Codes can be guessed here, so it is limited."""
    if (req.coupon_code or "").strip():
        await enforce(("coupon", str(current_user.id), 30, 900))
    _not_paused(entitlement.on_hold)
    plan = await _plan_for_sale(db, req.plan_slug, current_user)
    coupon = await _coupon_for(db, req, current_user, plan)
    price, charge, _ = await _charge(db, current_user, plan, req.billing_cycle, coupon)
    names = {slug: p.name for slug, p in (await plans_by_slug(db)).items()}
    locations = await location_ids_of(db, current_user.businesses[0].id) if current_user.businesses else []
    paid = entitlement.kind == "paid" and entitlement.has_access
    return QuoteResponse(
        plan_slug=plan.slug,
        plan_name=plan.name,
        billing_cycle=req.billing_cycle,
        base_paise=price.base_paise,
        discount_paise=price.discount_paise,
        credit_paise=charge.credit_paise,
        extra_seconds=charge.extra_seconds,
        total_paise=charge.amount_paise,
        prices_confirmed=settings.PRICES_CONFIRMED,
        can_pay=_can_pay(),
        coupon=AppliedCoupon(code=coupon.code, description=coupons.describe(coupon, names)) if coupon else None,
        starts_now=not paid or rank_of(plan) > rank_of(entitlement.plan),
        locations_paused=max(len(locations) - plan.locations_limit, 0),
    )


def _checkout_prefill(user: User) -> Dict[str, Any]:
    prefill: Dict[str, Any] = {"name": user.full_name, "email": user.email}
    if user.phone:
        prefill["contact"] = user.phone
    return prefill


@router.post("/razorpay/order", response_model=OrderResponse)
async def create_payment_order(
    req: OrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Step 1: reserve the coupon and create the order. Activates nothing, unless the credit for
    earlier payments covers the whole price."""
    await enforce(("billing-order", str(current_user.id), 20, 3600))
    if not _can_pay():
        raise coded_error(503, "PRICES_NOT_CONFIRMED", "Plans cannot be bought yet, because the prices are provisional.")
    await ensure_plans_exist(db)  # It commits, so not below the lock
    # One purchase of a customer at a time, and none while their payments change.
    await payments.lock_customer(db, current_user.id)
    _not_paused(await payments.is_paused(db, current_user.id))
    plan = await _plan_for_sale(db, req.plan_slug, current_user)

    pending = await db.scalar(select(Invoice.id).where(
        Invoice.user_id == current_user.id,
        Invoice.status == INVOICE_PENDING,
        Invoice.created_at > now_utc() - timedelta(hours=1),
    ).limit(1))
    if pending:
        raise coded_error(
            409, "PAYMENT_PENDING",
            "Your last payment is still being confirmed. Please check it in the payment history before you pay again.",
        )
    try:
        key_id = get_razorpay_key_id()
    except RazorpayError as exc:
        raise razorpay_http_error(exc)

    # The coupon stays locked until the invoice that holds it is stored.
    coupon = await _coupon_for(db, req, current_user, plan, lock=True)
    price, charge, unused = await _charge(db, current_user, plan, req.billing_cycle, coupon)
    if req.expected_total_paise is not None and req.expected_total_paise != charge.amount_paise:
        raise coded_error(409, "PRICE_CHANGED", "The price has changed. Please check it and try again.")
    business = current_user.businesses[0] if current_user.businesses else None
    invoice = Invoice(
        invoice_number=f"REV-{now_utc():%Y%m%d}-{uuid.uuid4().hex[:8].upper()}",
        user_id=current_user.id,
        business_id=business.id if business else None,
        plan_name=plan.name,
        plan_slug=plan.slug,
        billing_cycle=req.billing_cycle,
        currency=CURRENCY,
        amount=charge.amount_paise / 100,
        amount_paise=charge.amount_paise,
        base_paise=price.base_paise,
        credit_paise=charge.credit_paise,
        extra_seconds=charge.extra_seconds,
        location_ids=await _chosen_locations(db, business.id if business else 0, plan, req.location_ids),
        discount_amount=price.discount_paise / 100,
        coupon_applied=coupon.code if coupon else None,
        payment_method="Razorpay",
        status=INVOICE_CREATED,
    )
    db.add(invoice)
    await db.flush()
    credits.plan_credits(db, invoice, unused, now_utc())
    answer = {
        "currency": CURRENCY, "key_id": key_id, "invoice_id": invoice.id, "invoice_number": invoice.invoice_number,
        "plan_slug": plan.slug, "billing_cycle": req.billing_cycle, "prefill": _checkout_prefill(current_user),
    }
    if charge.amount_paise == 0:
        # Paid with money that Razorpay confirmed earlier.
        invoice.verified_at = invoice.paid_at = now_utc()
        invoice.amount_paid_paise, invoice.payment_method = 0, "Credit"
        await payments.start_plan(db, invoice, as_planned=True)
        await db.commit()
        return OrderResponse(order_id=None, amount=0, **answer)
    await db.commit()

    try:
        # The SDK is synchronous: keep the event loop free, and hold no lock while it waits.
        order = await asyncio.to_thread(
            create_razorpay_order,
            charge.amount_paise,
            invoice.invoice_number,
            {"invoice_number": invoice.invoice_number, "plan_slug": plan.slug, "billing_cycle": req.billing_cycle},
            CURRENCY,
        )
    except RazorpayError as exc:
        invoice.status, invoice.error_code = INVOICE_FAILED, "ORDER_FAILED"
        invoice.error_description = "The payment could not be started."
        await db.commit()
        raise razorpay_http_error(exc)
    invoice.razorpay_order_id = order["id"]
    await db.commit()

    return OrderResponse(order_id=order["id"], amount=charge.amount_paise, **answer)


# --- Which locations to keep --------------------------------------------------------


async def _chosen_locations(
    db: AsyncSession, business_id: int, plan: Plan, chosen: Optional[List[int]]
) -> Optional[List[int]]:
    """Checked, or None if there is nothing to choose or nothing was chosen."""
    own = await location_ids_of(db, business_id)
    if chosen is None or len(own) <= plan.locations_limit:
        return None
    if len(set(chosen)) != plan.locations_limit or not set(chosen) <= set(own):
        raise coded_error(
            400, "LOCATION_CHOICE_INVALID", f"Please choose exactly {plan.locations_limit} of your locations.")
    return sorted(set(chosen))


@router.put("/invoices/{invoice_id}/locations", status_code=204)
async def choose_locations(
    invoice_id: RowId,
    choice: LocationChoice,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """For a paid period that has not begun. From its start the choice is fixed."""
    invoice = await payments.lock_invoice(db, Invoice.id == invoice_id, Invoice.user_id == current_user.id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    _not_paused(await payments.is_paused(db, current_user.id))
    plan = (await plans_by_slug(db)).get(invoice.plan_slug)
    if not invoice.entitles or plan is None or invoice.period_start is None or invoice.period_start <= now_utc():
        raise coded_error(409, "LOCATION_CHOICE_FIXED", "This period has begun or ended, so its locations are fixed.")
    business_id = current_user.businesses[0].id if current_user.businesses else 0
    invoice.location_ids = await _chosen_locations(db, business_id, plan, choice.location_ids)
    payments.remember(db, invoice, "locations_chosen", location_ids=invoice.location_ids)
    await db.commit()


RESULTS = {
    "paid": ("active", "Razorpay confirmed your payment."),
    "partly_refunded": ("active", "Razorpay confirmed your payment."),
    "disputed": ("disputed", "This payment is disputed. If your current plan runs on it, the plan is paused until that is decided."),
    "dispute_closed": ("disputed", "The dispute about this payment is closed. We are checking how it ended."),
    "dispute_lost": ("refunded", "This payment was returned to you by your bank."),
    "upgraded": ("active", "This payment was used for a larger plan."),
    "ended": ("ended", "The plan of this payment has ended."),
    "pending": ("pending", "Razorpay has not confirmed your payment yet. Your plan starts as soon as it does; "
                           "please do not pay again."),
    "review": ("review", "We received your payment, but it needs to be checked by a person before your plan "
                         "starts. Please open a support ticket."),
    "failed": ("failed", "This payment failed."),
    "refunded": ("refunded", "This payment was refunded."),
}


def _result(invoice: Invoice) -> PaymentResultResponse:
    result, message = RESULTS.get(invoice.state, ("not_completed", "Razorpay has no payment for this order."))
    return PaymentResultResponse(result=result, message=message, invoice=invoice_response(invoice))


@router.post("/razorpay/verify", response_model=PaymentResultResponse)
async def verify_payment(
    req: VerifyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Step 2, called by the browser after paying. The signature proves that the payment belongs
    to the order; whether the money arrived is what Razorpay answers when we ask."""
    await enforce(("billing-verify", str(current_user.id), 60, 3600))
    own = (Invoice.razorpay_order_id == req.razorpay_order_id, Invoice.user_id == current_user.id)
    invoice = (await db.execute(select(Invoice).where(*own))).scalar_one_or_none()
    if not invoice:
        raise coded_error(404, "INVOICE_NOT_FOUND", "No payment was found for this Razorpay order.")
    await db.commit()  # Hold no transaction while Razorpay answers
    try:
        genuine = await asyncio.to_thread(
            verify_razorpay_signature, req.razorpay_order_id, req.razorpay_payment_id, req.razorpay_signature)
    except RazorpayError as exc:
        raise razorpay_http_error(exc)
    if not genuine:
        # Says nothing about the real payment, so the invoice stays as it is.
        raise coded_error(
            400, "PAYMENT_SIGNATURE_INVALID",
            "This payment could not be verified, so your plan was not changed. If money was deducted, please open "
            "a support ticket before you pay again.",
        )

    payment = await asyncio.to_thread(fetch_razorpay_payment, req.razorpay_payment_id)
    invoice = await payments.lock_invoice(db, *own)
    if payment is None:
        payment = {"id": req.razorpay_payment_id, "order_id": req.razorpay_order_id, "status": "authorized"}
    await payments.apply_payment(db, invoice, payment)
    if invoice.razorpay_payment_id == req.razorpay_payment_id:
        invoice.razorpay_signature = req.razorpay_signature
    await db.commit()
    return _result(invoice)


@router.post("/invoices/{invoice_id}/check", response_model=PaymentResultResponse)
async def check_payment(
    invoice_id: RowId,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Ask Razorpay again about a payment that is not confirmed."""
    invoice = (await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.user_id == current_user.id)
    )).scalar_one_or_none()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if invoice.can_check:
        await enforce(("billing-check", str(current_user.id), 30, 3600))
        try:
            await payments.ask_razorpay(db, invoice)
        except RazorpayError as exc:
            raise razorpay_http_error(exc)
        await db.refresh(invoice)
    return _result(invoice)


@router.get("/invoices", response_model=List[InvoiceResponse])
async def list_invoices(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Every checkout of this customer, paid or not."""
    res = await db.execute(
        select(Invoice).where(Invoice.user_id == current_user.id).order_by(desc(Invoice.created_at), desc(Invoice.id))
    )
    return [invoice_response(invoice) for invoice in res.scalars()]


# --- Razorpay's webhook -----------------------------------------------------------


@router.post("/webhook")
async def payment_webhook(request: Request, background: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    """Called by Razorpay without a session; its signature is checked before anything is read.
    Any answer but a 2xx makes Razorpay deliver the event again."""
    secret = webhook_secret()
    if not secret:
        raise coded_error(503, "WEBHOOK_NOT_CONFIGURED", "The webhook is not configured.")
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_WEBHOOK_BYTES:
            raise coded_error(413, "WEBHOOK_TOO_LARGE", "This request is too large.")
    if not is_valid_webhook_signature(raw, request.headers.get("x-razorpay-signature"), secret):
        logger.warning("Rejected a Razorpay webhook: invalid signature.")
        raise coded_error(400, "WEBHOOK_SIGNATURE_INVALID", "Invalid signature.")
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise coded_error(400, "WEBHOOK_UNREADABLE", "This is not a Razorpay event.")

    # The id is not signed. That is harmless: applying the same event twice changes nothing.
    event_id = (request.headers.get("x-razorpay-event-id") or "").strip()[:100] or hashlib.sha256(raw).hexdigest()
    outcome = await payments.handle_event(db, event_id, body)
    await db.commit()
    if outcome == "dispute_closed":
        # Razorpay waits only 5 seconds for our answer, so we ask afterwards.
        background.add_task(disputes.check_closed, body["payload"]["dispute"]["entity"]["id"])
    logger.info("Razorpay event %s: %s", str(body.get("event"))[:60].replace("\n", " "), outcome)
    return {"status": outcome}


# --- Receipts ---------------------------------------------------------------------

STATE_LABELS = {
    "paid": "Paid", "partly_refunded": "Partly refunded", "refunded": "Refunded", "disputed": "Paid, disputed",
    "dispute_lost": "Charged back", "review": "Received, being checked", "dispute_closed": "Paid, disputed",
    "upgraded": "Paid, used for an upgrade", "ended": "Paid, plan ended",
}


@router.get("/invoices/{invoice_id}/pdf")
async def download_invoice_pdf(
    invoice_id: RowId,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """A printable page about one checkout. It is only called a receipt if Razorpay confirmed the payment."""
    res = await db.execute(
        select(Invoice).where(Invoice.id == invoice_id, Invoice.user_id == current_user.id)
    )
    invoice = res.scalar_one_or_none()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    def text(value: Any) -> str:
        """Names and codes are free text; in this page they must not become markup."""
        return html.escape(str(value or ""))

    def money(value: float) -> str:
        return rupees(round(value * 100)) if invoice.currency == "INR" else f"{value:.2f} {text(invoice.currency)}"

    def row(label: str, amount: str, css: str = "") -> str:
        return f'<tr class="{css}"><td colspan="2">{label}</td><td class="right">{amount}</td></tr>'

    title = "Receipt" if invoice.has_receipt else "Not paid"
    note = "" if invoice.has_receipt else "<p>Razorpay has not confirmed a payment for this order. This is not a receipt.</p>"
    details = [f"<strong>Number:</strong> {text(invoice.invoice_number)}",
               f"<strong>Date:</strong> {invoice.created_at:%B %d, %Y}"]
    if invoice.has_receipt:
        details += [f"<strong>Paid on:</strong> {invoice.paid_at:%B %d, %Y %H:%M} UTC",
                    f"<strong>Paid with:</strong> {text(invoice.razorpay_method or 'Razorpay')}",
                    f"<strong>Payment:</strong> {text(invoice.razorpay_payment_id)}"]
    if invoice.razorpay_order_id:
        details.append(f"<strong>Order:</strong> {text(invoice.razorpay_order_id)}")
    if invoice.entitles and invoice.period_start:
        details.append(f"<strong>Period:</strong> {invoice.period_start:%d %b %Y} to {invoice.period_end:%d %b %Y}")
    totals = ""
    if invoice.discount_amount > 0:
        totals += row(f"Coupon {text(invoice.coupon_applied)}", f"-{money(invoice.discount_amount)}")
    if invoice.credit_paise:
        totals += row("Credit for unused time of an earlier plan", f"-{money(invoice.credit_paise / 100)}")
        surplus = invoice.credit_paise + invoice.amount_paise + round(invoice.discount_amount * 100) - invoice.base_paise
        if surplus > 0:
            time = f"{invoice.extra_seconds / 86400:.1f} days"
            totals += row(f"Credit that became extra time ({time})", money(surplus / 100))
    totals += row("Total paid" if invoice.has_receipt else "Total", money(invoice.amount), "total")
    if invoice.amount_refunded:
        totals += row("Refunded", f"-{money(invoice.amount_refunded)}")

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>{title} {text(invoice.invoice_number)}</title>
    <style>
        body {{ font-family: 'Helvetica Neue', Arial, sans-serif; padding: 40px; color: #1e293b; max-width: 800px; margin: 0 auto; font-size: 14px; }}
        .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #e2e8f0; padding-bottom: 20px; }}
        .logo {{ font-size: 24px; font-weight: bold; color: #0f172a; }}
        .badge {{ background: #f1f5f9; padding: 4px 12px; border-radius: 9999px; font-size: 12px; font-weight: 600; }}
        .details {{ margin-top: 30px; display: grid; grid-template-columns: 1fr 1fr; gap: 20px; line-height: 1.6; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 30px; }}
        th {{ background: #f8fafc; text-align: left; padding: 12px; font-size: 12px; color: #64748b; }}
        td {{ padding: 14px 12px; border-bottom: 1px solid #f1f5f9; }}
        .right {{ text-align: right; }}
        .total td {{ font-weight: bold; font-size: 16px; }}
        .footer {{ margin-top: 50px; text-align: center; font-size: 12px; color: #64748b; }}
    </style>
</head>
<body>
    <div class="header"><div class="logo">TickReply</div><span class="badge">{STATE_LABELS.get(invoice.state, title)}</span></div>
    {note}
    <div class="details">
        <div><strong>Customer:</strong><br>{text(current_user.full_name)}<br>{text(current_user.email)}<br>{text(current_user.country)}</div>
        <div class="right">{'<br>'.join(details)}</div>
    </div>
    <table>
        <thead><tr><th>Description</th><th>Billing</th><th class="right">Amount</th></tr></thead>
        <tbody>
            <tr><td><strong>{text(invoice.plan_name)} plan</strong></td><td>{text(invoice.billing_cycle.capitalize())}</td>
            <td class="right">{money(invoice.base_paise / 100 if invoice.base_paise else invoice.amount + invoice.discount_amount)}</td></tr>
            {totals}
        </tbody>
    </table>
    <div class="footer">Questions? Open a support ticket in TickReply.</div>
</body>
</html>"""
    return HTMLResponse(content=page, headers={
        "Content-Disposition": f"inline; filename={invoice.invoice_number}.html",
        # A page of its own: styled, but without scripts and without access to our cookies.
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; "
                                   "base-uri 'none'; form-action 'none'; sandbox",
    })
