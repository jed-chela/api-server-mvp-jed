from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database.deps import get_current_user, get_db
from app.models.chat import ChannelMember, ChatChannel, ChatMessage
from app.models.family import FamilyMember
from app.models.user import User
from app.schemas.chat import (
    ChannelMembersAdd,
    ChatChannelCreate,
    ChatChannelDetail,
    ChatChannelResponse,
    ChatChannelUpdate,
    ChatMessageCreate,
    ChatMessageResponse,
    ChatReadRequest,
)
from app.services.family_service import check_members
from app.services.upload_service import delete_image

router = APIRouter(prefix="/chat", tags=["Chat"])


def _get_user_space_id(db: Session, user_id: int) -> int:
    member = db.query(FamilyMember).filter(FamilyMember.user_id == user_id).first()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is not part of any family space",
        )
    return member.space_id


def _ensure_default_channel(db: Session, space_id: int, actor_id: int) -> None:
    existing = (
        db.query(ChatChannel)
        .filter(ChatChannel.space_id == space_id, ChatChannel.is_default.is_(True))
        .first()
    )
    if existing:
        # Accounts that joined before new members were added automatically
        if not any(m.user_id == actor_id for m in existing.members):
            db.add(ChannelMember(channel_id=existing.id, user_id=actor_id))
            db.commit()
        return

    default_channel = ChatChannel(
        space_id=space_id,
        name="Family",
        is_direct=False,
        is_default=True,
        created_by=actor_id,
    )
    db.add(default_channel)
    db.flush()

    space_members = db.query(FamilyMember).filter(FamilyMember.space_id == space_id).all()
    for fm in space_members:
        db.add(ChannelMember(channel_id=default_channel.id, user_id=fm.user_id))
    db.commit()


def _other_person(channel: ChatChannel, viewer_id: int) -> Optional[User]:
    for member in channel.members:
        if member.user_id != viewer_id and member.user:
            return member.user
    return None


def _summary(db: Session, channel: ChatChannel, membership: ChannelMember) -> dict:
    viewer_id = membership.user_id
    last_msg = (
        db.query(ChatMessage)
        .filter(ChatMessage.channel_id == channel.id)
        .order_by(ChatMessage.id.desc())
        .first()
    )
    unread = db.query(ChatMessage).filter(
        ChatMessage.channel_id == channel.id,
        or_(ChatMessage.sender_id != viewer_id, ChatMessage.sender_id.is_(None)),
    )
    if membership.last_read_message_id is not None:
        unread = unread.filter(ChatMessage.id > membership.last_read_message_id)

    # A direct chat shows the other person, whoever is looking.
    name, image_url = channel.name, channel.image_url
    other = _other_person(channel, viewer_id) if channel.is_direct else None
    if other:
        name = f"{other.firstname} {other.surname}".strip() or other.email
        image_url = other.avatar_url

    return dict(
        id=channel.id,
        space_id=channel.space_id,
        name=name,
        is_direct=channel.is_direct,
        is_default=channel.is_default,
        image_url=image_url,
        created_by=channel.created_by,
        created_at=channel.created_at,
        unread_count=unread.count(),
        last_message=last_msg,
        member_count=len(channel.members),
    )


def _can_remove(db: Session, channel: ChatChannel, user_id: int) -> bool:
    if channel.is_direct or channel.is_default:
        return False
    if channel.created_by == user_id:
        return True
    member = (
        db.query(FamilyMember)
        .filter(FamilyMember.space_id == channel.space_id, FamilyMember.user_id == user_id)
        .first()
    )
    return bool(member and member.role == "manager")


def _detail(db: Session, channel: ChatChannel, membership: ChannelMember) -> ChatChannelDetail:
    return ChatChannelDetail(
        **_summary(db, channel, membership),
        members=[m.user for m in channel.members if m.user],
        can_remove_members=_can_remove(db, channel, membership.user_id),
    )


def _require_group(channel: ChatChannel) -> None:
    if channel.is_direct:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only group chats can be changed",
        )


def _require_channel_membership(
    db: Session, channel_id: int, space_id: int, user_id: int
) -> tuple[ChatChannel, ChannelMember]:
    channel = (
        db.query(ChatChannel)
        .filter(ChatChannel.id == channel_id, ChatChannel.space_id == space_id)
        .first()
    )
    if not channel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat channel not found",
        )

    membership = (
        db.query(ChannelMember)
        .filter(ChannelMember.channel_id == channel.id, ChannelMember.user_id == user_id)
        .first()
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat channel not found",
        )
    return channel, membership


@router.get("/channels", response_model=List[ChatChannelResponse])
def get_channels(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    _ensure_default_channel(db, space_id, current_user.id)

    memberships = (
        db.query(ChannelMember)
        .join(ChatChannel, ChatChannel.id == ChannelMember.channel_id)
        .filter(
            ChatChannel.space_id == space_id,
            ChannelMember.user_id == current_user.id,
        )
        .all()
    )

    return [_summary(db, m.channel, m) for m in memberships]


@router.post("/channels", response_model=ChatChannelResponse, status_code=status.HTTP_201_CREATED)
def create_channel(
    payload: ChatChannelCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)

    unique_member_ids = set(payload.member_ids)
    unique_member_ids.add(current_user.id)

    valid_user_ids = {
        fm.user_id
        for fm in db.query(FamilyMember)
        .filter(FamilyMember.space_id == space_id, FamilyMember.user_id.in_(unique_member_ids))
        .all()
    }
    if unique_member_ids != valid_user_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="All channel members must belong to your family space",
        )

    if payload.is_direct:
        if len(unique_member_ids) != 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A direct chat needs one other family member",
            )
        direct_chats = db.query(ChatChannel).filter(
            ChatChannel.space_id == space_id, ChatChannel.is_direct.is_(True)
        )
        for existing in direct_chats:
            if {m.user_id for m in existing.members} == unique_member_ids:
                mine = next(m for m in existing.members if m.user_id == current_user.id)
                return _summary(db, existing, mine)

    channel = ChatChannel(
        space_id=space_id,
        name=payload.name,
        is_direct=payload.is_direct,
        created_by=current_user.id,
    )
    db.add(channel)
    db.flush()

    for uid in unique_member_ids:
        db.add(ChannelMember(channel_id=channel.id, user_id=uid))

    db.commit()
    db.refresh(channel)
    mine = next(m for m in channel.members if m.user_id == current_user.id)
    return _summary(db, channel, mine)


@router.get("/channels/{channel_id}", response_model=ChatChannelDetail)
def get_channel(
    channel_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    channel, membership = _require_channel_membership(db, channel_id, space_id, current_user.id)
    return _detail(db, channel, membership)


@router.put("/channels/{channel_id}", response_model=ChatChannelDetail)
def update_channel(
    channel_id: int,
    payload: ChatChannelUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    channel, membership = _require_channel_membership(db, channel_id, space_id, current_user.id)
    _require_group(channel)

    if payload.name is not None:
        if not payload.name.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The group needs a name",
            )
        channel.name = payload.name.strip()
    old_image = channel.image_url
    if payload.image_url is not None:
        channel.image_url = payload.image_url
    db.commit()
    if old_image != channel.image_url:
        delete_image(old_image, "uploads")
    return _detail(db, channel, membership)


@router.post("/channels/{channel_id}/members", response_model=ChatChannelDetail)
def add_channel_members(
    channel_id: int,
    payload: ChannelMembersAdd,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    channel, membership = _require_channel_membership(db, channel_id, space_id, current_user.id)
    _require_group(channel)
    check_members(
        db, space_id, payload.user_ids, "Only members of your family space can be added"
    )
    present = {m.user_id for m in channel.members}
    for user_id in set(payload.user_ids) - present:
        db.add(ChannelMember(channel_id=channel.id, user_id=user_id))
    db.commit()
    db.refresh(channel)
    return _detail(db, channel, membership)


@router.delete("/channels/{channel_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_channel_member(
    channel_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Remove someone from a group, or leave it by giving your own id."""
    space_id = _get_user_space_id(db, current_user.id)
    channel, _ = _require_channel_membership(db, channel_id, space_id, current_user.id)
    _require_group(channel)
    if channel.is_default:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Everyone in the family stays in the family chat",
        )
    if user_id != current_user.id and not _can_remove(db, channel, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the group's creator or a family manager can remove members",
        )
    target = next((m for m in channel.members if m.user_id == user_id), None)
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="That person is not in this group",
        )

    if len(channel.members) > 1:
        db.delete(target)
        db.commit()
        return None

    # The last person left, so nobody can open it again.
    files = [channel.image_url] + [m.media_url for m in channel.messages]
    db.delete(channel)
    db.commit()
    for url in files:
        delete_image(url, "uploads")
    return None


@router.get("/channels/{channel_id}/messages", response_model=List[ChatMessageResponse])
def get_channel_messages(
    channel_id: int,
    limit: int = Query(20, ge=1, le=100),
    before_id: Optional[int] = Query(None),
    after_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    channel, _ = _require_channel_membership(db, channel_id, space_id, current_user.id)

    query = db.query(ChatMessage).filter(ChatMessage.channel_id == channel.id)
    if before_id is not None:
        query = query.filter(ChatMessage.id < before_id)
    if after_id is not None:
        query = query.filter(ChatMessage.id > after_id)
        return query.order_by(ChatMessage.id.asc()).limit(limit).all()

    messages = query.order_by(ChatMessage.id.desc()).limit(limit).all()
    messages.reverse()
    return messages


@router.post(
    "/channels/{channel_id}/messages",
    response_model=ChatMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def send_channel_message(
    channel_id: int,
    payload: ChatMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    channel, membership = _require_channel_membership(db, channel_id, space_id, current_user.id)

    if not payload.content.strip() and not payload.media_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Message content cannot be empty",
        )

    msg = ChatMessage(
        channel_id=channel.id,
        sender_id=current_user.id,
        content=payload.content.strip(),
        media_url=payload.media_url,
    )
    db.add(msg)
    db.flush()
    membership.last_read_message_id = msg.id
    db.commit()
    db.refresh(msg)
    return msg


@router.patch("/channels/{channel_id}/read")
def mark_channel_read(
    channel_id: int,
    payload: Optional[ChatReadRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    space_id = _get_user_space_id(db, current_user.id)
    channel, membership = _require_channel_membership(db, channel_id, space_id, current_user.id)

    target_id = payload.message_id if payload and payload.message_id else None
    if target_id is None:
        latest = (
            db.query(ChatMessage)
            .filter(ChatMessage.channel_id == channel.id)
            .order_by(ChatMessage.id.desc())
            .first()
        )
        target_id = latest.id if latest else None

    if target_id is not None:
        membership.last_read_message_id = target_id
        db.commit()

    return {"channel_id": channel.id, "last_read_message_id": membership.last_read_message_id}
