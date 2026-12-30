import hashlib
import hmac
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.subscription import Subscription

VERIFY_URL = "https://api.paystack.co/transaction/verify/"

# Amount paid in kobo -> (plan, days of access)
PLANS = {
    250000: ("premium_monthly", 30),
    2500000: ("premium_yearly", 365),
}


class PaystackUnavailable(Exception):
    pass


def fetch_transaction(reference: str) -> dict | None:
    """Return Paystack's record of a transaction, or None if it has none."""

    request = urllib.request.Request(
        VERIFY_URL + urllib.parse.quote(reference, safe=""),
        headers={
            "Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}",
            "Accept": "application/json",
            "User-Agent": "afamilia-api",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response).get("data")
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 404):
            return None
        raise PaystackUnavailable from exc
    except (OSError, ValueError) as exc:
        raise PaystackUnavailable from exc


def is_valid_signature(body: bytes, signature: str) -> bool:
    expected = hmac.new(settings.PAYSTACK_SECRET_KEY.encode(), body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.encode())


def paid_plan(transaction: dict | None, email: str):
    """Return (plan, days) if this is a successful payment for a plan by this email."""

    if not transaction or transaction.get("status") != "success":
        return None
    if transaction.get("currency") != "NGN":
        return None
    payer = (transaction.get("customer") or {}).get("email") or ""
    if payer.lower() != email.lower():
        return None
    return PLANS.get(transaction.get("amount"))


def activate(db: Session, user_id: int, transaction: dict, plan: tuple[str, int]) -> Subscription:
    plan_type, days = plan
    subscription = Subscription(
        user_id=user_id,
        reference=transaction["reference"],
        amount=transaction["amount"] / 100,
        plan_type=plan_type,
        status="active",
        expires_at=datetime.utcnow() + timedelta(days=days),
    )
    db.add(subscription)
    db.commit()
    db.refresh(subscription)
    return subscription
