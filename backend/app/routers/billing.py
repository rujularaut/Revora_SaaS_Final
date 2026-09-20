import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.core.database import get_db
from app.routers.auth import get_current_user
from app.models.user import User
from app.models.admin import Plan, Coupon
from app.models.billing import Invoice
from app.routers.plans import ensure_plans_exist

router = APIRouter(prefix="/billing", tags=["Billing"])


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
    discount_amount: float
    coupon_applied: Optional[str] = None
    payment_method: str
    status: str
    created_at: datetime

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


@router.get("/subscription", response_model=SubscriptionStatusResponse)
async def get_subscription_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get user's live subscription details from PostgreSQL.
    """
    await ensure_plans_exist(db)
    slug = current_user.current_plan_slug or "starter"
    res = await db.execute(select(Plan).where(Plan.slug == slug))
    plan = res.scalar_one_or_none()

    if not plan:
        res = await db.execute(select(Plan).where(Plan.slug == "starter"))
        plan = res.scalar_one()

    return SubscriptionStatusResponse(
        current_plan_slug=plan.slug,
        plan_name=plan.name,
        billing_cycle=current_user.billing_cycle or "monthly",
        subscription_status=current_user.subscription_status or "trial",
        subscription_renews_at=current_user.subscription_renews_at,
        locations_limit=plan.locations_limit,
        reviews_limit=plan.reviews_limit,
        features=plan.features or [],
    )


@router.post("/subscribe")
async def subscribe_plan(
    req: SubscribeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Process subscription upgrade/change, calculate discounts, update user in DB, and log Invoice.
    """
    await ensure_plans_exist(db)
    plan_res = await db.execute(select(Plan).where(Plan.slug == req.plan_slug.lower().strip()))
    plan = plan_res.scalar_one_or_none()

    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Specified plan not found.")

    # Determine base price according to user's country
    is_india = (current_user.country or "India").lower() == "india"
    currency = "INR" if is_india else "USD"
    base_price = float(plan.price_inr if is_india else plan.price_usd)

    # Annual billing discount: 12 months with 20% discount
    if req.billing_cycle.lower() == "annual":
        base_price = round(base_price * 12 * 0.8, 2)

    discount_amount = 0.0
    applied_coupon = None

    if req.coupon_code:
        c_res = await db.execute(select(Coupon).where(Coupon.code == req.coupon_code.strip().upper(), Coupon.is_active == True))
        coupon = c_res.scalar_one_or_none()
        if coupon:
            applied_coupon = coupon.code
            discount_amount = round(base_price * (coupon.discount_percent / 100.0), 2)
            coupon.uses_count += 1

    final_amount = max(0.0, round(base_price - discount_amount, 2))

    # Calculate renewal date
    days_to_add = 365 if req.billing_cycle.lower() == "annual" else 30
    renewal_date = datetime.now(timezone.utc) + timedelta(days=days_to_add)

    # Update User in PostgreSQL
    current_user.current_plan_slug = plan.slug
    current_user.billing_cycle = req.billing_cycle.lower()
    current_user.subscription_status = "active"
    current_user.subscription_renews_at = renewal_date

    # Create Invoice record in DB
    business_id = current_user.businesses[0].id if current_user.businesses else None
    invoice = Invoice(
        invoice_number=f"REV-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
        user_id=current_user.id,
        business_id=business_id,
        plan_name=plan.name,
        plan_slug=plan.slug,
        billing_cycle=req.billing_cycle.lower(),
        currency=currency,
        amount=final_amount,
        discount_amount=discount_amount,
        coupon_applied=applied_coupon,
        payment_method=req.payment_method or "Razorpay / Card",
        status="Paid",
    )
    db.add(invoice)
    await db.commit()

    return {
        "message": f"Successfully subscribed to {plan.name} plan!",
        "plan_slug": plan.slug,
        "amount_paid": final_amount,
        "currency": currency,
        "invoice_number": invoice.invoice_number,
        "renews_at": renewal_date.isoformat(),
    }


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
            <div class="logo">REVORA AI</div>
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
                <td colspan="2">Total Paid</td>
                <td style="text-align: right; color: #0f172a;">{symbol}{invoice.amount:.2f} {invoice.currency}</td>
            </tr>
        </tbody>
    </table>

    <div class="footer">
        Thank you for trusting Revora AI to power your business growth.<br>
        Questions? Contact support@revora.ai
    </div>
</body>
</html>"""
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html_content, headers={"Content-Disposition": f"inline; filename={invoice.invoice_number}.html"})


@router.post("/webhook")
async def payment_webhook(payload: dict):
    """
    Plug-and-play webhook receiver for Stripe / Razorpay payment notifications.
    """
    event_type = payload.get("type") or payload.get("event") or "payment.succeeded"
    return {"status": "received", "event": event_type, "note": "Plug-and-play payment webhook processed."}

