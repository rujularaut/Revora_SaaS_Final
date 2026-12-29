from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated, Literal, Optional, get_args

from app.schemas.text import Storable

AutoReplyMode = Literal["Safe", "Auto"]
AUTO_REPLY_MODES = get_args(AutoReplyMode)
LocationName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255), Storable]


class LocationBase(BaseModel):
    name: LocationName
    address: Annotated[str, Storable] = Field(max_length=500)
    city: Annotated[str, Storable] = Field(max_length=100)
    country: Optional[Annotated[str, Storable]] = Field(default="India", max_length=100)
    auto_reply_mode: Optional[AutoReplyMode] = "Safe"
    whatsapp: Optional[Annotated[str, Storable]] = Field(default=None, max_length=50)


class LocationCreate(LocationBase):
    pass


class LocationUpdate(BaseModel):
    name: Optional[LocationName] = None
    address: Optional[Annotated[str, Storable]] = Field(default=None, max_length=500)
    city: Optional[Annotated[str, Storable]] = Field(default=None, max_length=100)
    country: Optional[Annotated[str, Storable]] = Field(default=None, max_length=100)
    # One of AUTO_REPLY_MODES, or an older value that the location already has: the form sends it back.
    auto_reply_mode: Optional[str] = Field(default=None, max_length=50)
    whatsapp: Optional[Annotated[str, Storable]] = Field(default=None, max_length=50)


class LocationResponse(BaseModel):
    id: int
    name: str
    address: str
    city: str
    country: str
    # None: unavailable, see app/core/review_metrics.py. No rating also means no reviews.
    rating: Optional[float] = None
    total_reviews: Optional[int] = None
    pending_replies: Optional[int] = None
    negative_reviews: Optional[int] = None
    auto_reply_mode: str
    whatsapp: Optional[str] = None
    status: str
    # False: paused, because the plan covers fewer locations than there are.
    in_plan: bool = True
    business_id: int

    class Config:
        from_attributes = True
