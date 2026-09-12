from typing import Optional, TYPE_CHECKING
from sqlalchemy import String, Text, ForeignKey, Integer, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import TimeStampedModel

if TYPE_CHECKING:
    from app.models.business import Business
    from app.models.location import Location


class Review(TimeStampedModel):
    __tablename__ = "reviews"

    reviewer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    avatar_initials: Mapped[str] = mapped_column(String(10), default="EV", nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    review_date: Mapped[str] = mapped_column(String(100), default="Just now", nullable=False)
    
    sentiment: Mapped[str] = mapped_column(String(50), default="Positive", nullable=False)  # Positive, Neutral, Negative
    ai_draft: Mapped[str] = mapped_column(Text, default="", nullable=False)
    owner_action: Mapped[str] = mapped_column(String(50), default="Pending", nullable=False)  # Pending, YES, EDIT, SKIP
    reply_status: Mapped[str] = mapped_column(String(50), default="Waiting", nullable=False)  # Waiting, Posted, Pending, Skipped, Failed
    final_reply_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    location_id: Mapped[int] = mapped_column(Integer, ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)

    # Relationships
    location: Mapped["Location"] = relationship("Location", back_populates="reviews")
    business: Mapped["Business"] = relationship("Business", back_populates="reviews")
