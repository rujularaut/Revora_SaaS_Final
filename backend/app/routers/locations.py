from typing import Dict, List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.exceptions import coded_error
from app.core.review_metrics import locations_without_totals, review_totals
from app.core.subscription import Entitlement, locations_in_plan, require_room_for_location
from app.routers.auth import get_current_user
from app.routers.plan_access import current_entitlement, require_plan
from app.models.user import User
from app.models.location import Location
from app.models.review import Review
from app.schemas.ids import RowId
from app.schemas.location import AUTO_REPLY_MODES, LocationCreate, LocationUpdate, LocationResponse

router = APIRouter(prefix="/locations", tags=["Locations Management"])


async def _with_totals(
    db: AsyncSession, business_id: int, locations: List[Location], entitlement: Entitlement
) -> List[LocationResponse]:
    """The totals come from the reviews, not from the columns of the location."""
    without_totals = await locations_without_totals(db, business_id)
    in_plan = await locations_in_plan(db, business_id, entitlement)
    reviews: Dict[int, List[Review]] = {}
    shown = [l.id for l in locations if l.id not in without_totals]
    for review in (await db.execute(select(Review).where(Review.location_id.in_(shown)))).scalars():
        reviews.setdefault(review.location_id, []).append(review)
    return [
        LocationResponse.model_validate(l).model_copy(
            update={
                **review_totals(reviews.get(l.id, []), available=l.id not in without_totals),
                "in_plan": l.id in in_plan,
            }
        )
        for l in locations
    ]


@router.get("", response_model=List[LocationResponse])
async def list_locations(
    current_user: User = Depends(get_current_user),
    entitlement: Entitlement = Depends(current_entitlement),
    db: AsyncSession = Depends(get_db),
):
    """
    List all locations belonging to the current user's business.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        return []

    stmt = select(Location).where(Location.business_id == business.id).order_by(Location.created_at, Location.id)
    result = await db.execute(stmt)
    locations = result.scalars().all()

    return await _with_totals(db, business.id, locations, entitlement)


@router.post("", response_model=LocationResponse, status_code=status.HTTP_201_CREATED)
async def create_location(
    req: LocationCreate,
    current_user: User = Depends(get_current_user),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new location under current user's business.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    await require_room_for_location(db, entitlement, business.id)
    location = Location(
        name=req.name.strip(),
        address=req.address.strip(),
        city=req.city.strip(),
        country=req.country or "India",
        auto_reply_mode=req.auto_reply_mode or "Safe",
        whatsapp=req.whatsapp or current_user.phone,
        business_id=business.id,
    )
    db.add(location)
    await db.commit()
    await db.refresh(location)
    return (await _with_totals(db, business.id, [location], entitlement))[0]


@router.put("/{location_id}", response_model=LocationResponse)
async def update_location(
    location_id: RowId,
    req: LocationUpdate,
    current_user: User = Depends(get_current_user),
    entitlement: Entitlement = Depends(current_entitlement),
    db: AsyncSession = Depends(get_db),
):
    """
    Update a specific location's information and auto-reply mode.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    stmt = select(Location).where(Location.id == location_id, Location.business_id == business.id)
    result = await db.execute(stmt)
    location = result.scalar_one_or_none()

    if not location:
        raise HTTPException(status_code=404, detail="Location not found")

    if req.auto_reply_mode not in (None, *AUTO_REPLY_MODES, location.auto_reply_mode):
        raise coded_error(422, "INVALID_AUTO_REPLY_MODE", "Choose Safe or Auto as the auto-reply mode.")
    if req.name is not None:
        location.name = req.name.strip()
    if req.address is not None:
        location.address = req.address.strip()
    if req.city is not None:
        location.city = req.city.strip()
    if req.country is not None:
        location.country = req.country.strip()
    if req.auto_reply_mode is not None:
        location.auto_reply_mode = req.auto_reply_mode
    if req.whatsapp is not None:
        location.whatsapp = req.whatsapp

    await db.commit()
    await db.refresh(location)
    return (await _with_totals(db, business.id, [location], entitlement))[0]


@router.delete("/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_location(
    location_id: RowId,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a location.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    # Locked before its reviews, in the same order as a review synchronization locks them.
    stmt = (
        select(Location)
        .where(Location.id == location_id, Location.business_id == business.id)
        .with_for_update()
    )
    result = await db.execute(stmt)
    location = result.scalar_one_or_none()

    if not location:
        raise HTTPException(status_code=404, detail="Location not found")

    await db.delete(location)
    await db.commit()
    return None
