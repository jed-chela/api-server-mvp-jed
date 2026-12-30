from fastapi.testclient import TestClient

from app.core.config import settings
from tests.conftest import create_user_and_space


def test_rewards_award_reversal_and_badge_claim(client: TestClient):
    manager = create_user_and_space(client, "rew@example.com", space_name="Reward Space")

    chore_res = client.post(
        "/chores/",
        headers=manager["headers"],
        json={
            "title": "Mow Lawn",
            "assignee_id": manager["user_id"],
            "points_reward": 60,
            "status": "open",
        },
    )
    assert chore_res.status_code == 201
    chore_id = chore_res.json()["id"]

    # Close awards 60 points
    assert client.patch(f"/chores/{chore_id}/toggle", headers=manager["headers"]).json()["status"] == "closed"
    summary = client.get("/rewards/summary", headers=manager["headers"]).json()
    assert summary["user_points"] == 60
    assert summary["current_tier"]["name"] == "Tier 1"

    # Reopen reverses 60 points
    assert client.patch(f"/chores/{chore_id}/toggle", headers=manager["headers"]).json()["status"] == "open"
    summary_after_reopen = client.get("/rewards/summary", headers=manager["headers"]).json()
    assert summary_after_reopen["user_points"] == 0

    # Close again awards 60 points (net 60)
    assert client.patch(f"/chores/{chore_id}/toggle", headers=manager["headers"]).json()["status"] == "closed"
    badges = client.get("/rewards/badges", headers=manager["headers"]).json()
    affordable = [b for b in badges if b["points_cost"] <= 60][0]
    expensive = [b for b in badges if b["points_cost"] > 60][0]

    # Insufficient points rejected
    fail_claim = client.post(
        "/rewards/claim",
        headers=manager["headers"],
        json={"badge_id": expensive["id"]},
    )
    assert fail_claim.status_code == 400

    # Affordable claim deducts points
    ok_claim = client.post(
        "/rewards/claim",
        headers=manager["headers"],
        json={"badge_id": affordable["id"]},
    )
    assert ok_claim.status_code == 201
    assert ok_claim.json()["user_points"] == 60 - affordable["points_cost"]


def test_notifications_chat_and_support(client: TestClient, monkeypatch):
    mgr = create_user_and_space(client, "n1@example.com", space_name="Chat Space")
    mem = create_user_and_space(client, "n2@example.com", space_name="")
    outsider = create_user_and_space(client, "out@example.com", space_name="Other Space")

    link_res = client.post(
        "/family/invites/link",
        headers=mgr["headers"],
        json={"role": "member", "expires_in_days": 7},
    )
    token = link_res.json()["token"]
    client.post(f"/family/invites/link/{token}/join", headers=mem["headers"])

    # Mgr gets notification about mem joining
    notifs = client.get("/notifications/", headers=mgr["headers"]).json()
    assert notifs["unread_count"] >= 1
    first_id = notifs["items"][0]["id"]
    assert client.patch(f"/notifications/{first_id}/read", headers=mgr["headers"]).status_code == 200
    assert client.get("/notifications/unread-count", headers=mgr["headers"]).json()["unread_count"] == 0

    # Event created by mgr notifies mem
    client.post(
        "/events/",
        headers=mgr["headers"],
        json={"name": "Dinner", "date": "2026-12-22", "category": "Family"},
    )
    mem_notifs = client.get("/notifications/", headers=mem["headers"]).json()
    assert mem_notifs["unread_count"] >= 1
    assert client.patch("/notifications/read-all", headers=mem["headers"]).status_code == 200
    assert client.get("/notifications/unread-count", headers=mem["headers"]).json()["unread_count"] == 0

    # Chat auto-creates default Family channel
    channels = client.get("/chat/channels", headers=mgr["headers"]).json()
    assert len(channels) == 1
    family_ch_id = channels[0]["id"]

    # Send & list messages; outsider gets 404
    send_res = client.post(
        f"/chat/channels/{family_ch_id}/messages",
        headers=mgr["headers"],
        json={"content": "Hello family!"},
    )
    assert send_res.status_code == 201
    assert client.get(f"/chat/channels/{family_ch_id}/messages", headers=outsider["headers"]).status_code == 404

    msgs = client.get(f"/chat/channels/{family_ch_id}/messages", headers=mem["headers"]).json()
    assert len(msgs) == 1
    assert msgs[0]["content"] == "Hello family!"

    # Mark channel read
    assert client.patch(f"/chat/channels/{family_ch_id}/read", headers=mem["headers"]).status_code == 200

    # Create group channel
    grp = client.post(
        "/chat/channels",
        headers=mgr["headers"],
        json={"name": "Parents", "member_ids": [mem["user_id"]]},
    )
    assert grp.status_code == 201
    assert grp.json()["member_count"] == 2

    # Support chat send, list, and staff reply
    sup_send = client.post(
        "/support/messages",
        headers=mem["headers"],
        json={"content": "Need help with billing"},
    )
    assert sup_send.status_code == 201
    ticket_id = sup_send.json()["ticket_id"]

    # A family manager is not Afamilia staff
    not_staff = client.post(
        f"/support/tickets/{ticket_id}/reply",
        headers=mgr["headers"],
        json={"content": "Pretending to be staff"},
    )
    assert not_staff.status_code == 403

    monkeypatch.setattr(settings, "ADMIN_USER_IDS", str(outsider["user_id"]))
    staff_reply = client.post(
        f"/support/tickets/{ticket_id}/reply",
        headers=outsider["headers"],
        json={"content": "We are looking into it!"},
    )
    assert staff_reply.status_code == 201

    sup_list = client.get("/support/messages", headers=mem["headers"]).json()
    assert len(sup_list) == 2
    assert sup_list[1]["sender_type"] == "staff"
