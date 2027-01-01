from datetime import datetime, timedelta

from app.core.config import settings
from app.models.subscription import Subscription
from tests.test_family_members import ada, ben, join  # noqa: F401
from tests.test_settings_and_account import set_role


def say(client, user, text):
    res = client.post("/support/messages", headers=user["headers"], json={"content": text})
    assert res.status_code == 201, res.text
    return res.json()


def test_tickets(client, ada, ben, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_USER_IDS", str(ben["user_id"]))
    first = say(client, ada, "Cannot sign in\nIt says no")["ticket_id"]
    [ticket] = client.get("/support/tickets", headers=ada["headers"]).json()
    assert (ticket["id"], ticket["title"], ticket["status"]) == (first, "Cannot sign in", "open")

    url = f"/support/tickets/{first}"
    assert client.patch(url, headers=ada["headers"], json={"status": "closed"}).status_code == 403
    assert client.get("/support/tickets/all", headers=ada["headers"]).status_code == 403
    assert client.patch(url, headers=ben["headers"], json={"status": "gone"}).status_code == 422
    client.post(f"{url}/reply", headers=ben["headers"], json={"content": "Try again"})
    news = client.get("/notifications/", headers=ada["headers"]).json()["items"]
    assert news[0]["title"] == "Afamilia support replied"
    assert client.patch(url, headers=ben["headers"], json={"status": "closed"}).status_code == 200

    # A new message after closing starts a new ticket; the old one stays readable
    assert client.get("/support/messages", headers=ada["headers"]).json() == []
    second = say(client, ada, "x" * 80)["ticket_id"]
    assert second != first
    titles = {t["id"]: t["title"] for t in client.get("/support/tickets", headers=ada["headers"]).json()}
    assert len(titles) == 2 and len(titles[second]) == 60
    texts = [m["content"] for m in client.get(f"{url}/messages", headers=ada["headers"]).json()]
    assert texts == ["Cannot sign in\nIt says no", "Try again"]
    waiting = client.get("/support/tickets/all?status=open", headers=ben["headers"]).json()
    assert [t["id"] for t in waiting] == [second]

    monkeypatch.setattr(settings, "ADMIN_USER_IDS", "")
    assert client.get(f"{url}/messages", headers=ben["headers"]).status_code == 404


def test_current_plan(client, ada, db_session, monkeypatch):
    def plan():
        return client.get("/subscriptions/current", headers=ada["headers"]).json()

    assert plan() == {"plan_type": "free", "expires_at": None, "paystack_public_key": None}
    monkeypatch.setattr(settings, "PAYSTACK_PUBLIC_KEY", "pk_test_1")
    assert plan()["paystack_public_key"] is None  # a payment could not be checked yet
    monkeypatch.setattr(settings, "PAYSTACK_SECRET_KEY", "sk_test_1")
    assert plan()["paystack_public_key"] == "pk_test_1"

    for ref, kind, days in (("a", "premium_yearly", -1), ("b", "premium_monthly", 10)):
        db_session.add(
            Subscription(
                user_id=ada["user_id"], reference=ref, amount=1, plan_type=kind,
                status="active", expires_at=datetime.utcnow() + timedelta(days=days),
            )
        )
        db_session.commit()
        assert plan()["plan_type"] == ("free" if days < 0 else kind)


def test_only_parents_set_chore_points(client, ada, ben):
    join(client, ada, ben)
    set_role(client, ada, ben, "Son")
    bid = {"title": "Dishes", "points_reward": 50}
    assert client.post("/chores/", headers=ben["headers"], json=bid).status_code == 403
    assert client.post("/chores/", headers=ben["headers"], json={"title": "Mine"}).status_code == 201
    chore = client.post("/chores/", headers=ada["headers"], json=bid).json()
    url = f"/chores/{chore['id']}"
    assert client.put(url, headers=ben["headers"], json={"points_reward": 500}).status_code == 403
    assert client.put(url, headers=ben["headers"], json={"title": "Plates", "points_reward": 50}).status_code == 200


def test_public_pages(client):
    for path in ("/privacy", "/delete-account"):
        page = client.get(path)
        assert page.status_code == 200 and "text/html" in page.headers["content-type"]
        assert "src=" not in page.text and "http" not in page.text  # nothing loaded from elsewhere
    assert "/privacy" not in client.app.openapi()["paths"]
