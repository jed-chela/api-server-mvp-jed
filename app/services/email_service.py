import json
import urllib.request

from app.core.config import settings
from app.core.logging import logger

BREVO_URL = "https://api.brevo.com/v3/smtp/email"

SUBJECTS = {
    "signup": "Verify your Afamilia account",
    "reset": "Reset your Afamilia password",
}


def send_otp_email(email: str, code: str, purpose: str) -> bool:
    """Runs as a background task, so failures are logged rather than raised."""

    if settings.LOG_OTP_CODES:
        logger.info("OTP (%s) for %s: %s", purpose, email, code)

    if not settings.BREVO_API_KEY or not settings.EMAIL_FROM_EMAIL:
        logger.error("OTP email not sent: BREVO_API_KEY or EMAIL_FROM_EMAIL is not set")
        return False

    body = {
        "sender": {"name": "Afamilia", "email": settings.EMAIL_FROM_EMAIL},
        "to": [{"email": email}],
        "subject": SUBJECTS[purpose],
        "textContent": (
            f"Your Afamilia code is {code}. It expires in 10 minutes.\n\n"
            "If you did not request this, you can ignore this email."
        ),
    }
    request = urllib.request.Request(
        BREVO_URL,
        data=json.dumps(body).encode(),
        headers={
            "api-key": settings.BREVO_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            return True
    except OSError as exc:
        logger.error("OTP email not sent: %s", exc)
        return False
