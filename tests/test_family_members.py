from datetime import date

import pytest

from app.models.chore import Chore
from app.models.family import FamilySpace
from tests.conftest import create_user_and_space


@pytest.fixture()
def ada(client):
    return create_user_and_space(client, "ada@example.com", space_name="Ada Home")


@pytest.fixture()
def ben(client):
    return create_user_and_space(client, "ben@example.com", firstname="Ben", surname="Obi", space_name="Ben Home")


def invite(client, manager, email, **extra):
    res = client.post(
        "/family/invite", headers=manager["headers"], json={"type": "email", "value": email, **extra}
    )
    assert res.status_code == 201, res.text
    return res.json()


def join(client, manager, user):
    item = invite(client, manager, user["email"])
    res = client.post(
        f"/family/invites/{item['id']}/accept", headers=user["headers"], json={"leave_current": True}
    )
    assert res.status_code == 200, res.text


def space(client, user):
    return client.get("/family/space", headers=user["headers"]).json()


def test_accepting_an_invite_moves_the_user(client, ada, ben, db_session):
    old_id = space(client, ben)["id"]
    link = client.post("/family/invites/link", headers=ben["headers"], json={}).json()["token"]
    client.get("/chat/channels", headers=ada["headers"])  # the family chat exists before Ben joins
    invite(client, ada, "ben@example.com")
    invite(client, ada, "BEN@example.com ", role="Brother", display_name="Benny", birthdate="2001-02-03")

    [item] = client.get("/family/invites", headers=ben["headers"]).json()
    assert (item["space_name"], item["inviter_name"]) == ("Ada Home", "Ada Lovelace")
    url = f"/family/invites/{item['id']}/accept"

    # Never moved without saying so
    assert client.post(url, headers=ben["headers"]).status_code == 400
    assert space(client, ben)["name"] == "Ben Home"

    joined = client.post(url, headers=ben["headers"], json={"leave_current": True}).json()
    assert (joined["role"], joined["display_name"], joined["birthdate"]) == ("Brother", "Benny", "2001-02-03")
    assert space(client, ben)["name"] == "Ada Home"
    assert len(client.get("/family/members", headers=ada["headers"]).json()) == 2
    assert client.get("/family/invites", headers=ben["headers"]).json() == []
    assert [c["name"] for c in client.get("/chat/channels", headers=ben["headers"]).json()] == ["Family"]

    # The old space keeps its data, but its links stop working
    assert db_session.get(FamilySpace, old_id) is not None
    assert client.get(f"/family/invites/link/{link}").status_code == 404


def test_last_manager_cannot_abandon_a_family(client, ada, ben):
    cleo = create_user_and_space(client, "cleo@example.com", firstname="Cleo", space_name="")
    join(client, ben, cleo)
    item = invite(client, ada, "ben@example.com")
    url = f"/family/invites/{item['id']}/accept"
    res = client.post(url, headers=ben["headers"], json={"leave_current": True})
    assert res.status_code == 400 and "manager" in res.json()["detail"]
    assert space(client, ben)["name"] == "Ben Home"

    # Someone else cannot use Ben's invitation
    assert client.post(url, headers=cleo["headers"], json={"leave_current": True}).status_code == 403


def test_join_link_can_move_a_user_and_counts_uses(client, ada, ben):
    link = client.post("/family/invites/link", headers=ada["headers"], json={"max_uses": 1}).json()["token"]
    assert len(link) == 10 and link.isalnum()
    url = f"/family/invites/link/{link}/join"
    assert client.post(url, headers=ben["headers"]).status_code == 400
    assert client.post(url, headers=ben["headers"], json={"leave_current": True}).status_code == 200
    assert space(client, ben)["name"] == "Ada Home"
    cleo = create_user_and_space(client, "cleo@example.com", space_name="")
    assert client.post(url, headers=cleo["headers"]).status_code == 400


def test_only_managers_rename_the_space(client, ada, ben):
    join(client, ada, ben)
    url = "/family/space"
    assert client.put(url, headers=ada["headers"], json={"name": " The Obis "}).json()["name"] == "The Obis"
    assert client.put(url, headers=ada["headers"], json={"name": "  "}).status_code == 400
    assert client.put(url, headers=ben["headers"], json={"name": "Mine"}).status_code == 403
    assert space(client, ben)["name"] == "The Obis"


def test_chores_can_have_several_people(client, ada, ben, db_session):
    outsider = create_user_and_space(client, "out@example.com", space_name="Elsewhere")
    join(client, ada, ben)
    both = [ada["user_id"], ben["user_id"]]
    body = {"title": "Dishes", "points_reward": 5, "assignee_ids": both}
    chore = client.post("/chores/", headers=ada["headers"], json=body).json()
    url = f"/chores/{chore['id']}"
    assert sorted(u["id"] for u in chore["assignees"]) == sorted(both)

    bad = {"assignee_ids": [outsider["user_id"]]}
    assert client.put(url, headers=ada["headers"], json=bad).status_code == 400
    assert client.post("/chores/", headers=ada["headers"], json={"title": "X", **bad}).status_code == 400

    # An edit that does not mention people keeps them
    assert len(client.put(url, headers=ben["headers"], json={"title": "Pots"}).json()["assignees"]) == 2

    # The assignee who does it gets the points
    client.patch(f"{url}/toggle", headers=ben["headers"])
    assert client.get("/rewards/summary", headers=ben["headers"]).json()["user_points"] == 5

    # Still editable after one of them has left; they cannot be added back
    member = next(
        m for m in client.get("/family/members", headers=ada["headers"]).json() if m["user_id"] == ben["user_id"]
    )
    client.delete(f"/family/members/{member['id']}", headers=ada["headers"])
    assert client.put(url, headers=ada["headers"], json={"assignee_ids": both}).status_code == 200
    cleared = client.put(url, headers=ada["headers"], json={"assignee_ids": []}).json()
    assert (cleared["assignees"], cleared["assignee_id"]) == ([], None)
    assert client.put(url, headers=ada["headers"], json={"assignee_ids": both}).status_code == 400

    # The older single field still works
    one = client.put(url, headers=ada["headers"], json={"assignee_id": ada["user_id"]}).json()
    assert [u["id"] for u in one["assignees"]] == [ada["user_id"]]
    client.delete(url, headers=ada["headers"])
    assert db_session.query(Chore).count() == 0


def test_expense_payer_and_times_are_kept(client, ada, ben):
    outsider = create_user_and_space(client, "out@example.com", space_name="Elsewhere")
    join(client, ada, ben)
    budget = client.post("/budgets/", headers=ada["headers"], json={"name": "Food", "total_limit": 100}).json()
    url = f"/budgets/{budget['id']}/expenses"
    body = {"name": "Rice", "amount": 5, "expense_date": date.today().isoformat(), "expense_time": "18:30"}
    mine = client.post(url, headers=ada["headers"], json=body).json()
    assert (mine["payer"]["id"], mine["expense_time"]) == (ada["user_id"], "18:30")
    bens = client.post(url, headers=ada["headers"], json={**body, "paid_by": ben["user_id"]}).json()
    assert bens["payer"]["name"] == "Ben Obi"
    wrong = {**body, "paid_by": outsider["user_id"]}
    assert client.post(url, headers=ada["headers"], json=wrong).status_code == 400
    assert client.put(f"{url}/{mine['id']}", headers=ada["headers"], json=wrong).status_code == 400

    event = {"name": "Party", "date": "2026-12-31", "time": "10:00", "end_time": "11:00", "category": "Fun"}
    assert client.post("/events/", headers=ada["headers"], json=event).json()["end_time"] == "11:00"


def test_direct_chat_is_named_after_the_other_person_and_reused(client, ada, ben):
    join(client, ada, ben)
    body = {"name": "x", "is_direct": True, "member_ids": [ben["user_id"]]}
    first = client.post("/chat/channels", headers=ada["headers"], json=body).json()
    assert first["name"] == "Ben Obi"
    again = client.post(
        "/chat/channels", headers=ben["headers"], json={**body, "member_ids": [ada["user_id"]]}
    ).json()
    assert (again["id"], again["name"]) == (first["id"], "Ada Lovelace")
    alone = client.post("/chat/channels", headers=ada["headers"], json={**body, "member_ids": []})
    assert alone.status_code == 400
