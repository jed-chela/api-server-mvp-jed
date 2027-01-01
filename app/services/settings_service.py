from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.deps import get_current_user, get_db
from app.models.family import FamilyMember
from app.models.settings import FamilySettings, UserSettings
from app.models.user import User
from app.schemas.settings import FamilySettingsData, UserSettingsData


def member_kind(role: Optional[str]) -> str:
    """Roles are free text such as "First Son" or "Mother-in-law"."""
    words = (role or "").strip().lower().split()
    if not words or words[-1] in ("member", "guest"):
        return "guest"  # joined by link, so nobody has said who they are
    if words[-1] in ("manager", "parent", "father", "mother"):
        return "parent"
    if words[-1] in ("child", "son", "daughter"):
        return "child"
    return "relative"


def family_settings(db: Session, space_id: int) -> FamilySettingsData:
    row = db.get(FamilySettings, space_id)
    return FamilySettingsData.model_validate(row) if row else FamilySettingsData()


def user_settings(db: Session, user_id: int) -> UserSettingsData:
    row = db.get(UserSettings, user_id)
    return UserSettingsData.model_validate(row) if row else UserSettingsData()


def in_quiet_hours(chosen: UserSettingsData, now: Optional[datetime] = None) -> bool:
    if not chosen.quiet_start or not chosen.quiet_end:
        return False
    local = (now or datetime.utcnow()) + timedelta(minutes=chosen.utc_offset_minutes)
    clock = local.strftime("%H:%M")
    if chosen.quiet_start <= chosen.quiet_end:
        return chosen.quiet_start <= clock < chosen.quiet_end
    return clock >= chosen.quiet_start or clock < chosen.quiet_end  # past midnight


def _membership(db: Session, user: User) -> Optional[FamilyMember]:
    return db.query(FamilyMember).filter(FamilyMember.user_id == user.id).first()


def _refuse(detail: str) -> None:
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


# Route dependencies. Someone without a family is left for the route to refuse.

def require_finance_access(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> None:
    member = _membership(db, user)
    if member and member_kind(member.role) == "child":
        if not family_settings(db, member.space_id).children_view_finance:
            _refuse("Your family manager has not shared expenses and budgets with children")


def require_photo_access(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> None:
    member = _membership(db, user)
    if member and member_kind(member.role) == "guest":
        if not family_settings(db, member.space_id).guests_view_photos:
            _refuse("Your family manager has not shared photos with guests")


def require_photo_changes(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> None:
    member = _membership(db, user)
    if member and member_kind(member.role) in ("relative", "guest"):
        if not family_settings(db, member.space_id).relatives_upload_photos:
            _refuse("Your family manager only lets parents and children change photos")


def check_may_complete(db: Session, member: FamilyMember) -> None:
    if member_kind(member.role) == "child":
        if not family_settings(db, member.space_id).children_complete_chores:
            _refuse("Ask a parent to mark this chore for you")


def check_may_set_points(member: FamilyMember) -> None:
    """Otherwise a child could hand themselves points."""
    if member_kind(member.role) != "parent":
        _refuse("Only a parent can set the points for a chore")


def visible_members(db: Session, viewer: FamilyMember, members: list[FamilyMember]) -> list[dict]:
    """Members as this viewer may see them."""
    chosen = family_settings(db, viewer.space_id)
    sees_all = member_kind(viewer.role) == "parent"
    shown = []
    for m in members:
        own = m.user_id == viewer.user_id
        show_role = sees_all or own or chosen.show_relationships or m.role == "manager"
        shown.append(
            dict(
                id=m.id,
                user_id=m.user_id,
                space_id=m.space_id,
                role=m.role if show_role else "member",
                display_name=m.display_name,
                birthdate=m.birthdate if sees_all or own or chosen.show_birthdays else None,
                joined_at=m.joined_at,
                user=m.user,
            )
        )
    return shown
