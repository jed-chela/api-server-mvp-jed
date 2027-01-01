from datetime import datetime

import pytest

from app.models.budget import Budget
from app.models.chat import ChatMessage
from app.models.family import FamilyMember, FamilySpace
from app.models.photo import Photo
from app.models.user import User
from app.schemas.settings import UserSettingsData
from app.services import email_service
from app.services.settings_service import in_quiet_hours, member_kind
from tests.conftest import create_user_and_space
from tests.test_chat_groups_and_uploads import stored, upload
from tests.test_family_members import ada, ben, invite, join, space  # noqa: F401

PASSWORD = "Secret123!"


def set_role(client, manager, user, role):
    for m in client.get("/family/members", headers=manager["headers"]).json():
        if m["user_id"] == user["user_id"]:
            res = client.put(f"/family/members/{m['id']}", headers=manager["headers"], json={"role": role})
            assert res.status_code == 200, res.text


def allow(client, manager, **changes):
    res = client.put("/family/settings", headers=manager["headers"], json=changes)
    assert res.status_code == 200, res.text
    return res.json()


def delete_me(client, user, password=PASSWORD):
    return client.request("DELETE", "/users/me", headers=user["headers"], json={"password": password})


@pytest.mark.parametrize(
    "role,kind",
    [
        ("manager", "parent"), ("Mother", "parent"), ("parent", "parent"),
        ("First Son", "child"), ("Daughter", "child"), ("child", "child"),
        ("Brother", "relative"), ("Mother-in-law", "relative"), ("Others", "relative"),
        ("member", "guest"), ("", "guest"), (None, "guest"),
    ],
)
def test_member_kinds(role, kind):
    assert member_kind(role) == kind


def test_family_settings_are_saved_by_managers_only(client, ada, ben):
    join(client, ada, ben)
    assert allow(client, ada, show_birthdays=False)["can_edit"] is True
    changed = allow(client, ada, approve_points=True)
    assert changed["show_birthdays"] is False and changed["approve_points"] is True
    seen = client.get("/family/settings", headers=ben["headers"]).json()
    assert seen == {**changed, "can_edit": False}
    assert client.put("/family/settings", headers=ben["headers"], json={"show_birthdays": True}).status_code == 403


def test_child_is_refused_finance_data(client, ada, ben):
    join(client, ada, ben)
    budget = client.post(
        "/budgets/", headers=ada["headers"], json={"name": "Food", "total_limit": 100}
    )
    assert budget.status_code == 201, budget.text
    url = f"/budgets/{budget.json()['id']}"
    set_role(client, ada, ben, "Second Son")
    routes = {r.path for r in client.app.routes if r.path.startswith("/budgets")}
    assert len(routes) >= 3
    for path in ("/budgets/", url, f"{url}/expenses"):
        assert client.get(path, headers=ben["headers"]).status_code in (403, 405), path
    assert client.get("/budgets/", headers=ben["headers"]).status_code == 403
    assert client.delete(url, headers=ben["headers"]).status_code == 403
    assert client.get("/budgets/", headers=ada["headers"]).status_code == 200

    allow(client, ada, children_view_finance=True)
    assert len(client.get("/budgets/", headers=ben["headers"]).json()) == 1
    allow(client, ada, children_view_finance=False)
    assert client.get("/budgets/", headers=ben["headers"]).status_code == 403


def test_photo_limits(client, ada, ben):
    join(client, ada, ben)  # role "member", a guest
    album = client.post("/albums/", headers=ada["headers"], json={"name": "Trip"}).json()
    assert client.get("/albums/", headers=ben["headers"]).status_code == 200
    allow(client, ada, guests_view_photos=False)
    assert client.get("/albums/", headers=ben["headers"]).status_code == 403
    allow(client, ada, relatives_upload_photos=False)
    set_role(client, ada, ben, "Brother")
    assert client.get("/albums/", headers=ben["headers"]).status_code == 200
    assert client.post("/albums/", headers=ben["headers"], json={"name": "X"}).status_code == 403
    assert client.delete(f"/albums/{album['id']}", headers=ben["headers"]).status_code == 403
    set_role(client, ada, ben, "Daughter")
    assert client.post("/albums/", headers=ben["headers"], json={"name": "X"}).status_code == 201


def test_chore_limits_and_approval(client, ada, ben):
    join(client, ada, ben)
    set_role(client, ada, ben, "Son")
    chore = client.post(
        "/chores/",
        headers=ada["headers"],
        json={"title": "Dishes", "points_reward": 10, "assignee_ids": [ben["user_id"]]},
    ).json()
    url = f"/chores/{chore['id']}"

    def points():
        return client.get("/rewards/summary", headers=ben["headers"]).json()["user_points"]

    allow(client, ada, children_complete_chores=False, approve_points=True)
    assert client.patch(f"{url}/toggle", headers=ben["headers"]).status_code == 403
    assert client.put(url, headers=ben["headers"], json={"status": "closed"}).status_code == 403
    assert client.put(url, headers=ben["headers"], json={"title": "Plates", "status": "open"}).status_code == 200

    allow(client, ada, children_complete_chores=True)
    done = client.patch(f"{url}/toggle", headers=ben["headers"]).json()
    assert (done["status"], done["awaiting_approval"], points()) == ("closed", True, 0)
    assert client.post(f"{url}/approve", headers=ben["headers"]).status_code == 403
    for _ in range(2):  # approving twice awards once
        assert client.post(f"{url}/approve", headers=ada["headers"]).json()["awaiting_approval"] is False
        assert points() == 10
    client.patch(f"{url}/toggle", headers=ben["headers"])
    assert points() == 0


def test_birthdays_and_relationships_can_be_hidden(client, ada, ben, db_session):
    join(client, ada, ben)
    set_role(client, ada, ben, "Brother")
    db_session.query(FamilyMember).update({FamilyMember.birthdate: datetime(2000, 1, 2).date()})
    db_session.commit()

    def as_seen_by(viewer):
        return {m["user_id"]: m for m in space(client, viewer)["members"]}

    assert as_seen_by(ben)[ada["user_id"]]["birthdate"] == "2000-01-02"
    allow(client, ada, show_birthdays=False, show_relationships=False)
    seen = as_seen_by(ben)
    assert seen[ada["user_id"]]["birthdate"] is None
    assert seen[ada["user_id"]]["role"] == "manager"  # the app needs to know who manages
    assert seen[ben["user_id"]]["birthdate"] == "2000-01-02"
    assert as_seen_by(ada)[ben["user_id"]]["role"] == "Brother"
    cleo = create_user_and_space(client, "cleo@example.com", firstname="Cleo", space_name="")
    join(client, ada, cleo)
    assert as_seen_by(cleo)[ben["user_id"]]["role"] == "member"
    # The account's own date of birth never reaches the others
    assert "date_of_birth" not in as_seen_by(ben)[ada["user_id"]]["user"]
    me = client.get("/auth/me", headers=ada["headers"]).json()
    assert me["date_of_birth"] == "1995-01-15" and me["email_verified"] is True


def test_my_settings(client, ada):
    url = "/users/me/settings"
    assert client.get(url, headers=ada["headers"]).json()["quiet_start"] is None
    times = {"quiet_start": "22:00", "quiet_end": "06:30", "utc_offset_minutes": 60}
    assert client.put(url, headers=ada["headers"], json=times).status_code == 200
    saved = client.put(url, headers=ada["headers"], json={"push_notifications": False}).json()
    assert saved == {**times, "push_notifications": False, "email_notifications": False}
    assert client.get(url, headers=ada["headers"]).json() == saved
    for bad in ({"quiet_start": "22:00"}, {"quiet_start": "25:00", "quiet_end": "06:00"}):
        assert client.put(url, headers=ada["headers"], json=bad).status_code == 422


def test_quiet_hours_use_local_time():
    chosen = UserSettingsData(quiet_start="22:00", quiet_end="06:30", utc_offset_minutes=60)
    at = lambda h, m=0: in_quiet_hours(chosen, datetime(2026, 1, 1, h, m))  # noqa: E731
    assert at(21) and at(23) and at(5, 29)
    assert not at(20, 59) and not at(5, 30)
    assert not in_quiet_hours(UserSettingsData(), datetime(2026, 1, 1, 23))


def test_notification_emails_follow_the_choice(client, ada, ben, monkeypatch):
    sent = []
    monkeypatch.setattr(email_service, "queue_notification_email", lambda *a: sent.append(a[0]))
    join(client, ada, ben)
    chore = client.post("/chores/", headers=ada["headers"], json={"title": "Dishes"}).json()

    def toggle():
        client.patch(f"/chores/{chore['id']}/toggle", headers=ben["headers"])
        client.patch(f"/chores/{chore['id']}/toggle", headers=ben["headers"])

    toggle()
    assert sent == []
    url = "/users/me/settings"
    client.put(url, headers=ada["headers"], json={"email_notifications": True})
    toggle()
    assert sent == ["ada@example.com"]
    client.put(url, headers=ada["headers"], json={"quiet_start": "00:00", "quiet_end": "23:59"})
    monkeypatch.setattr("app.services.notification_service.in_quiet_hours", lambda chosen: bool(chosen.quiet_start))
    toggle()
    assert sent == ["ada@example.com"]


def test_sole_manager_must_appoint_another_before_deleting(client, ada, ben, db_session):
    join(client, ada, ben)
    photo = upload(client, ada).json()["url"]
    [chat] = client.get("/chat/channels", headers=ada["headers"]).json()
    sent = client.post(
        f"/chat/channels/{chat['id']}/messages", headers=ada["headers"], json={"content": "hi", "media_url": photo}
    )
    assert sent.status_code == 201, sent.text
    assert delete_me(client, ada, "wrong").status_code == 400
    res = delete_me(client, ada)
    assert res.status_code == 400 and "manager" in res.json()["detail"]
    assert client.get("/auth/me", headers=ada["headers"]).status_code == 200

    set_role(client, ada, ben, "manager")
    assert delete_me(client, ada).status_code == 204
    assert client.get("/auth/me", headers=ada["headers"]).status_code == 401
    assert [m["user_id"] for m in space(client, ben)["members"]] == [ben["user_id"]]
    message = db_session.query(ChatMessage).one()
    assert message.sender_id is None and stored(photo)
    # The email address is free again
    create_user_and_space(client, "ada@example.com")


def test_deleting_the_only_member_deletes_the_family(client, ada, ben, db_session):
    album = client.post("/albums/", headers=ada["headers"], json={"name": "Trip"}).json()
    photo = client.post(
        f"/albums/{album['id']}/photos",
        headers=ada["headers"],
        files={"file": ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 20, "image/png")},
    ).json()
    client.post("/budgets/", headers=ada["headers"], json={"name": "Food", "total_limit": 100})
    client.get("/chat/channels", headers=ada["headers"])
    allow(client, ada, show_birthdays=False)
    file = photo["file_path"]
    assert stored(file)
    assert delete_me(client, ada).status_code == 204
    assert not stored(file)
    assert [s.name for s in db_session.query(FamilySpace)] == ["Ben Home"]
    assert [u.email for u in db_session.query(User)] == ["ben@example.com"]
    assert db_session.query(Budget).count() == db_session.query(Photo).count() == 0


def test_last_manager_keeps_the_role_on_both_routes(client, ada):
    [me] = client.get("/family/members", headers=ada["headers"]).json()
    res = client.put(f"/family/members/{me['id']}/role", headers=ada["headers"], params={"role": "Father"})
    assert res.status_code == 400
