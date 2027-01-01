from sqlalchemy import Boolean, Column, ForeignKey, Integer, String

from app.database.base import Base


class FamilySettings(Base):
    """What a family's managers allow. No row means the defaults in the schema."""

    __tablename__ = "family_settings"

    space_id = Column(Integer, ForeignKey("family_spaces.id", ondelete="CASCADE"), primary_key=True)
    children_view_finance = Column(Boolean, nullable=False)
    guests_view_photos = Column(Boolean, nullable=False)
    relatives_upload_photos = Column(Boolean, nullable=False)
    children_complete_chores = Column(Boolean, nullable=False)
    approve_points = Column(Boolean, nullable=False)
    show_birthdays = Column(Boolean, nullable=False)
    show_relationships = Column(Boolean, nullable=False)


class UserSettings(Base):

    __tablename__ = "user_settings"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    push_notifications = Column(Boolean, nullable=False)
    email_notifications = Column(Boolean, nullable=False)
    # Local "HH:MM" times; both empty means no quiet hours
    quiet_start = Column(String, nullable=True)
    quiet_end = Column(String, nullable=True)
    utc_offset_minutes = Column(Integer, nullable=False)
