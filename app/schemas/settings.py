from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ClockTime = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class FamilySettingsData(BaseModel):
    """The values here are the defaults for a family that has not changed them."""

    model_config = ConfigDict(from_attributes=True)

    children_view_finance: bool = False
    guests_view_photos: bool = True
    relatives_upload_photos: bool = True
    children_complete_chores: bool = True
    approve_points: bool = False
    show_birthdays: bool = True
    show_relationships: bool = True


class FamilySettingsResponse(FamilySettingsData):
    can_edit: bool


class UserSettingsData(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    push_notifications: bool = True
    email_notifications: bool = False
    quiet_start: Optional[ClockTime] = None
    quiet_end: Optional[ClockTime] = None
    utc_offset_minutes: int = Field(0, ge=-840, le=840)

    @model_validator(mode="after")
    def both_times_or_none(self):
        if (self.quiet_start is None) != (self.quiet_end is None):
            raise ValueError("Quiet hours need a start and an end time")
        return self
