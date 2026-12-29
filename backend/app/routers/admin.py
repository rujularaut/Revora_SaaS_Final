from collections import Counter
from typing import Dict, List, Optional
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, select, func, desc, or_
from sqlalchemy.dialects.postgresql import insert

from app.core import audit, coupons, disputes, payments
from app.core.config import settings
from app.core.database import get_db
from app.core.plans import ensure_plans_exist, plans_by_slug
from app.core.razorpay_client import RazorpayError, is_live_mode
from app.core.review_metrics import locations_without_totals, review_totals
from app.core.subscription import Entitlement, confirmed_payments, entitlement_of, now_utc
from app.routers.auth import get_current_user
from app.models.google import GoogleConnection, GoogleLocationLink
from app.models.user import User, UserRole, new_session_key
from app.models.business import Business
from app.models.location import Location
from app.models.review import Review
from app.models.admin import AdminAuditEvent, Plan, Coupon
from app.models.billing import DISPUTE_HOLDS, INVOICE_REVIEW, Invoice
from app.models.support import SupportTicket
from app.schemas.admin import (
    PlanCreate, PlanResponse,
    CouponCreate, CouponResponse, DisputeCheck, DisputeDecision,
    AdminAuditItem, AdminUserItem, AdminOverviewStats, AdminPaymentItem, AdminTicketItem
)
from app.schemas.ids import RowId


async def require_admin(request: Request, current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.ADMIN:
        route = getattr(request.scope.get("route"), "path", "unknown")
        # Without the values in the path, which the caller chose. Some FastAPI versions leave out
        # the prefix.
        route = route.removeprefix(settings.API_V1_STR)
        await audit.record_refused_access(current_user.id, f"{request.method} {route}")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access is required")
    return current_user


router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


def viewed(what: str):
    """For lists with customers' names, addresses or messages: who opened them is recorded."""
    async def run(current_user: User = Depends(require_admin)) -> None:
        await audit.record(audit.Entry(current_user.id, "customer_data.view", "list", what))
    return Depends(run)


# --- Payments: only what Razorpay confirmed -------------------------------------

MAX_PAYMENTS = 200


#: Money arrived that was not expected: activate the plan, or refund it at Razorpay. Or a dispute
#: was closed without a clear outcome.
NEEDS_DECISION = or_(
    and_(Invoice.status == INVOICE_REVIEW, Invoice.dispute_status.is_distinct_from("lost")),
    Invoice.error_code == "SECOND_PAYMENT", Invoice.dispute_status == "closed")

PAYMENT_LABELS = {
    "partly_refunded": "Partly refunded", "refunded": "Refunded", "disputed": "Disputed", "dispute_lost": "Dispute lost",
    "dispute_closed": "Dispute closed", "upgraded": "Upgraded", "ended": "Ended",
    "review": "Needs decision", "unverified": "Unverified", "pending": "Not confirmed", "failed": "Failed",
}


def payment_label(invoice: Invoice) -> str:
    if invoice.verified_at is not None and invoice.error_code == "SECOND_PAYMENT":
        return "Paid twice"
    if invoice.state == "paid":
        return "Paid" if payments_live() else "Test payment"
    return PAYMENT_LABELS.get(invoice.state, "Not completed")


def payments_live() -> bool:
    """Invoices do not record the mode they were paid in, so this is the only evidence."""
    return is_live_mode()


def payment_state(user: User, entitlement: Entitlement) -> Optional[str]:
    if user.role == UserRole.ADMIN:
        return None
    if entitlement.on_hold:
        return "Paused"
    if entitlement.kind == "trial":
        return "Trial" if entitlement.has_access else "Trial ended"
    if not entitlement.has_access:
        return "Plan ended"
    if entitlement.kind == "unverified":
        return "Unverified"
    return "Paid" if payments_live() else "Test payment"


async def entitlements(db: AsyncSession, users: List[User]) -> Dict[int, Entitlement]:
    payments_of: Dict[int, List[Invoice]] = {}
    for payment in await confirmed_payments(db, [u.id for u in users]):
        payments_of.setdefault(payment.user_id, []).append(payment)
    plans, now = await plans_by_slug(db), now_utc()
    return {u.id: entitlement_of(u, payments_of.get(u.id, []), plans, now) for u in users}


async def user_items(db: AsyncSession, users: List[User]) -> List[AdminUserItem]:
    businesses = {b.user_id: b for b in (await db.execute(select(Business))).scalars()}
    location_counts: Dict[int, int] = dict(
        (await db.execute(select(Location.business_id, func.count()).group_by(Location.business_id))).tuples().all()
    )
    connected = set((await db.execute(
        select(GoogleConnection.business_id).where(GoogleConnection.status == "connected")
    )).scalars())
    entitled = await entitlements(db, users)

    items = []
    for u in users:
        business = businesses.get(u.id)
        items.append(AdminUserItem(
            id=str(u.id),
            name=u.full_name,
            email=u.email,
            role=u.role.value if hasattr(u.role, "value") else str(u.role),
            business_name=business.name if business else None,
            business_category=business.category if business else None,
            locations_count=location_counts.get(business.id, 0) if business else 0,
            plan=None if u.role == UserRole.ADMIN else entitled[u.id].plan.name,
            payment_status=payment_state(u, entitled[u.id]),
            connected=business is not None and business.id in connected,
            country=u.country or "India",
            status="Active" if u.is_active else "Suspended",
            created_at=u.created_at,
        ))
    return items


@router.get("/overview", response_model=AdminOverviewStats, dependencies=[viewed("overview")])
async def get_admin_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Fetch real counts from PostgreSQL
    user_res = await db.execute(select(User).order_by(desc(User.created_at)))
    users = user_res.scalars().all()

    biz_res = await db.execute(select(Business))
    businesses = biz_res.scalars().all()

    loc_res = await db.execute(select(Location))
    locations = loc_res.scalars().all()

    rev_res = await db.execute(select(Review))
    reviews = rev_res.scalars().all()

    month_ago = datetime.now(timezone.utc) - timedelta(days=30)
    reviews_per_month = None
    if not await locations_without_totals(db):
        reviews_per_month = sum(1 for r in reviews if r.received_at >= month_ago)
    replies_per_month = sum(1 for r in reviews if r.published_by_us and r.google_posting_attempted_at >= month_ago)

    items = await user_items(db, users)
    states = Counter(item.payment_status for item in items)

    async def revenue(*conditions) -> Optional[float]:
        """What customers paid and did not get back, before Razorpay's fees."""
        if not payments_live():
            return None
        total = await db.scalar(select(func.sum(Invoice.amount_paid_paise - Invoice.amount_refunded_paise)).where(
            Invoice.verified_at.is_not(None), func.coalesce(Invoice.dispute_status, "") != "lost",
            Invoice.currency == "INR", *conditions))
        return round(float(total or 0) / 100, 2)

    return AdminOverviewStats(
        total_users=len(users),
        payments_live=payments_live(),
        paid_users=states["Paid"] if payments_live() else None,
        payments_to_review=await db.scalar(select(func.count()).select_from(Invoice).where(NEEDS_DECISION)) or 0,
        trial_users=states["Trial"],
        ended_users=states["Trial ended"] + states["Plan ended"],
        total_businesses=len(businesses),
        total_locations=len(locations),
        reviews_per_month=reviews_per_month,
        replies_per_month=replies_per_month,
        revenue_total_inr=await revenue(),
        revenue_30_days_inr=await revenue(Invoice.paid_at >= month_ago),
        recent_signups=items[:10],
    )


@router.get("/payments", response_model=List[AdminPaymentItem], dependencies=[viewed("payments")])
async def get_admin_payments(db: AsyncSession = Depends(get_db)):
    """The latest checkouts, paid or not."""
    rows = await db.execute(
        select(Invoice, User.full_name, Business.name)
        .join(User, User.id == Invoice.user_id)
        .outerjoin(Business, Business.id == Invoice.business_id)
        .order_by(desc(Invoice.created_at), desc(Invoice.id))
        .limit(MAX_PAYMENTS)
    )

    return [
        AdminPaymentItem(
            id=invoice.id, invoice_number=invoice.invoice_number, customer=customer, business=business,
            plan_name=invoice.plan_name, billing_cycle=invoice.billing_cycle, currency=invoice.currency,
            amount=invoice.amount, coupon=invoice.coupon_applied, method=invoice.razorpay_method,
            status=payment_label(invoice), message=invoice.error_description,
            amount_refunded=invoice.amount_refunded, credit=(invoice.credit_paise or 0) / 100, dispute_id=invoice.dispute_id,
            can_end=invoice.entitles and invoice.period_end is not None and invoice.period_end > now_utc(), created_at=invoice.created_at, paid_at=invoice.paid_at,
        )
        for invoice, customer, business in rows
    ]


@router.post("/payments/{invoice_id}/activate")
async def activate_payment(
    invoice_id: RowId,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Accept a payment that did not match its order, and start the plan. The other choice is a
    refund at Razorpay, which reaches us as a webhook."""
    async with audit.audited(db, current_user.id, "payment.activate", "invoice", invoice_id):
        invoice = await payments.lock_invoice(db, Invoice.id == invoice_id)
        if invoice is None:
            raise HTTPException(status_code=404, detail="Payment not found")
        if invoice.status != INVOICE_REVIEW:
            raise HTTPException(status_code=409, detail="This payment does not wait for a decision.")
        if invoice.dispute_status == "lost":
            raise HTTPException(status_code=409, detail="The bank has returned this payment to the customer.")
        if invoice.dispute_status in DISPUTE_HOLDS or await payments.is_paused(db, invoice.user_id):
            raise HTTPException(
                status_code=409, detail="This payment or the customer's current plan is disputed. Settle that first.")
        invoice.error_code = invoice.error_description = None
        # The credit of the order may be gone, so it is calculated again.
        await payments.start_plan(db, invoice, as_planned=False)
    return {"id": invoice_id, "status": payment_label(invoice)}


@router.post("/payments/{invoice_id}/end-plan")
async def end_plan(
    invoice_id: RowId,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Cancel what this payment bought, for example after a partial refund. Moves no money."""
    async with audit.audited(db, current_user.id, "payment.end_plan", "invoice", invoice_id):
        invoice = await payments.lock_invoice(db, Invoice.id == invoice_id)
        if invoice is None:
            raise HTTPException(status_code=404, detail="Payment not found")
        if not invoice.entitles or invoice.period_end is None or invoice.period_end <= now_utc():
            raise HTTPException(status_code=409, detail="This payment has no running plan.")
        await payments.end_plan(db, invoice)
    return {"id": invoice_id, "status": payment_label(invoice)}


@router.post("/payments/{invoice_id}/check-dispute", response_model=DisputeCheck)
async def check_dispute(
    invoice_id: RowId,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Ask Razorpay about the dispute. A clear outcome is applied at once."""
    async with audit.audited(db, current_user.id, "payment.check_dispute", "invoice", invoice_id):
        dispute_id = await db.scalar(select(Invoice.dispute_id).where(Invoice.id == invoice_id))
        try:
            checked = await disputes.ask_razorpay(db, invoice_id, dispute_id) if dispute_id else None
        except RazorpayError:
            raise HTTPException(status_code=502, detail="Razorpay could not be asked. Please try again.")
        if checked is None:
            raise HTTPException(status_code=404, detail="This payment has no dispute.")
    deducted = checked.amount_deducted_paise
    return DisputeCheck(
        dispute_status=checked.dispute_status, payment_status=checked.payment_status, needs_decision=checked.needs_decision,
        amount_deducted=None if deducted is None else deducted / 100, amount_refunded=checked.amount_refunded_paise / 100,
    )


@router.post("/payments/{invoice_id}/resolve-dispute")
async def resolve_dispute(
    invoice_id: RowId,
    decision: DisputeDecision,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Decide about a dispute that Razorpay closed without a clear outcome."""
    async with audit.audited(db, current_user.id, f"payment.dispute_{decision.outcome}", "invoice", invoice_id):
        invoice = await payments.lock_invoice(db, Invoice.id == invoice_id)
        if invoice is None:
            raise HTTPException(status_code=404, detail="Payment not found")
        if not await disputes.resolve(db, invoice, decision.dispute_id, decision.outcome == "restore"):
            raise HTTPException(status_code=409, detail="This dispute does not wait for a decision.")
    return {"id": invoice_id, "status": payment_label(invoice)}


@router.get("/support-tickets", response_model=List[AdminTicketItem], dependencies=[viewed("support-tickets")])
async def get_admin_support_tickets(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(SupportTicket).order_by(desc(SupportTicket.created_at)).limit(200))
    return result.scalars().all()


@router.get("/users", response_model=List[AdminUserItem], dependencies=[viewed("users")])
async def get_admin_users(db: AsyncSession = Depends(get_db)):
    users = (await db.execute(select(User).order_by(desc(User.created_at)))).scalars().all()
    return await user_items(db, list(users))


@router.put("/users/{user_id}/status")
async def toggle_user_status(
    user_id: RowId,
    active: Optional[bool] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Suspend or reactivate. With `active`, repeating the request changes nothing."""
    names = {True: "user.reactivate", False: "user.suspend", None: "user.toggle_status"}
    async with audit.audited(db, current_user.id, names[active], "user", user_id) as entry:
        if user_id == current_user.id:
            raise HTTPException(status_code=400, detail="You cannot suspend your own account.")
        res = await db.execute(select(User).where(User.id == user_id).with_for_update())
        user = res.scalars().first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        wanted = not user.is_active if active is None else active
        entry.action = names[wanted]
        if wanted != user.is_active:
            user.is_active = wanted
            # Sessions from before a suspension must not work again after it.
            user.session_key = new_session_key()
        else:
            entry.outcome = audit.UNCHANGED
    await db.refresh(user)
    return {"id": user.id, "is_active": user.is_active, "status": "Active" if user.is_active else "Suspended"}


@router.get("/businesses", dependencies=[viewed("businesses")])
async def get_admin_businesses(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    biz_res = await db.execute(select(Business))
    businesses = biz_res.scalars().all()

    user_res = await db.execute(select(User))
    users = {u.id: u for u in user_res.scalars().all()}

    loc_res = await db.execute(select(Location))
    locations = loc_res.scalars().all()

    rev_res = await db.execute(select(Review))
    reviews = rev_res.scalars().all()
    without_totals = await locations_without_totals(db)

    result = []
    for b in businesses:
        user = users.get(b.user_id)
        b_locs = [l for l in locations if l.business_id == b.id]
        b_loc_ids = [l.id for l in b_locs]
        b_revs = [r for r in reviews if r.location_id in b_loc_ids]

        result.append({
            "id": b.id,
            "name": b.name,
            "user": user.full_name if user else "Unknown",
            "category": b.category or None,
            "city": b_locs[0].city if b_locs else None,
            "locations_count": len(b_locs),
            **review_totals(b_revs, available=without_totals.isdisjoint(b_loc_ids)),
        })
    return result


@router.get("/google-health", dependencies=[viewed("google-health")])
async def get_google_health(db: AsyncSession = Depends(get_db)):
    """Stored state of every Google connection. Never includes tokens."""
    rows = await db.execute(
        select(GoogleConnection, Business.name)
        .join(Business, Business.id == GoogleConnection.business_id)
        .order_by(GoogleConnection.status.desc(), Business.name)
    )
    linked = dict(
        (await db.execute(
            select(GoogleLocationLink.business_id, func.count()).group_by(GoogleLocationLink.business_id)
        )).tuples().all()
    )
    return [
        {
            "business_id": connection.business_id,
            "business_name": name,
            "google_email": connection.google_email,
            "status": connection.status,
            "linked_locations": linked.get(connection.business_id, 0),
            "last_verified_at": connection.last_verified_at,
            "refresh_token_expires_at": connection.refresh_token_expires_at,
        }
        for connection, name in rows
    ]


@router.get("/locations")
async def get_admin_locations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    biz_res = await db.execute(select(Business))
    businesses = {b.id: b for b in biz_res.scalars().all()}

    loc_res = await db.execute(select(Location))
    locations = loc_res.scalars().all()

    rev_res = await db.execute(select(Review))
    reviews = rev_res.scalars().all()
    without_totals = await locations_without_totals(db)

    result = []
    for l in locations:
        b = businesses.get(l.business_id)
        l_revs = [r for r in reviews if r.location_id == l.id]

        result.append({
            "id": l.id,
            "business_name": b.name if b else "TickReply Business",
            "location_name": l.name,
            "city": l.city,
            **review_totals(l_revs, available=l.id not in without_totals),
            "replies_posted": sum(1 for r in l_revs if r.published_by_us),
            # Not recorded: whether a reply was approved by a person or by the Auto mode.
            "auto_replies": None,
            "status": l.status,
        })
    return result


@router.get("/reviews")
async def get_admin_reviews(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The state of the latest reviews. Not who wrote them, nor any text: customer content is
    for the business it belongs to, and running the platform does not need it."""
    loc_res = await db.execute(select(Location))
    locations = {l.id: l for l in loc_res.scalars().all()}

    rev_res = await db.execute(select(Review).order_by(desc(Review.received_at), desc(Review.id)).limit(200))
    reviews = rev_res.scalars().all()

    result = []
    for r in reviews:
        loc = locations.get(r.location_id)
        result.append({
            "id": r.id,
            "location": loc.name if loc else "Main Outlet",
            "source": "Google" if r.google_review_id else "Manual",
            "rating": r.rating,
            "replyStage": r.reply_stage,
            "date": r.shown_date,
        })
    return result


@router.get("/plans", response_model=List[PlanResponse])
async def get_plans(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await ensure_plans_exist(db)
    res = await db.execute(select(Plan).order_by(Plan.price_inr))
    return res.scalars().all()


@router.post("/plans", response_model=PlanResponse)
async def create_plan(
    plan_in: PlanCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    async with audit.audited(db, current_user.id, "plan.create", "plan", plan_in.slug):
        # The unique index decides, so two requests at once cannot both pass a check.
        plan_id = await db.scalar(
            insert(Plan).values(**plan_in.model_dump())
            .on_conflict_do_nothing(index_elements=[Plan.slug]).returning(Plan.id)
        )
        if plan_id is None:
            raise HTTPException(status_code=409, detail="A plan with this slug already exists.")
        plan = await db.get_one(Plan, plan_id)
    await db.refresh(plan)
    return plan


async def coupon_responses(db: AsyncSession, rows: List[Coupon]) -> List[CouponResponse]:
    # Counted from the payments: the first coupons were created with invented uses.
    used = dict((await db.execute(
        select(Invoice.coupon_applied, func.count())
        .where(Invoice.verified_at.is_not(None), Invoice.status != INVOICE_REVIEW).group_by(Invoice.coupon_applied)
    )).tuples().all())
    names, now = {slug: plan.name for slug, plan in (await plans_by_slug(db)).items()}, now_utc()

    def status_of(coupon: Coupon) -> str:
        if not coupon.is_active or coupon.code in coupons.RETIRED or coupon.billing_cycles == ["annual"]:
            return "off"
        if coupons.is_expired(coupon, now):
            return "expired"
        return "used_up" if coupon.max_uses is not None and used.get(coupon.code, 0) >= coupon.max_uses else "active"

    return [
        CouponResponse(
            id=c.id, code=c.code, description=coupons.describe(c, names), note=c.discount_text, max_uses=c.max_uses,
            max_uses_per_user=c.max_uses_per_user, uses_count=used.get(c.code, 0), status=status_of(c),
        )
        for c in rows
    ]


@router.get("/coupons", response_model=List[CouponResponse])
async def get_coupons(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Coupon).order_by(desc(Coupon.is_active), Coupon.code))).scalars().all()
    return await coupon_responses(db, list(rows))


@router.post("/coupons", response_model=CouponResponse)
async def create_coupon(
    coupon_in: CouponCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    async with audit.audited(db, current_user.id, "coupon.create", "coupon", coupon_in.code):
        if coupon_in.code in coupons.RETIRED:
            raise HTTPException(status_code=409, detail="This code belongs to a coupon of the past and cannot be used again.")
        if (await db.execute(select(Coupon.id).where(Coupon.code == coupon_in.code))).first():
            raise HTTPException(status_code=409, detail="A coupon with this code already exists.")
        if set(coupon_in.plan_slugs or ()) - set(await plans_by_slug(db)):
            raise HTTPException(status_code=400, detail="One of the selected plans does not exist.")
        coupon = Coupon(**coupon_in.model_dump(exclude={"note"}), discount_text=coupon_in.note, billing_cycles=["monthly"])
        db.add(coupon)
    return (await coupon_responses(db, [coupon]))[0]


@router.delete("/coupons/{coupon_id}")
async def delete_coupon(
    coupon_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """One that was ever used in a checkout is only switched off: its uses must stay counted."""
    async with audit.audited(db, current_user.id, "coupon.delete", "coupon", coupon_id) as entry:
        res = await db.execute(select(Coupon).where(Coupon.id == coupon_id).with_for_update())
        coupon = res.scalars().first()
        if not coupon:
            raise HTTPException(status_code=404, detail="Coupon not found")
        entry.target_id = coupon.code
        if coupon.code in coupons.RETIRED:
            raise HTTPException(status_code=409, detail="This coupon is kept as a record. It is switched off.")
        used = (await db.execute(select(Invoice.id).where(Invoice.coupon_applied == coupon.code).limit(1))).first()
        if used:
            entry.action = "coupon.switch_off"
            coupon.is_active = False
        else:
            await db.delete(coupon)
    return {"status": "off" if used else "deleted", "id": coupon_id}


@router.get("/audit-log", response_model=List[AdminAuditItem])
async def get_audit_log(
    before: Optional[int] = Query(default=None, ge=1, le=2**63 - 1),
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """The latest entries, or those before the entry with the id `before`. There is no way to
    change or delete them."""
    stmt = (
        select(AdminAuditEvent, User.email)
        .outerjoin(User, User.id == AdminAuditEvent.actor_id)
        .order_by(desc(AdminAuditEvent.id))
        .limit(limit)
    )
    if before is not None:
        stmt = stmt.where(AdminAuditEvent.id < before)
    return [
        AdminAuditItem(
            id=e.id, occurred_at=e.occurred_at, actor_id=e.actor_id, actor_email=email, action=e.action,
            target_type=e.target_type, target_id=e.target_id, outcome=e.outcome,
        )
        for e, email in await db.execute(stmt)
    ]
