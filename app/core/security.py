from datetime import datetime, timedelta
import bcrypt
from jose import JWTError, jwt

from app.core.config import settings

SECRET_KEY = settings.SECRET_KEY
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24
SIGNUP_TOKEN_EXPIRE_MINUTES = 60
RESET_TOKEN_EXPIRE_MINUTES = 15


def _prepare_password(password: str) -> bytes:
    return password.encode("utf-8")[:72]


# -------------------------
# PASSWORD HASHING
# -------------------------

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(_prepare_password(password), salt).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    if not hashed_password:
        return False
    try:
        return bcrypt.checkpw(_prepare_password(password), hashed_password.encode("utf-8"))
    except ValueError:
        return False


# -------------------------
# JWT TOKEN
# -------------------------

def create_access_token(data: dict):

    to_encode = data.copy()

    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire})

    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


# -------------------------
# SINGLE-PURPOSE TOKENS
# -------------------------
# These carry "sub"/"purpose" and never "user_id", so they are not accepted
# as login tokens.

def _create_purpose_token(purpose: str, user_id: int, minutes: int, key: str) -> str:
    return jwt.encode(
        {
            "purpose": purpose,
            "sub": str(user_id),
            "exp": datetime.utcnow() + timedelta(minutes=minutes),
        },
        key,
        algorithm=ALGORITHM,
    )


def create_signup_token(user_id: int) -> str:
    return _create_purpose_token("signup", user_id, SIGNUP_TOKEN_EXPIRE_MINUTES, SECRET_KEY)


def read_signup_token(token: str) -> int | None:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("purpose") != "signup":
            return None
        return int(payload["sub"])
    except (JWTError, KeyError, ValueError):
        return None


def _reset_key(password_hash: str | None) -> str:
    # Tied to the current password, so a token stops working once it is used.
    return f"{SECRET_KEY}:{password_hash or ''}"


def create_reset_token(user_id: int, password_hash: str | None) -> str:
    return _create_purpose_token(
        "password_reset", user_id, RESET_TOKEN_EXPIRE_MINUTES, _reset_key(password_hash)
    )


def is_valid_reset_token(token: str, user_id: int, password_hash: str | None) -> bool:
    try:
        payload = jwt.decode(token, _reset_key(password_hash), algorithms=[ALGORITHM])
    except JWTError:
        return False
    return payload.get("purpose") == "password_reset" and payload.get("sub") == str(user_id)
