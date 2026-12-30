from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class InviteLinkCreate(BaseModel):
    role: str = "member"
    expires_in_days: int = 7
    max_uses: Optional[int] = None


class InviteLinkResponse(BaseModel):
    id: int
    space_id: int
    token: str
    role: str
    expires_at: datetime
    max_uses: Optional[int] = None
    use_count: int
    created_at: datetime

    class Config:
        from_attributes = True


class InviteLinkInspectResponse(BaseModel):
    token: str
    space_name: str
    inviter_name: str
    role: str
    expires_at: datetime
    is_valid: bool
