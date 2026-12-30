from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel

from app.schemas.user import UserResponse


class ChatChannelCreate(BaseModel):
    name: str
    member_ids: List[int] = []
    is_direct: bool = False


class ChatMessageCreate(BaseModel):
    content: str
    media_url: Optional[str] = None


class ChatReadRequest(BaseModel):
    message_id: Optional[int] = None


class ChatMessageResponse(BaseModel):
    id: int
    channel_id: int
    sender_id: Optional[int] = None
    content: str
    media_url: Optional[str] = None
    created_at: datetime
    sender: Optional[UserResponse] = None

    class Config:
        from_attributes = True


class ChatChannelResponse(BaseModel):
    id: int
    space_id: int
    name: str
    is_direct: bool
    created_by: Optional[int] = None
    created_at: datetime
    unread_count: int = 0
    last_message: Optional[ChatMessageResponse] = None
    member_count: int = 0

    class Config:
        from_attributes = True
