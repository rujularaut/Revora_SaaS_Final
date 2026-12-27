from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.ids import RowId


class GoogleAuthorizationResponse(BaseModel):
    authorization_url: str


class GoogleCompleteRequest(BaseModel):
    code: str = Field(min_length=1, max_length=2048)
    state: str = Field(min_length=1, max_length=256)


class GoogleLinkResponse(BaseModel):
    location_id: int
    location_name: str
    google_location: str
    google_title: str
    in_plan: bool = False
    review_sync_available: bool = False
    # The latest synchronization of its reviews, and when one last succeeded.
    reviews_sync_state: Literal["never", "running", "succeeded", "partial", "failed"] = "never"
    reviews_synced_at: Optional[datetime] = None
    reviews_sync_error: Optional[str] = None


class GoogleStatusResponse(BaseModel):
    configured: bool
    status: Literal["not_connected", "connected", "needs_reconnect"]
    # False when the stored state could not be confirmed with Google just now.
    verified: bool = False
    testing_mode: bool
    # False: the server refuses to copy reviews for this business/location.
    review_sync_available: bool = False
    google_email: Optional[str] = None
    connected_at: Optional[datetime] = None
    last_verified_at: Optional[datetime] = None
    refresh_token_expires_at: Optional[datetime] = None
    links: List[GoogleLinkResponse] = []


class GoogleDisconnectResponse(BaseModel):
    # False if access may still be listed in the user's Google account settings.
    revoked_at_google: bool


class GoogleAccountResponse(BaseModel):
    name: str
    display_name: str
    type: Optional[str] = None


class GoogleLocationResponse(BaseModel):
    name: str
    title: str
    address: str
    city: str
    linked_location_id: Optional[int] = None


class GoogleReviewSyncResponse(BaseModel):
    """Returned when Google's complete listing was read; plan-limited new reviews are reported."""
    location_id: int
    started_at: datetime
    finished_at: datetime
    total: int
    created: int
    updated: int
    unchanged: int
    skipped: int = 0
    skipped_reason: Optional[Literal["REVIEW_LIMIT_REACHED"]] = None
    # Stored earlier but no longer listed by Google. They are kept.
    not_returned: int
    # Retained for response compatibility; currently always zero.
    not_imported: int = 0


class GoogleLinkRequest(BaseModel):
    account: str = Field(pattern=r"^accounts/\d{1,30}$")
    google_location: str = Field(pattern=r"^locations/\d{1,30}$")
    # Omit to create a new TickReply location from the Google profile.
    location_id: Optional[RowId] = None
