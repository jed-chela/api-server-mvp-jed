from typing import Iterable, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.chat import ChannelMember, ChatChannel
from app.models.family import FamilyMember
from app.models.invite import FamilyInvite
from app.models.invite_link import FamilyInviteLink
from app.models.user import User
from app.services.notification_service import notify_space_members


def check_members(
    db: Session,
    space_id: int,
    user_ids: Iterable[Optional[int]],
    detail: str,
    already: Iterable[Optional[int]] = (),
) -> None:
    """Refuse people outside the family.

    Ids in `already` are skipped, so an old record that names someone who has
    since left can still be edited.
    """
    wanted = set(user_ids) - set(already) - {None}
    if not wanted:
        return
    found = (
        db.query(FamilyMember.user_id)
        .filter(FamilyMember.space_id == space_id, FamilyMember.user_id.in_(wanted))
        .distinct()
        .count()
    )
    if found != len(wanted):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def leave_group_chats(db: Session, member: FamilyMember) -> None:
    """Direct chats stay, so the other person keeps the conversation."""
    groups = db.query(ChatChannel.id).filter(
        ChatChannel.space_id == member.space_id, ChatChannel.is_direct.is_(False)
    )
    db.query(ChannelMember).filter(
        ChannelMember.user_id == member.user_id, ChannelMember.channel_id.in_(groups)
    ).delete(synchronize_session=False)


def _leave_space(db: Session, member: FamilyMember) -> None:
    others = (
        db.query(FamilyMember)
        .filter(FamilyMember.space_id == member.space_id, FamilyMember.id != member.id)
        .all()
    )
    if others and member.role == "manager" and not any(m.role == "manager" for m in others):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Make another member a manager before you leave your family space",
        )
    if not others:
        # Nobody is left to manage it, so nobody new may join. Its data is kept.
        db.query(FamilyInviteLink).filter(
            FamilyInviteLink.space_id == member.space_id
        ).delete(synchronize_session=False)
        db.query(FamilyInvite).filter(
            FamilyInvite.space_id == member.space_id, FamilyInvite.status == "pending"
        ).update({FamilyInvite.status: "cancelled"}, synchronize_session=False)
    leave_group_chats(db, member)
    db.delete(member)


def join_space(
    db: Session,
    user: User,
    space_id: int,
    role: str,
    leave_current: bool,
    display_name: Optional[str] = None,
    birthdate=None,
) -> FamilyMember:
    """Add the user to a space without committing. A user is only ever in one."""
    current = db.query(FamilyMember).filter(FamilyMember.user_id == user.id).all()
    if any(m.space_id == space_id for m in current):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You are already a member of this family space",
        )
    if current and not leave_current:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User already belongs to a family space",
        )
    for member in current:
        _leave_space(db, member)

    new_member = FamilyMember(
        user_id=user.id,
        space_id=space_id,
        role=role,
        display_name=display_name,
        birthdate=birthdate,
    )
    db.add(new_member)

    # The shared chat is created with whoever is in the family at that moment.
    family_chat = (
        db.query(ChatChannel)
        .filter(
            ChatChannel.space_id == space_id,
            ChatChannel.is_default.is_(True),
        )
        .first()
    )
    if family_chat and not any(m.user_id == user.id for m in family_chat.members):
        db.add(ChannelMember(channel_id=family_chat.id, user_id=user.id))
    return new_member


def announce_member(db: Session, member: FamilyMember, user: User, how: str) -> None:
    name = f"{user.firstname} {user.surname}".strip() or user.email
    notify_space_members(
        db=db,
        space_id=member.space_id,
        actor_id=user.id,
        title="New family member",
        subtitle=f"{name} {how}",
        notification_type="member_joined",
        reference_id=member.id,
    )
