from pydantic import BaseModel, EmailStr, computed_field
from typing import Optional
from datetime import date


class UserCreate(BaseModel):

    firstname: str
    surname: str
    email: EmailStr
    username: Optional[str] = None
    password: Optional[str] = None


class UserUpdate(BaseModel):
    firstname: Optional[str] = None
    surname: Optional[str] = None
    username: Optional[str] = None
    phone_number: Optional[str] = None
    country_code: Optional[str] = None
    preferred_language: Optional[str] = None
    date_of_birth: Optional[date] = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class UserPublic(BaseModel):
    """A user as other family members see them, so without the date of birth."""

    id: int
    firstname: str
    surname: str
    email: EmailStr
    username: Optional[str] = None
    phone_number: Optional[str] = None
    country_code: Optional[str] = None
    preferred_language: Optional[str] = None
    avatar_url: Optional[str] = None

    @computed_field
    @property
    def name(self) -> str:
        return f"{self.firstname} {self.surname}".strip()

    class Config:
        from_attributes = True


class UserResponse(UserPublic):
    """The account's own view."""
    date_of_birth: Optional[date] = None
    email_verified: bool = False


class DeleteAccountRequest(BaseModel):
    password: str
