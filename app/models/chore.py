from sqlalchemy import Column, Integer, String, Date, DateTime, ForeignKey, Table
from sqlalchemy.orm import relationship
from datetime import datetime
from app.database.base import Base


chore_assignees = Table(
    "chore_assignees",
    Base.metadata,
    Column("chore_id", Integer, ForeignKey("chores.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
)


class Chore(Base):

    __tablename__ = "chores"

    id = Column(Integer, primary_key=True, index=True)
    space_id = Column(Integer, ForeignKey("family_spaces.id", ondelete="CASCADE"), index=True)
    title = Column(String, index=True)
    description = Column(String, nullable=True)
    # The first of `assignees`
    assignee_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    due_date = Column(Date, index=True, nullable=True)
    due_time = Column(String, nullable=True)  # e.g., "18:00"
    status = Column(String, default="open")  # "open" | "closed"
    points_reward = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    space = relationship("FamilySpace")
    assignee = relationship("User")
    assignees = relationship("User", secondary=chore_assignees)
