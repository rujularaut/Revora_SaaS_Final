from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import TimeStampedModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.location import Location
    from app.models.settings import AISettings, WhatsAppSettings
    from app.models.review import Review


class Business(TimeStampedModel):
    __tablename__ = "businesses"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), default="Restaurant", nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    # Relationships
    owner: Mapped["User"] = relationship("User", back_populates="businesses")
    locations: Mapped[List["Location"]] = relationship("Location", back_populates="business", cascade="all, delete-orphan")
    ai_settings: Mapped[Optional["AISettings"]] = relationship("AISettings", back_populates="business", uselist=False, cascade="all, delete-orphan")
    whatsapp_settings: Mapped[Optional["WhatsAppSettings"]] = relationship("WhatsAppSettings", back_populates="business", uselist=False, cascade="all, delete-orphan")
    reviews: Mapped[List["Review"]] = relationship("Review", back_populates="business", cascade="all, delete-orphan")
