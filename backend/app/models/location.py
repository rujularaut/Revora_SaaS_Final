from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, ForeignKey, Integer, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import TimeStampedModel

if TYPE_CHECKING:
    from app.models.business import Business
    from app.models.review import Review


class Location(TimeStampedModel):
    __tablename__ = "locations"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str] = mapped_column(String(500), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    country: Mapped[str] = mapped_column(String(100), default="India", nullable=False)

    rating: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    total_reviews: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pending_replies: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    negative_reviews: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    auto_reply_mode: Mapped[str] = mapped_column(String(50), default="Safe", nullable=False)
    whatsapp: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Connected", nullable=False)

    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)

    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="locations")
    reviews: Mapped[List["Review"]] = relationship("Review", back_populates="location", cascade="all, delete-orphan")
