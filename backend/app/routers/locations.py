from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.routers.auth import get_current_user
from app.models.user import User
from app.models.location import Location
from app.schemas.location import LocationCreate, LocationUpdate, LocationResponse

router = APIRouter(prefix="/locations", tags=["Locations Management"])


@router.get("", response_model=List[LocationResponse])
async def list_locations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    List all locations belonging to the current user's business.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        return []

    stmt = select(Location).where(Location.business_id == business.id).order_by(Location.created_at.asc())
    result = await db.execute(stmt)
    locations = result.scalars().all()

    # If first time and no locations exist, seed default initial location
    if not locations:
        default_loc = Location(
            name=f"{business.name} — Main Branch",
            address="12 FC Road",
            city="Pune",
            country="India",
            rating=4.8,
            total_reviews=142,
            pending_replies=3,
            negative_reviews=1,
            auto_reply_mode="Safe",
            whatsapp=current_user.phone or "+91 98xxx 12345",
            status="Connected",
            business_id=business.id,
        )
        db.add(default_loc)
        await db.commit()
        await db.refresh(default_loc)
        return [default_loc]

    return locations


@router.post("", response_model=LocationResponse, status_code=status.HTTP_201_CREATED)
async def create_location(
    req: LocationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new location under current user's business.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    location = Location(
        name=req.name.strip(),
        address=req.address.strip(),
        city=req.city.strip(),
        country=req.country or "India",
        auto_reply_mode=req.auto_reply_mode or "Safe",
        whatsapp=req.whatsapp or current_user.phone,
        rating=5.0,
        total_reviews=0,
        pending_replies=0,
        negative_reviews=0,
        status="Connected",
        business_id=business.id,
    )
    db.add(location)
    await db.commit()
    await db.refresh(location)
    return location


@router.put("/{location_id}", response_model=LocationResponse)
async def update_location(
    location_id: int,
    req: LocationUpdate,
    current_user: User = Depends(get_current_user),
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
    if req.status is not None:
        location.status = req.status

    await db.commit()
    await db.refresh(location)
    return location


@router.delete("/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_location(
    location_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete a location.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    stmt = select(Location).where(Location.id == location_id, Location.business_id == business.id)
    result = await db.execute(stmt)
    location = result.scalar_one_or_none()

    if not location:
        raise HTTPException(status_code=404, detail="Location not found")

    await db.delete(location)
    await db.commit()
    return None
