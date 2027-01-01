import secrets
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.otp import OTP
from app.utils.otp import generate_otp


OTP_EXPIRY_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 60
OTP_MAX_PER_HOUR = 5

PURPOSE_SIGNUP = "signup"
PURPOSE_RESET = "reset"


def _latest_otp(db: Session, email: str, purpose: str):
    return (
        db.query(OTP)
        .filter(OTP.email == email, OTP.purpose == purpose)
        .order_by(OTP.id.desc())
        .first()
    )


def create_otp(db: Session, email: str, purpose: str) -> str | None:
    """Create a code, or return None if too many were issued lately."""

    now = datetime.utcnow()
    latest = _latest_otp(db, email, purpose)
    if latest and latest.created_at > now - timedelta(seconds=OTP_RESEND_SECONDS):
        return None

    sent_this_hour = (
        db.query(OTP)
        .filter(OTP.email == email, OTP.created_at > now - timedelta(hours=1))
        .count()
    )
    if sent_this_hour >= OTP_MAX_PER_HOUR:
        return None

    code = generate_otp()
    db.add(
        OTP(
            email=email,
            code=code,
            purpose=purpose,
            created_at=now,
            expires_at=now + timedelta(minutes=OTP_EXPIRY_MINUTES),
        )
    )
    db.commit()

    return code


def verify_otp(db: Session, email: str, code: str, purpose: str) -> bool:

    # Only the newest code counts, so asking for more codes gives no extra guesses.
    otp = _latest_otp(db, email, purpose)
    if not otp or otp.is_used or otp.expires_at < datetime.utcnow():
        return False

    # Count the guess in one statement so parallel requests cannot exceed the limit.
    counted = (
        db.query(OTP)
        .filter(OTP.id == otp.id, OTP.is_used == False, OTP.attempts < OTP_MAX_ATTEMPTS)
        .update({OTP.attempts: OTP.attempts + 1}, synchronize_session=False)
    )
    db.commit()
    if not counted or not secrets.compare_digest(otp.code.encode(), code.encode()):
        return False

    used = (
        db.query(OTP)
        .filter(OTP.id == otp.id, OTP.is_used == False)
        .update({OTP.is_used: True}, synchronize_session=False)
    )
    db.commit()

    return bool(used)
