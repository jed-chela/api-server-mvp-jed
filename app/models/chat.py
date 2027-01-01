from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from app.database.base import Base


class ChatChannel(Base):
    """Group or direct chat channel within a family space."""

    __tablename__ = "chat_channels"

    id = Column(Integer, primary_key=True, index=True)
    space_id = Column(Integer, ForeignKey("family_spaces.id", ondelete="CASCADE"), index=True, nullable=False)
    name = Column(String, nullable=False)
    is_direct = Column(Boolean, default=False, nullable=False)
    # The chat everyone in the family belongs to
    is_default = Column(Boolean, default=False, nullable=False)
    image_url = Column(String, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    members = relationship("ChannelMember", back_populates="channel", cascade="all, delete-orphan")
    messages = relationship("ChatMessage", back_populates="channel", cascade="all, delete-orphan")


class ChannelMember(Base):
    """Membership and read cursor for a chat channel."""

    __tablename__ = "channel_members"

    id = Column(Integer, primary_key=True, index=True)
    channel_id = Column(Integer, ForeignKey("chat_channels.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    last_read_message_id = Column(Integer, nullable=True)
    joined_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    channel = relationship("ChatChannel", back_populates="members")
    user = relationship("User")


class ChatMessage(Base):
    """Message posted inside a family chat channel."""

    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    channel_id = Column(Integer, ForeignKey("chat_channels.id", ondelete="CASCADE"), index=True, nullable=False)
    sender_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    content = Column(String, nullable=False)
    media_url = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    channel = relationship("ChatChannel", back_populates="messages")
    sender = relationship("User")
