from typing import Optional
from sqlalchemy import String, Text, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import TimeStampedModel


class SupportTicket(TimeStampedModel):
    __tablename__ = "support_tickets"

    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True)
    
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), default="Technical Support", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(50), default="Normal", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Open", nullable=False)
    user_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
