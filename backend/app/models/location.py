from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, ForeignKey, Integer, Float, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import TimeStampedModel

if TYPE_CHECKING:
    from app.models.business import Business
    from app.models.review import Review


class LocationStatus:
    """Google connection state of a location. Only the Google integration changes it."""
    NOT_CONNECTED = "Not connected"
    CONNECTED = "Connected"
    NEEDS_RECONNECT = "Needs reconnect"


class Location(TimeStampedModel):
    __tablename__ = "locations"
    # Lets other tables require a location of their own business.
    __table_args__ = (UniqueConstraint("id", "business_id", name="uq_locations_id_business"),)

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str] = mapped_column(String(500), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    country: Mapped[str] = mapped_column(String(100), default="India", nullable=False)

    # Not maintained and never shown: app/core/review_metrics.py calculates these.
    rating: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    total_reviews: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pending_replies: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    negative_reviews: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    auto_reply_mode: Mapped[str] = mapped_column(String(50), default="Safe", nullable=False)
    whatsapp: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default=LocationStatus.NOT_CONNECTED, nullable=False)

    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)

    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="locations")
    reviews: Mapped[List["Review"]] = relationship(
        "Review",
        back_populates="location",
        cascade="all, delete-orphan",
        primaryjoin="foreign(Review.location_id) == Location.id",
    )
