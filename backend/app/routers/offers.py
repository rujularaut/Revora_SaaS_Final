from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.routers.auth import get_current_user
from app.routers.plan_access import require_plan
from app.models.user import User
from app.models.offer import Offer
from app.schemas.ids import RowId
from app.schemas.offer import OfferCreate, OfferUpdate, OfferResponse

router = APIRouter(prefix="/offers", tags=["Offers & Promotions"])


@router.get("", response_model=List[OfferResponse])
async def list_offers(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    List all promotional offers for the current user's business.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        return []

    stmt = select(Offer).where(Offer.business_id == business.id).order_by(Offer.id.desc())
    res = await db.execute(stmt)
    return res.scalars().all()


@router.post("", response_model=OfferResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_plan)])
async def create_offer(
    req: OfferCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new promotional offer / campaign for the business.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business registered for current user.")

    offer = Offer(
        title=req.title.strip(),
        description=req.description.strip() if req.description else "",
        discount=req.discount.strip(),
        code=req.code.strip().upper(),
        valid_until=req.valid_until or "Valid for 30 days",
        platform=req.platform or "Google & WhatsApp",
        is_active=req.is_active,
        business_id=business.id,
    )
    db.add(offer)
    await db.commit()
    await db.refresh(offer)
    return offer


@router.put("/{offer_id}", response_model=OfferResponse)
async def update_offer(
    offer_id: RowId,
    req: OfferUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Update an existing promotional offer.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business registered for current user.")

    stmt = select(Offer).where(Offer.id == offer_id, Offer.business_id == business.id)
    res = await db.execute(stmt)
    offer = res.scalar_one_or_none()

    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")

    if req.title is not None:
        offer.title = req.title.strip()
    if req.description is not None:
        offer.description = req.description.strip()
    if req.discount is not None:
        offer.discount = req.discount.strip()
    if req.code is not None:
        offer.code = req.code.strip().upper()
    if req.valid_until is not None:
        offer.valid_until = req.valid_until
    if req.platform is not None:
        offer.platform = req.platform
    if req.is_active is not None:
        offer.is_active = req.is_active

    await db.commit()
    await db.refresh(offer)
    return offer


@router.patch("/{offer_id}/toggle", response_model=OfferResponse)
async def toggle_offer_status(
    offer_id: RowId,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Toggle active/inactive status of a promotional offer.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business registered for current user.")

    stmt = select(Offer).where(Offer.id == offer_id, Offer.business_id == business.id)
    res = await db.execute(stmt)
    offer = res.scalar_one_or_none()

    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")

    offer.is_active = not offer.is_active
    await db.commit()
    await db.refresh(offer)
    return offer


@router.delete("/{offer_id}")
async def delete_offer(
    offer_id: RowId,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a promotional offer.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business registered for current user.")

    stmt = select(Offer).where(Offer.id == offer_id, Offer.business_id == business.id)
    res = await db.execute(stmt)
    offer = res.scalar_one_or_none()

    if not offer:
        raise HTTPException(status_code=404, detail="Offer not found")

    await db.delete(offer)
    await db.commit()
    return {"message": "Offer deleted successfully"}
