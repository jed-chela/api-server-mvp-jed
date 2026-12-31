from pydantic import BaseModel
from datetime import date, datetime
from typing import Optional


class InviteCreate(BaseModel):

    type: str  # "email" or "username"
    value: str  # the email or username
    role: str = "member"
    display_name: Optional[str] = None
    birthdate: Optional[date] = None


class JoinRequest(BaseModel):

    # Must be true to move out of the family space the user is in now
    leave_current: bool = False


class InviteResponse(BaseModel):

    id: int
    space_id: int
    invite_type: str
    invite_value: str
    role: str
    status: str
    invited_by: Optional[int]
    space_name: Optional[str] = None
    inviter_name: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
