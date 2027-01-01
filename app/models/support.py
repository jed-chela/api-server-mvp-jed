from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from app.database.base import Base


class SupportTicket(Base):
    """Customer support conversation thread for a user."""

    __tablename__ = "support_tickets"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    space_id = Column(Integer, ForeignKey("family_spaces.id", ondelete="SET NULL"), nullable=True)
    status = Column(String, default="open", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    messages = relationship(
        "SupportMessage",
        back_populates="ticket",
        cascade="all, delete-orphan",
        order_by="SupportMessage.id",
    )

    @property
    def title(self) -> str:
        """The start of the first message: people are not asked for a subject."""
        text = self.messages[0].content.strip() if self.messages else ""
        line = text.splitlines()[0] if text else "Photo"
        return line if len(line) <= 60 else line[:57].rstrip() + "..."


class SupportMessage(Base):
    """Individual message in a customer support ticket."""

    __tablename__ = "support_messages"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("support_tickets.id", ondelete="CASCADE"), index=True, nullable=False)
    sender_type = Column(String, nullable=False)  # user | staff
    sender_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    content = Column(String, nullable=False)
    media_url = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    ticket = relationship("SupportTicket", back_populates="messages")
