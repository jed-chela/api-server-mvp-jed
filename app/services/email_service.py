import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from app.core.config import settings
from app.core.logging import logger

BREVO_URL = "https://api.brevo.com/v3/smtp/email"

_mailer = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mail")

SUBJECTS = {
    "signup": "Verify your Afamilia account",
    "reset": "Reset your Afamilia password",
}


def send_otp_email(email: str, code: str, purpose: str) -> bool:
    """Runs as a background task, so failures are logged rather than raised."""

    if settings.LOG_OTP_CODES:
        logger.info("OTP (%s) for %s: %s", purpose, email, code)

    return _send(
        email,
        SUBJECTS[purpose],
        f"Your Afamilia code is {code}. It expires in 10 minutes.\n\n"
        "If you did not request this, you can ignore this email.",
    )


def queue_notification_email(email: str, title: str, text: str) -> None:
    """Sent in the background, so the request does not wait for the mail service."""
    _mailer.submit(
        _send,
        email,
        title,
        f"{text}\n\nYou can turn these emails off in Afamilia under Settings.",
    )


def _send(email: str, subject: str, text: str) -> bool:
    if not settings.BREVO_API_KEY or not settings.EMAIL_FROM_EMAIL:
        logger.error("Email not sent: BREVO_API_KEY or EMAIL_FROM_EMAIL is not set")
        return False

    body = {
        "sender": {"name": "Afamilia", "email": settings.EMAIL_FROM_EMAIL},
        "to": [{"email": email}],
        "subject": subject,
        "textContent": text,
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
        logger.error("Email not sent: %s", exc)
        return False
