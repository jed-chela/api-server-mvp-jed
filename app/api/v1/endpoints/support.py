from datetime import datetime
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.deps import get_current_admin, get_current_user, get_db
from app.models.family import FamilyMember
from app.models.support import SupportMessage, SupportTicket
from app.models.user import User
from app.schemas.support import SupportMessageCreate, SupportMessageResponse

router = APIRouter(prefix="/support", tags=["Support"])


@router.get("/messages", response_model=List[SupportMessageResponse])
def get_support_messages(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ticket = (
        db.query(SupportTicket)
        .filter(SupportTicket.user_id == current_user.id, SupportTicket.status == "open")
        .order_by(SupportTicket.id.desc())
        .first()
    )
    if not ticket:
        return []

    return (
        db.query(SupportMessage)
        .filter(SupportMessage.ticket_id == ticket.id)
        .order_by(SupportMessage.id.asc())
        .all()
    )


@router.post("/messages", response_model=SupportMessageResponse, status_code=status.HTTP_201_CREATED)
def send_support_message(
    payload: SupportMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not payload.content.strip() and not payload.media_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Message content cannot be empty",
        )

    ticket = (
        db.query(SupportTicket)
        .filter(SupportTicket.user_id == current_user.id, SupportTicket.status == "open")
        .order_by(SupportTicket.id.desc())
        .first()
    )
    if not ticket:
        member = db.query(FamilyMember).filter(FamilyMember.user_id == current_user.id).first()
        ticket = SupportTicket(
            user_id=current_user.id,
            space_id=member.space_id if member else None,
            status="open",
        )
        db.add(ticket)
        db.flush()

    msg = SupportMessage(
        ticket_id=ticket.id,
        sender_type="user",
        sender_id=current_user.id,
        content=payload.content.strip(),
        media_url=payload.media_url,
    )
    ticket.updated_at = datetime.utcnow()
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


@router.post(
    "/tickets/{ticket_id}/reply",
    response_model=SupportMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def staff_reply_to_ticket(
    ticket_id: int,
    payload: SupportMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Support ticket not found",
        )

    msg = SupportMessage(
        ticket_id=ticket.id,
        sender_type="staff",
        sender_id=current_user.id,
        content=payload.content.strip(),
        media_url=payload.media_url,
    )
    ticket.updated_at = datetime.utcnow()
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg
