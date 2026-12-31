from pydantic import BaseModel
from datetime import date, datetime
from typing import List, Optional
from app.schemas.user import UserResponse


class FamilySpaceBase(BaseModel):
    name: str
    family_size: int
    priorities: Optional[str] = None


class FamilySpaceCreate(FamilySpaceBase):
    pass


class FamilySpaceUpdate(BaseModel):
    name: str


class FamilyMemberBase(BaseModel):
    user_id: int
    role: str  # "parent" | "child"


class FamilyMemberCreate(FamilyMemberBase):
    pass


class FamilyMemberUpdate(BaseModel):
    role: Optional[str] = None
    display_name: Optional[str] = None
    birthdate: Optional[date] = None
    passport: Optional[str] = None


class FamilyMemberResponse(BaseModel):
    id: int
    user_id: int
    space_id: int
    role: str
    display_name: Optional[str] = None
    birthdate: Optional[date] = None
    joined_at: datetime
    user: Optional[UserResponse] = None

    class Config:
        from_attributes = True


class FamilyMemberDetailResponse(FamilyMemberResponse):
    passport: Optional[str] = None


class FamilySpaceResponse(FamilySpaceBase):
    id: int
    created_at: datetime
    members: List[FamilyMemberResponse] = []

    class Config:
        from_attributes = True
