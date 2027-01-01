from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.budget import Budget, Expense
from app.models.chat import ChatChannel, ChatMessage
from app.models.family import FamilyMember, FamilySpace
from app.models.invite import FamilyInvite
from app.models.otp import OTP
from app.models.photo import Album, Photo
from app.models.support import SupportMessage, SupportTicket
from app.models.user import User
from app.services.family_service import leave_space
from app.services.upload_service import delete_image


def _space_files(db: Session, space_id: int) -> list[str]:
    queries = [
        db.query(Photo.file_path).join(Album).filter(Album.space_id == space_id),
        db.query(Expense.receipt_url).join(Budget).filter(Budget.space_id == space_id),
        db.query(ChatMessage.media_url)
        .join(ChatChannel, ChatMessage.channel_id == ChatChannel.id)
        .filter(ChatChannel.space_id == space_id),
        db.query(ChatChannel.image_url).filter(ChatChannel.space_id == space_id),
    ]
    return [url for query in queries for (url,) in query if url]


def delete_account(db: Session, user: User) -> None:
    """Delete a user. What they added to a family that lives on stays there,
    without their name; a family with nobody else in it is deleted too."""
    files = [user.avatar_url]
    files += [
        url
        for (url,) in db.query(SupportMessage.media_url)
        .join(SupportTicket, SupportMessage.ticket_id == SupportTicket.id)
        .filter(SupportTicket.user_id == user.id)
        if url
    ]

    for member in db.query(FamilyMember).filter(FamilyMember.user_id == user.id).all():
        space_id = member.space_id
        alone = not (
            db.query(FamilyMember.id)
            .filter(FamilyMember.space_id == space_id, FamilyMember.user_id != user.id)
            .first()
        )
        if alone:
            files += _space_files(db, space_id)
            # The database removes everything that belongs to the space.
            db.query(FamilySpace).filter(FamilySpace.id == space_id).delete(
                synchronize_session=False
            )
        else:
            try:
                leave_space(db, member)
            except HTTPException:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Make another member a manager before you delete your account",
                )

    db.query(OTP).filter(func.lower(OTP.email) == user.email.lower()).delete(
        synchronize_session=False
    )
    invited = (FamilyInvite.invite_type == "email") & (
        func.lower(FamilyInvite.invite_value) == user.email.lower()
    )
    if user.username:
        invited |= (FamilyInvite.invite_type == "username") & (
            FamilyInvite.invite_value == user.username
        )
    db.query(FamilyInvite).filter(invited).delete(synchronize_session=False)
    db.flush()
    db.query(User).filter(User.id == user.id).delete(synchronize_session=False)
    db.commit()

    for url in files:
        for folder in ("avatars", "photos", "uploads"):
            delete_image(url, folder)
