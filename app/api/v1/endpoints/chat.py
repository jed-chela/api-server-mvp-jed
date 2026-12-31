from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.deps import get_current_user, get_db
from app.models.chat import ChannelMember, ChatChannel, ChatMessage
from app.models.family import FamilyMember
from app.models.user import User
from app.schemas.chat import (
    ChatChannelCreate,
    ChatChannelResponse,
    ChatMessageCreate,
    ChatMessageResponse,
    ChatReadRequest,
)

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
    existing = db.query(ChatChannel).filter(ChatChannel.space_id == space_id).first()
    if existing:
        return

    default_channel = ChatChannel(
        space_id=space_id,
        name="Family",
        is_direct=False,
        created_by=actor_id,
    )
    db.add(default_channel)
    db.flush()

    space_members = db.query(FamilyMember).filter(FamilyMember.space_id == space_id).all()
    for fm in space_members:
        db.add(ChannelMember(channel_id=default_channel.id, user_id=fm.user_id))
    db.commit()


def _channel_name(channel: ChatChannel, viewer_id: int) -> str:
    """A direct chat is named after the other person, whoever is looking."""
    if channel.is_direct:
        for member in channel.members:
            if member.user_id != viewer_id and member.user:
                name = f"{member.user.firstname} {member.user.surname}".strip()
                return name or member.user.email
    return channel.name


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

    results: List[ChatChannelResponse] = []
    for membership in memberships:
        channel = membership.channel
        last_msg = (
            db.query(ChatMessage)
            .filter(ChatMessage.channel_id == channel.id)
            .order_by(ChatMessage.id.desc())
            .first()
        )
        unread_query = db.query(ChatMessage).filter(ChatMessage.channel_id == channel.id)
        if membership.last_read_message_id is not None:
            unread_query = unread_query.filter(ChatMessage.id > membership.last_read_message_id)
        unread_count = unread_query.filter(ChatMessage.sender_id != current_user.id).count()
        member_count = (
            db.query(ChannelMember).filter(ChannelMember.channel_id == channel.id).count()
        )

        results.append(
            ChatChannelResponse(
                id=channel.id,
                space_id=channel.space_id,
                name=_channel_name(channel, current_user.id),
                is_direct=channel.is_direct,
                created_by=channel.created_by,
                created_at=channel.created_at,
                unread_count=unread_count,
                last_message=last_msg,
                member_count=member_count,
            )
        )
    return results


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
                return next(c for c in get_channels(db, current_user) if c.id == existing.id)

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
    return ChatChannelResponse(
        id=channel.id,
        space_id=channel.space_id,
        name=_channel_name(channel, current_user.id),
        is_direct=channel.is_direct,
        created_by=channel.created_by,
        created_at=channel.created_at,
        unread_count=0,
        last_message=None,
        member_count=len(unique_member_ids),
    )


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
