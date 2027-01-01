from datetime import timedelta

from app.models.otp import OTP
from app.services import login_limit_service
from tests.conftest import create_user_and_space


def test_login_is_paused_after_many_wrong_passwords(client, sent_codes, monkeypatch):
    create_user_and_space(client, "ada@example.com")

    def login(password, email="ada@example.com"):
        return client.post("/auth/login", json={"email": email, "password": password})

    for _ in range(login_limit_service.MAX_FAILURES):
        assert login("wrong").status_code == 401
    blocked = login("Secret123!")
    assert blocked.status_code == 429
    assert "15 minutes" in blocked.json()["detail"]
    assert login("wrong", "other@example.com").status_code == 401

    # Resetting the password lets the owner in at once.
    client.post("/auth/forgot-password", json={"email": "ada@example.com"})
    code = sent_codes[-1][1]
    token = client.post(
        "/auth/verify-reset-otp", json={"email": "ada@example.com", "otp": code}
    ).json()["reset_token"]
    res = client.post(
        "/auth/reset-password",
        json={"email": "ada@example.com", "reset_token": token, "new_password": "NewSecret1!"},
    )
    assert res.status_code == 200, res.text
    assert login("NewSecret1!").status_code == 200


def test_login_opens_again_after_the_wait(monkeypatch):
    for _ in range(login_limit_service.MAX_FAILURES):
        login_limit_service.record_failure("Ada@example.com")
    assert login_limit_service.is_blocked("ada@example.com")
    now = login_limit_service.time.monotonic()
    monkeypatch.setattr(
        login_limit_service.time,
        "monotonic",
        lambda: now + login_limit_service.WINDOW_SECONDS + 1,
    )
    assert not login_limit_service.is_blocked("ada@example.com")


def test_codes_per_hour_are_limited(client, sent_codes, db_session):
    create_user_and_space(client, "ada@example.com")
    sent_codes.clear()
    for _ in range(8):
        client.post("/auth/forgot-password", json={"email": "ada@example.com"})
        # Pretend two minutes pass, so only the hourly limit applies.
        for otp in db_session.query(OTP).all():
            otp.created_at -= timedelta(minutes=2)
        db_session.commit()
    assert len(sent_codes) == 4  # the sign-up code was the first of five
