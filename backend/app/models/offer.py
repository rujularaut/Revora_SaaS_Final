from sqlalchemy import Column, Integer, String, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from app.models.base import TimeStampedModel


class Offer(TimeStampedModel):
    __tablename__ = "offers"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(String(1000), nullable=True)
    discount = Column(String(100), nullable=False, default="10% OFF")
    code = Column(String(50), nullable=False, index=True)
    valid_until = Column(String(100), nullable=True, default="Valid for 30 days")
    platform = Column(String(50), nullable=False, default="Google & WhatsApp")
    is_active = Column(Boolean, default=True, index=True)

    business_id = Column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    business = relationship("Business", backref="offers")
