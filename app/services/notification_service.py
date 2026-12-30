from typing import Optional
from sqlalchemy.orm import Session

from app.models.family import FamilyMember
from app.models.notification import Notification


def notify_space_members(
    db: Session,
    space_id: int,
    actor_id: Optional[int],
    title: str,
    subtitle: Optional[str],
    notification_type: str,
    reference_id: Optional[int] = None,
) -> None:
    """Create notifications for all members of a space except the actor."""
    members = (
        db.query(FamilyMember)
        .filter(FamilyMember.space_id == space_id)
        .all()
    )
    created = False
    for member in members:
        if actor_id is not None and member.user_id == actor_id:
            continue
        db.add(
            Notification(
                space_id=space_id,
                user_id=member.user_id,
                title=title,
                subtitle=subtitle,
                type=notification_type,
                reference_id=reference_id,
            )
        )
        created = True
    if created:
        db.commit()
