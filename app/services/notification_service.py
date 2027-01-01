from typing import Optional
from sqlalchemy.orm import Session

from app.models.family import FamilyMember
from app.models.notification import Notification
from app.services import email_service
from app.services.settings_service import in_quiet_hours, user_settings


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
    emails = []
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
        chosen = user_settings(db, member.user_id)
        if chosen.email_notifications and member.user and not in_quiet_hours(chosen):
            emails.append(member.user.email)
    if created:
        db.commit()
    for email in emails:
        email_service.queue_notification_email(email, title, subtitle or "")
