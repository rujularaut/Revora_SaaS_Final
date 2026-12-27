"""Google Business Profile connection and location linking."""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import google_client, google_connection, google_review_sync, rate_limit
from app.core.config import settings
from app.core.database import get_db
from app.models.business import Business
from app.models.google import GoogleLocationLink
from app.models.location import Location, LocationStatus
from app.models.user import User
from app.core.subscription import (
    Entitlement,
    locations_in_plan,
    require_location,
    require_room_for_location,
)
from app.routers.auth import get_current_user
from app.routers.plan_access import current_entitlement, require_plan
from app.schemas.ids import RowId
from app.schemas.google import (
    GoogleAccountResponse,
    GoogleAuthorizationResponse,
    GoogleCompleteRequest,
    GoogleDisconnectResponse,
    GoogleLinkRequest,
    GoogleLinkResponse,
    GoogleLocationResponse,
    GoogleReviewSyncResponse,
    GoogleStatusResponse,
)

router = APIRouter(prefix="/google", tags=["Google Business Profile"])

#: Names used by src/lib/countries.ts; other regions keep Google's region code.
COUNTRY_NAMES = {
    "IN": "India",
    "US": "United States",
    "GB": "United Kingdom",
    "AE": "United Arab Emirates",
    "CA": "Canada",
    "AU": "Australia",
    "DE": "Germany",
    "SG": "Singapore",
}


def get_business(current_user: User = Depends(get_current_user)) -> Business:
    """The signed-in user's own business; the only source of tenant identity here."""
    if not current_user.businesses:
        raise HTTPException(status_code=400, detail="No business associated with this user.")
    return current_user.businesses[0]


async def limit_google(business: Business = Depends(get_business)) -> None:
    """Google's quota is shared by all businesses. The status check is not limited here: it
    asks Google at most every few minutes."""
    await rate_limit.enforce(("google", str(business.id), 60, 600))


def _address(location: Dict[str, Any]) -> Dict[str, str]:
    raw = location.get("storefrontAddress") or {}
    region = str(raw.get("regionCode") or "")
    return {
        "address": ", ".join(str(line) for line in raw.get("addressLines") or [])[:500],
        "city": str(raw.get("locality") or "")[:100],
        "country": COUNTRY_NAMES.get(region, region),
    }


async def _status_for_plan(
    business: Business, entitlement: Entitlement, db: AsyncSession
) -> Dict[str, Any]:
    result = await google_connection.status(db, business.id)
    links = result.get("links", [])
    eligible_locations = await locations_in_plan(db, business.id, entitlement)
    for link in links:
        in_plan = link["location_id"] in eligible_locations
        link["in_plan"] = in_plan
        link["review_sync_available"] = (
            entitlement.has_access and in_plan and link["review_sync_available"]
        )
    result["links"] = links
    result["review_sync_available"] = any(
        link["review_sync_available"] for link in links
    )
    return result


@router.get("/status", response_model=GoogleStatusResponse)
async def get_status(
    business: Business = Depends(get_business),
    entitlement: Entitlement = Depends(current_entitlement),
    db: AsyncSession = Depends(get_db),
):
    return await _status_for_plan(business, entitlement, db)


@router.post("/oauth/start", response_model=GoogleAuthorizationResponse, dependencies=[Depends(require_plan), Depends(limit_google)])
async def start_oauth(business: Business = Depends(get_business), db: AsyncSession = Depends(get_db)):
    """Begin connecting or reconnecting; the browser then opens the returned URL."""
    return {"authorization_url": await google_connection.start(db, business.user_id, business.id)}


@router.post("/oauth/complete", response_model=GoogleStatusResponse, dependencies=[Depends(limit_google)])
async def complete_oauth(
    req: GoogleCompleteRequest,
    business: Business = Depends(get_business),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """Finish connecting. Google redirects to the frontend, which calls this with the
    user's session: a consent given in someone else's browser can never be attached."""
    try:
        await google_connection.complete(db, business.user_id, business.id, req.code, req.state)
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Another connection attempt just finished. Please refresh.")
    return await _status_for_plan(business, entitlement, db)


@router.post("/disconnect", response_model=GoogleDisconnectResponse)
async def disconnect(business: Business = Depends(get_business), db: AsyncSession = Depends(get_db)):
    return {"revoked_at_google": await google_connection.disconnect(db, business.id)}


@router.get("/accounts", response_model=List[GoogleAccountResponse], dependencies=[Depends(require_plan), Depends(limit_google)])
async def list_accounts(business: Business = Depends(get_business), db: AsyncSession = Depends(get_db)):
    accounts = await google_connection.call(db, business.id, google_client.list_accounts)
    return [
        {"name": a["name"], "display_name": a.get("accountName") or a["name"], "type": a.get("type")}
        for a in accounts
        if google_client.ACCOUNT_NAME.match(str(a.get("name")))
    ]


@router.get("/locations", response_model=List[GoogleLocationResponse], dependencies=[Depends(require_plan), Depends(limit_google)])
async def list_google_locations(
    account: str = Query(pattern=google_client.ACCOUNT_NAME.pattern),
    business: Business = Depends(get_business),
    db: AsyncSession = Depends(get_db),
):
    locations = await google_connection.call(
        db, business.id, lambda token: google_client.list_locations(token, account)
    )
    links = await db.execute(
        select(GoogleLocationLink.google_location_name, GoogleLocationLink.location_id).where(
            GoogleLocationLink.business_id == business.id
        )
    )
    linked = {name: location_id for name, location_id in links.all()}
    return [
        {
            "name": g["name"],
            "title": g.get("title") or g["name"],
            "address": _address(g)["address"],
            "city": _address(g)["city"],
            "linked_location_id": linked.get(g["name"]),
        }
        for g in locations
        if google_client.LOCATION_NAME.match(str(g.get("name")))
    ]


@router.post(
    "/links",
    response_model=GoogleLinkResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_plan), Depends(limit_google)],
)
async def link_location(
    req: GoogleLinkRequest,
    current_user: User = Depends(get_current_user),
    business: Business = Depends(get_business),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """Link a Google location to an existing TickReply location, or create one for it."""
    location = None
    if req.location_id is not None:
        location = (
            await db.execute(
                select(Location).where(Location.id == req.location_id, Location.business_id == business.id)
            )
        ).scalar_one_or_none()
        if not location:
            raise HTTPException(status_code=404, detail="Location not found")
        await require_location(db, entitlement, business.id, location.id)

    before = await google_connection.get_connection(db, business.id)
    subject = before.google_subject if before else None
    # Ask Google rather than trusting the request: this account must really have it.
    available = await google_connection.call(
        db, business.id, lambda token: google_client.list_locations(token, req.account)
    )
    google_location = next((g for g in available if g.get("name") == req.google_location), None)
    if google_location is None:
        raise HTTPException(status_code=404, detail="That Google location was not found in this account.")
    title = str(google_location.get("title") or req.google_location)[:255]

    if location is None:
        await require_room_for_location(db, entitlement, business.id)
    # Locked, so a disconnect or account change cannot interleave with the new link.
    connection = await google_connection.get_connection(db, business.id, lock=True)
    if (
        connection is None
        or connection.status != google_connection.CONNECTED
        or connection.google_subject != subject
    ):
        raise HTTPException(status_code=409, detail="The Google connection changed. Please try again.")

    try:
        if location is None:
            location = Location(
                name=title,
                **_address(google_location),
                whatsapp=current_user.phone,
                business_id=business.id,
            )
            db.add(location)
        location.status = LocationStatus.CONNECTED
        await db.flush()
        db.add(GoogleLocationLink(
            business_id=business.id,
            connection_id=connection.id,
            location_id=location.id,
            google_account_name=req.account,
            google_location_name=req.google_location,
            title=title,
        ))
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="This location is already linked. Unlink it first.")
    in_plan = location.id in await locations_in_plan(db, business.id, entitlement)
    return {
        "location_id": location.id,
        "location_name": location.name,
        "google_location": req.google_location,
        "google_title": title,
        "in_plan": in_plan,
        "review_sync_available": (
            entitlement.has_access
            and in_plan
            and settings.google_review_sync_enabled_for(business.id, location.id)
        ),
    }


@router.post("/links/{location_id}/sync-reviews", response_model=GoogleReviewSyncResponse)
async def sync_reviews(
    location_id: RowId,
    business: Business = Depends(get_business),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """Copy this one location's reviews from Google. Answers when it is done."""
    owned = select(Location.id).where(Location.id == location_id, Location.business_id == business.id)
    if (await db.execute(owned)).first():  # Otherwise the answer comes from below, as if it did not exist
        await require_location(db, entitlement, business.id, location_id)
    await db.commit()  # Do not hold a connection and an open transaction while Google answers
    # Google's quota is shared by all businesses.
    await rate_limit.enforce(("google-review-sync", str(business.id), 10, 600))
    return await google_review_sync.sync_location(
        business.id, location_id, entitlement.plan.reviews_limit
    )


@router.delete("/links/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_location(
    location_id: RowId,
    business: Business = Depends(get_business),
    db: AsyncSession = Depends(get_db),
):
    """Remove the link only; the TickReply location and its reviews stay."""
    row = (
        await db.execute(
            select(GoogleLocationLink, Location)
            .join(Location, Location.id == GoogleLocationLink.location_id)
            .where(GoogleLocationLink.location_id == location_id, GoogleLocationLink.business_id == business.id)
        )
    ).one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Location is not linked to Google")
    link, location = row
    location.status = LocationStatus.NOT_CONNECTED
    await db.delete(link)
    await db.commit()
