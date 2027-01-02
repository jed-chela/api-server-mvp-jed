from datetime import date

from sqlalchemy.orm import Session

from app.models.user import User
from app.core.security import hash_password, verify_password, create_access_token


# The Terms and Privacy Policy state this age. The app checks it too (utils/dates.ts).
MINIMUM_AGE = 13


def is_old_enough(date_of_birth: date, today: date | None = None) -> bool:
    today = today or date.today()
    birthday_to_come = (today.month, today.day) < (date_of_birth.month, date_of_birth.day)
    return today.year - date_of_birth.year - birthday_to_come >= MINIMUM_AGE


# -------------------------
# REGISTER USER
# -------------------------

def create_user(db: Session, payload):

    firstname = payload.firstname
    surname = payload.surname

    if payload.fullname and not (firstname and surname):
        parts = payload.fullname.strip().split(" ", 1)
        firstname = parts[0]
        surname = parts[1] if len(parts) > 1 else ""

    user = User(
        email=payload.email,
        username=getattr(payload, "username", None),
        firstname=firstname or "",
        surname=surname or "",
        password_hash=hash_password(payload.password) if payload.password else None,
        phone_number=payload.phone_number,
        country_code=payload.country_code,
        preferred_language=payload.preferred_language,
        date_of_birth=payload.date_of_birth
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


# -------------------------
# LOGIN USER
# -------------------------

class EmailNotVerified(Exception):
    pass


def login_user(db: Session, email: str, password: str):

    user = db.query(User).filter(User.email == email).first()

    if not user or not user.password_hash:
        return None

    if not verify_password(password, user.password_hash):
        return None

    # Checked after the password, so it reveals nothing to a stranger.
    if not user.email_verified:
        raise EmailNotVerified

    token = create_access_token({"user_id": user.id})

    return {
        "access_token": token,
        "token_type": "bearer"
    }
