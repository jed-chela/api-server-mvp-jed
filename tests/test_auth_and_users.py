from datetime import date
from io import BytesIO
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.auth_service import is_old_enough
from tests.conftest import create_user_and_space


def test_signup_login_me_and_forgot_password_flow(client: TestClient, sent_codes):
    user = create_user_and_space(client, "alice@example.com", "OldPass123!")

    me_res = client.get("/auth/me", headers=user["headers"])
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@example.com"
    assert me_res.json()["name"] == "Ada Lovelace"

    # Trigger forgot password
    forgot_res = client.post("/auth/forgot-password", json={"email": "alice@example.com"})
    assert forgot_res.status_code == 200
    assert "otp_debug" not in forgot_res.json()
    email, otp_code, purpose = sent_codes[-1]
    assert (email, purpose) == ("alice@example.com", "reset")

    # Wrong OTP fails
    bad_otp = client.post(
        "/auth/verify-reset-otp",
        json={"email": "alice@example.com", "otp": "0000"},
    )
    assert bad_otp.status_code == 400

    # Valid OTP succeeds
    good_otp = client.post(
        "/auth/verify-reset-otp",
        json={"email": "alice@example.com", "otp": otp_code},
    )
    assert good_otp.status_code == 200
    reset_token = good_otp.json()["reset_token"]

    # Knowing the email is not enough, even just after the code was verified
    stolen = client.post(
        "/auth/reset-password",
        json={"email": "alice@example.com", "reset_token": "x", "new_password": "Hacked123!"},
    )
    assert stolen.status_code == 400

    # Reset password succeeds and allows login with new password
    reset_res = client.post(
        "/auth/reset-password",
        json={
            "email": "alice@example.com",
            "reset_token": reset_token,
            "new_password": "NewPass456!",
        },
    )
    assert reset_res.status_code == 200

    # The reset token works once and is not a login token
    again = client.post(
        "/auth/reset-password",
        json={
            "email": "alice@example.com",
            "reset_token": reset_token,
            "new_password": "Again789!",
        },
    )
    assert again.status_code == 400
    assert (
        client.get("/auth/me", headers={"Authorization": f"Bearer {reset_token}"}).status_code
        == 401
    )

    old_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "OldPass123!"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "NewPass456!"},
    )
    assert new_login.status_code == 200
    assert "access_token" in new_login.json()


def test_users_route_prefix_fixed_and_profile_avatar_password(client: TestClient, monkeypatch):
    user = create_user_and_space(client, "bob@example.com", "Pass123!")

    # /users/ route (no double /users/users/)
    # Listing users is for staff only
    assert client.get("/users/").status_code == 401
    assert client.get("/users/", headers=user["headers"]).status_code == 403
    monkeypatch.setattr(settings, "ADMIN_USER_IDS", str(user["user_id"]))
    list_res = client.get("/users/", headers=user["headers"])
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    # Update profile
    upd_res = client.put(
        "/users/me",
        headers=user["headers"],
        json={"firstname": "Robert", "preferred_language": "fr"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["firstname"] == "Robert"
    assert upd_res.json()["preferred_language"] == "fr"

    # Avatar upload - invalid MIME -> 400
    bad_mime = client.post(
        "/users/me/avatar",
        headers=user["headers"],
        files={"file": ("note.txt", BytesIO(b"hello"), "text/plain")},
    )
    assert bad_mime.status_code == 400

    # Avatar upload - oversized -> 413
    too_big = client.post(
        "/users/me/avatar",
        headers=user["headers"],
        files={"file": ("big.png", BytesIO(b"x" * (5 * 1024 * 1024 + 1)), "image/png")},
    )
    assert too_big.status_code == 413

    # Avatar upload - valid PNG -> 200
    good_avatar = client.post(
        "/users/me/avatar",
        headers=user["headers"],
        files={"file": ("avatar.png", BytesIO(b"\x89PNG\r\n\x1a\nfake"), "image/png")},
    )
    assert good_avatar.status_code == 200
    assert good_avatar.json()["avatar_url"].startswith("/static/avatars/")

    # Change password - wrong current fails
    wrong_pw = client.post(
        "/users/me/change-password",
        headers=user["headers"],
        json={"current_password": "Wrong", "new_password": "BetterPassword1!"},
    )
    assert wrong_pw.status_code == 400

    # Change password - valid succeeds
    ok_pw = client.post(
        "/users/me/change-password",
        headers=user["headers"],
        json={"current_password": "Pass123!", "new_password": "BetterPassword1!"},
    )
    assert ok_pw.status_code == 200


def test_signup_needs_the_minimum_age(client: TestClient):
    def signup(email, born):
        return client.post("/auth/signup", json={
            "fullname": "Ada Lovelace", "email": email, "country_code": "+234",
            "phone_number": "8012345678", "preferred_language": "en",
            "date_of_birth": born.isoformat(), "password": "Secret123!",
        })

    today = date.today()
    refused = signup("young@example.com", date(today.year - 12, 1, 1))
    assert refused.status_code == 400
    assert "at least 13" in refused.json()["detail"]
    assert signup("future@example.com", date(today.year + 1, 1, 1)).status_code == 400
    # Nothing was saved, so the same email works with an allowed date
    assert signup("young@example.com", date(today.year - 14, 1, 1)).status_code == 200


def test_age_counts_from_the_birthday():
    today = date(2027, 3, 1)
    assert is_old_enough(date(2014, 3, 1), today)
    assert not is_old_enough(date(2014, 3, 2), today)
    assert is_old_enough(date(2012, 2, 29), date(2025, 3, 1))
    assert not is_old_enough(date(2012, 2, 29), date(2025, 2, 28))
