from datetime import datetime
from typing import Optional
from pydantic import BaseModel

from app.services.upload_service import UploadUrl


class SupportMessageCreate(BaseModel):
    content: str
    media_url: Optional[UploadUrl] = None


class SupportMessageResponse(BaseModel):
    id: int
    ticket_id: int
    sender_type: str
    sender_id: Optional[int] = None
    content: str
    media_url: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
