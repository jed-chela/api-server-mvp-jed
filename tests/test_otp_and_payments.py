import hashlib
import hmac
import json
from datetime import timedelta

import pytest

from app.core.config import settings
from app.models.otp import OTP
from app.models.subscription import Subscription
from app.services import paystack_service
from tests.conftest import create_user_and_space

EMAIL = "otp@example.com"


def age_codes(db_session):
    """Move issued codes past the resend cooldown."""
    for otp in db_session.query(OTP).all():
        otp.created_at -= timedelta(minutes=2)
    db_session.commit()


def verify(client, code, path="verify-otp"):
    return client.post(f"/auth/{path}", json={"email": EMAIL, "otp": code}).status_code


def test_signup_code_resend_and_verify(client, sent_codes, db_session):
    create_user_and_space(client, EMAIL, verified=False)
    first = sent_codes[-1][1]
    assert len(first) == 6

    # Inside the cooldown nothing is sent
    assert client.post("/auth/resend-otp", json={"email": EMAIL}).status_code == 200
    assert len(sent_codes) == 1

    age_codes(db_session)
    client.post("/auth/resend-otp", json={"email": EMAIL})
    assert len(sent_codes) == 2
    second = sent_codes[-1][1]

    # A signup code cannot be used to reset a password
    assert verify(client, second, "verify-reset-otp") == 400
    if first != second:
        assert verify(client, first) == 400
    assert verify(client, second) == 200
    assert verify(client, second) == 400

    # Unknown accounts get the same answer and no email
    unknown = client.post("/auth/resend-otp", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert len(sent_codes) == 2


def test_code_locks_after_five_wrong_guesses(client, sent_codes):
    create_user_and_space(client, EMAIL)
    for _ in range(5):
        assert verify(client, "000000") == 400
    assert verify(client, sent_codes[-1][1]) == 400


def login(client, password="Secret123!"):
    return client.post("/auth/login", json={"email": EMAIL, "password": password})


def test_login_needs_verified_email(client, sent_codes, db_session):
    create_user_and_space(client, EMAIL, verified=False)

    # A wrong password does not reveal that the account is unverified
    assert login(client, "Wrong123!").status_code == 401
    blocked = login(client)
    assert blocked.status_code == 403
    assert "access_token" not in blocked.json()

    assert verify(client, sent_codes[-1][1]) == 200
    assert login(client).status_code == 200

    # Verified accounts are not sent more signup codes
    age_codes(db_session)
    client.post("/auth/resend-otp", json={"email": EMAIL})
    assert len(sent_codes) == 1


def test_password_reset_verifies_email(client, sent_codes):
    create_user_and_space(client, EMAIL, verified=False)
    client.post("/auth/forgot-password", json={"email": EMAIL})
    token = client.post(
        "/auth/verify-reset-otp", json={"email": EMAIL, "otp": sent_codes[-1][1]}
    ).json()["reset_token"]
    client.post(
        "/auth/reset-password",
        json={"email": EMAIL, "reset_token": token, "new_password": "NewPass456!"},
    )
    assert login(client, "NewPass456!").status_code == 200


def test_invites_are_not_public(client):
    manager = create_user_and_space(client, "manager@example.com")
    invited = client.post(
        "/family/invite",
        headers=manager["headers"],
        json={"type": "email", "value": EMAIL, "role": "member"},
    )
    assert invited.status_code == 201, invited.text

    lookup = client.get("/family/invites/pending", params={"email": EMAIL})
    assert lookup.status_code in (404, 405)
    assert client.get("/family/invites").status_code == 401

    invitee = create_user_and_space(client, EMAIL, space_name="")
    assert len(client.get("/family/invites", headers=invitee["headers"]).json()) == 1


def test_family_signup_needs_own_signup_token(client):
    user = create_user_and_space(client, EMAIL)
    body = {
        "user_id": user["user_id"],
        "family_size": 2,
        "role_in_family": "manager",
        "family_space_name": "Intruders",
        "priorities": [],
    }
    assert client.post("/auth/signup/family", json=body).status_code == 422
    # A login token is not a signup token
    body["signup_token"] = user["token"]
    assert client.post("/auth/signup/family", json=body).status_code == 401


@pytest.fixture()
def paystack(monkeypatch):
    transactions = {}
    monkeypatch.setattr(settings, "PAYSTACK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setattr(paystack_service, "fetch_transaction", transactions.get)
    return transactions


def payment(reference, email, **changes):
    return {
        "reference": reference,
        "status": "success",
        "currency": "NGN",
        "amount": 250000,
        "customer": {"email": email},
        **changes,
    }


def test_subscription_needs_real_payment(client, paystack):
    user = create_user_and_space(client, EMAIL)
    other = create_user_and_space(client, "other@example.com")

    def submit(reference, who=user):
        return client.post(
            "/subscriptions/verify", headers=who["headers"], json={"reference": reference}
        )

    paystack["failed"] = payment("failed", EMAIL, status="failed")
    paystack["cheap"] = payment("cheap", EMAIL, amount=100)
    paystack["usd"] = payment("usd", EMAIL, currency="USD")
    paystack["theirs"] = payment("theirs", "other@example.com")
    for reference in ("made-up", "failed", "cheap", "usd", "theirs"):
        assert submit(reference).status_code == 400, reference

    paystack["good"] = payment("good", EMAIL, amount=2500000)
    result = submit("good")
    assert result.status_code == 200
    assert result.json()["plan_type"] == "premium_yearly"
    assert result.json()["amount"] == 25000
    assert result.json()["expires_at"]
    assert submit("good").json()["id"] == result.json()["id"]
    assert submit("good", other).status_code == 409


def test_subscription_refused_when_payments_not_configured(client):
    user = create_user_and_space(client, EMAIL)
    result = client.post(
        "/subscriptions/verify", headers=user["headers"], json={"reference": "any"}
    )
    assert result.status_code == 503
    assert client.post("/subscriptions/webhook", json={}).status_code == 503


def test_webhook_checks_signature(client, paystack, db_session):
    create_user_and_space(client, EMAIL)
    body = json.dumps({"event": "charge.success", "data": payment("hook", EMAIL)}).encode()
    signature = hmac.new(b"sk_test_fake", body, hashlib.sha512).hexdigest()

    def post(value):
        return client.post(
            "/subscriptions/webhook", content=body, headers={"x-paystack-signature": value}
        ).status_code

    assert post("wrong") == 401
    assert db_session.query(Subscription).count() == 0
    assert post(signature) == 200
    assert post(signature) == 200
    assert db_session.query(Subscription).count() == 1
