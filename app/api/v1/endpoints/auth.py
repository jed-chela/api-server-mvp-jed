from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.services import auth_service, email_service, login_limit_service, otp_service
from app.core.security import (
    create_reset_token,
    create_signup_token,
    hash_password,
    is_valid_reset_token,
    read_signup_token,
)
from app.models.user import User

from app.database.deps import get_db, get_current_user
from app.schemas.user import UserResponse
from app.schemas.auth import (
    LoginRequest,
    SocialLoginRequest,
    SignUpRequest,
    FamilyInfoRequest,
    VerifyOTPRequest,
    ResendOTPRequest,
    ForgotPasswordRequest,
    VerifyResetOTPRequest,
    ResetPasswordRequest
)

from app.models.family import FamilySpace, FamilyMember

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

router = APIRouter()


def _issue_otp(db: Session, background: BackgroundTasks, email: str, purpose: str) -> None:
    code = otp_service.create_otp(db, email, purpose)
    if code:
        background.add_task(email_service.send_otp_email, email, code, purpose)


# -------------------------
# EMAIL LOGIN
# -------------------------

@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):

    if login_limit_service.is_blocked(payload.email):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Try again in 15 minutes or reset your password."
        )

    try:
        result = auth_service.login_user(
            db,
            payload.email,
            payload.password
        )
    except auth_service.EmailNotVerified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email to sign in"
        )

    if not result:
        login_limit_service.record_failure(payload.email)
        raise HTTPException(status_code=401, detail="Invalid credentials")

    login_limit_service.clear(payload.email)

    return result


# -------------------------
# SOCIAL LOGIN
# -------------------------

@router.post("/social-login")
def social_login(payload: SocialLoginRequest, db: Session = Depends(get_db)):

    return {
        "message": "Social login",
        "provider": payload.provider
    }


# -------------------------
# SIGNUP STEP 1
# -------------------------

@router.post("/signup")
def signup(payload: SignUpRequest, background: BackgroundTasks, db: Session = Depends(get_db)):

    if not auth_service.is_old_enough(payload.date_of_birth):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You must be at least {auth_service.MINIMUM_AGE} years old to create an account"
        )

    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is already registered"
        )

    user = auth_service.create_user(db, payload)

    _issue_otp(db, background, payload.email, otp_service.PURPOSE_SIGNUP)

    return {
        "message": "User created. OTP sent.",
        "user_id": user.id,
        "signup_token": create_signup_token(user.id)
    }


# -------------------------
# SIGNUP STEP 2
# -------------------------

@router.post("/signup/family")
def signup_family(payload: FamilyInfoRequest, db: Session = Depends(get_db)):

    user_id = read_signup_token(payload.signup_token)
    user = db.query(User).filter(User.id == user_id).first() if user_id else None
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Signup session expired. Please sign up again."
        )

    if db.query(FamilyMember).filter(FamilyMember.user_id == user.id).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already belong to a family space"
        )

    # Create family space
    priorities_str = ",".join(payload.priorities) if payload.priorities else None
    family_space = FamilySpace(
        name=payload.family_space_name,
        family_size=payload.family_size,
        priorities=priorities_str
    )
    db.add(family_space)
    db.commit()
    db.refresh(family_space)

    # Link user to this space as a member
    member = FamilyMember(
        user_id=user.id,
        space_id=family_space.id,
        role="manager"
    )
    db.add(member)
    db.commit()

    return {
        "message": "Family space created and member added",
        "family_space_id": family_space.id,
        "family_space_name": family_space.name
    }


# -------------------------
# VERIFY OTP
# -------------------------

@router.post("/verify-otp")
def verify_otp(payload: VerifyOTPRequest, db: Session = Depends(get_db)):

    valid = otp_service.verify_otp(
        db,
        payload.email,
        payload.otp,
        otp_service.PURPOSE_SIGNUP
    )

    if not valid:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")

    db.query(User).filter(User.email == payload.email).update({User.email_verified: True})
    db.commit()

    return {"message": "OTP verified"}


# -------------------------
# RESEND SIGNUP OTP
# -------------------------

@router.post("/resend-otp")
def resend_otp(payload: ResendOTPRequest, background: BackgroundTasks, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.email == payload.email).first()
    if user and not user.email_verified:
        _issue_otp(db, background, payload.email, otp_service.PURPOSE_SIGNUP)

    # Same answer either way, so this cannot be used to look up accounts.
    return {"message": "If the account exists, a code has been sent"}


# -------------------------
# FORGOT PASSWORD STEP 1
# -------------------------

@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, background: BackgroundTasks, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.email == payload.email).first()
    if user:
        _issue_otp(db, background, payload.email, otp_service.PURPOSE_RESET)

    return {
        "message": "If the account exists, a code has been sent",
        "email": payload.email
    }


# -------------------------
# VERIFY RESET OTP
# -------------------------

@router.post("/verify-reset-otp")
def verify_reset_otp(payload: VerifyResetOTPRequest, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.email == payload.email).first()
    valid = otp_service.verify_otp(
        db, payload.email, payload.otp, otp_service.PURPOSE_RESET
    )
    if not user or not valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP"
        )

    return {
        "message": "OTP verified",
        "reset_token": create_reset_token(user.id, user.password_hash)
    }


# -------------------------
# RESET PASSWORD
# -------------------------

@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not is_valid_reset_token(
        payload.reset_token, user.id, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset session expired. Please request a new code."
        )

    if len(payload.new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters"
        )

    user.password_hash = hash_password(payload.new_password)
    user.email_verified = True  # the reset code was sent to this address
    db.commit()
    login_limit_service.clear(user.email)

    return {
        "message": "Password updated"
    }


@router.get("/me", response_model=UserResponse)
def get_me(current_user: UserResponse = Depends(get_current_user)):

    return current_user
