from datetime import datetime
from typing import Annotated, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.core.database import get_db
from app.core.rate_limit import enforce
from app.routers.auth import get_current_user
from app.models.user import User
from app.models.support import SupportTicket
from app.schemas.text import Storable

router = APIRouter(prefix="/support", tags=["Support"])


class CreateTicketRequest(BaseModel):
    subject: Annotated[str, Storable] = Field(min_length=3, max_length=255)
    category: Annotated[str, Storable] = Field(default="Technical Support", max_length=100)
    description: Annotated[str, Storable] = Field(min_length=5, max_length=5000)
    priority: Annotated[str, Storable] = Field(default="Normal", max_length=50)


class TicketResponse(BaseModel):
    id: int
    subject: str
    category: str
    description: str
    priority: str
    status: str
    user_email: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


@router.get("/tickets", response_model=List[TicketResponse])
async def list_user_tickets(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all support tickets filed by current logged in user.
    """
    res = await db.execute(
        select(SupportTicket)
        .where(SupportTicket.user_id == current_user.id)
        .order_by(desc(SupportTicket.created_at))
    )
    return res.scalars().all()


@router.post("/tickets", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
async def create_ticket(
    req: CreateTicketRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Submit a new support ticket and record it in PostgreSQL.
    """
    await enforce(("support-ticket", str(current_user.id), 10, 3600))
    business_id = current_user.businesses[0].id if current_user.businesses else None

    ticket = SupportTicket(
        user_id=current_user.id,
        business_id=business_id,
        subject=req.subject.strip(),
        category=req.category,
        description=req.description.strip(),
        priority=req.priority,
        status="Open",
        user_email=current_user.email,
    )
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)

    return ticket
