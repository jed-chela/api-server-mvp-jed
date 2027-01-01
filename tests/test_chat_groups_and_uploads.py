import os

from app.services import upload_service
from tests.conftest import create_user_and_space
from tests.test_family_members import ada, ben, join  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\nphoto"


def upload(client, user, content=PNG, name="a.png"):
    return client.post("/uploads/", headers=user["headers"], files={"file": (name, content, "image/png")})


def stored(url):
    return os.path.exists(os.path.join(upload_service.STATIC_DIR, url.removeprefix("/static/")))


def group(client, owner, *others):
    res = client.post(
        "/chat/channels",
        headers=owner["headers"],
        json={"name": "Trip", "member_ids": [o["user_id"] for o in others]},
    )
    assert res.status_code == 201, res.text
    return f"/chat/channels/{res.json()['id']}"


def test_only_real_images_are_stored(client, ada, monkeypatch):
    res = upload(client, ada, name="page.html")
    assert res.status_code == 201 and res.json()["url"].endswith(".png") and stored(res.json()["url"])
    assert upload(client, ada, b"<script>alert(1)</script>").status_code == 400
    assert client.post("/uploads/", files={"file": ("a.png", PNG, "image/png")}).status_code == 401
    monkeypatch.setattr(upload_service, "MAX_IMAGE_BYTES", 5)
    assert upload(client, ada).status_code == 413


def test_photo_messages_reach_the_other_account(client, ada, ben):
    join(client, ada, ben)
    chat = group(client, ada, ben)
    url = upload(client, ada).json()["url"]
    for bad in ("file:///data/a.jpg", "https://example.com/a.png", "/static/uploads/../main.py"):
        res = client.post(f"{chat}/messages", headers=ada["headers"], json={"content": "x", "media_url": bad})
        assert res.status_code == 422
        res = client.post("/support/messages", headers=ada["headers"], json={"content": "x", "media_url": bad})
        assert res.status_code == 422
    sent = client.post(f"{chat}/messages", headers=ada["headers"], json={"content": "[Photo]", "media_url": url})
    assert sent.status_code == 201
    [seen] = client.get(f"{chat}/messages", headers=ben["headers"]).json()
    assert seen["media_url"] == url
    assert client.get(chat, headers=ben["headers"]).json()["unread_count"] == 1
    support = client.post("/support/messages", headers=ben["headers"], json={"content": "", "media_url": url})
    assert support.json()["media_url"] == url


def test_group_changes_and_who_may_make_them(client, ada, ben):
    cleo = create_user_and_space(client, "cleo@example.com", firstname="Cleo", space_name="")
    outsider = create_user_and_space(client, "out@example.com", space_name="Elsewhere")
    join(client, ada, ben)
    join(client, ada, cleo)
    chat = group(client, ada, ben)
    add = f"{chat}/members"

    assert client.get(chat, headers=cleo["headers"]).status_code == 404
    bad = client.post(add, headers=ben["headers"], json={"user_ids": [outsider["user_id"]]})
    assert bad.status_code == 400
    for _ in range(2):  # adding someone twice changes nothing
        detail = client.post(add, headers=ben["headers"], json={"user_ids": [cleo["user_id"]]}).json()
    assert detail["member_count"] == len(detail["members"]) == 3
    assert detail["can_remove_members"] is False

    first, second = (upload(client, ben).json()["url"] for _ in range(2))
    client.put(chat, headers=ben["headers"], json={"image_url": first})
    edited = client.put(chat, headers=ben["headers"], json={"name": " Lagos ", "image_url": second}).json()
    assert (edited["name"], edited["image_url"]) == ("Lagos", second)
    assert not stored(first) and stored(second)
    assert client.put(chat, headers=ben["headers"], json={"name": " "}).status_code == 400

    assert client.delete(f"{add}/{cleo['user_id']}", headers=ben["headers"]).status_code == 403
    assert client.delete(f"{add}/{cleo['user_id']}", headers=ada["headers"]).status_code == 204
    assert client.get(chat, headers=cleo["headers"]).status_code == 404
    assert client.delete(f"{add}/{cleo['user_id']}", headers=ada["headers"]).status_code == 404

    # Leaving; the last one out removes the group and its picture
    assert client.delete(f"{add}/{ada['user_id']}", headers=ada["headers"]).status_code == 204
    assert client.delete(f"{add}/{ben['user_id']}", headers=ben["headers"]).status_code == 204
    assert client.get(chat, headers=ben["headers"]).status_code == 404
    assert not stored(second)


def test_family_chat_keeps_everyone(client, ada, ben):
    client.get("/chat/channels", headers=ada["headers"])
    [family] = client.get("/chat/channels", headers=ada["headers"]).json()
    chat = f"/chat/channels/{family['id']}"
    # Renaming it must not stop new members from being added
    client.put(chat, headers=ada["headers"], json={"name": "Home"})
    join(client, ada, ben)
    [seen] = client.get("/chat/channels", headers=ben["headers"]).json()
    assert (seen["id"], seen["name"], seen["is_default"]) == (family["id"], "Home", True)
    res = client.delete(f"{chat}/members/{ben['user_id']}", headers=ben["headers"])
    assert res.status_code == 400

    # Someone removed from the family is no longer listed in its groups
    member = next(
        m for m in client.get("/family/members", headers=ada["headers"]).json() if m["user_id"] == ben["user_id"]
    )
    client.delete(f"/family/members/{member['id']}", headers=ada["headers"])
    assert client.get(chat, headers=ada["headers"]).json()["member_count"] == 1


def test_direct_chats_cannot_be_turned_into_groups(client, ada, ben):
    join(client, ada, ben)
    body = {"name": "x", "is_direct": True, "member_ids": [ben["user_id"]]}
    chat = f"/chat/channels/{client.post('/chat/channels', headers=ada['headers'], json=body).json()['id']}"
    assert client.put(chat, headers=ada["headers"], json={"name": "y"}).status_code == 400
    added = client.post(f"{chat}/members", headers=ada["headers"], json={"user_ids": [ben["user_id"]]})
    assert added.status_code == 400
    assert client.delete(f"{chat}/members/{ada['user_id']}", headers=ada["headers"]).status_code == 400


def test_album_rename_and_photo_files(client, ada, ben):
    trip = client.post("/albums/", headers=ada["headers"], json={"name": "Trip"}).json()["id"]
    client.post("/albums/", headers=ada["headers"], json={"name": "Home"})
    url = f"/albums/{trip}"
    assert client.put(url, headers=ada["headers"], json={"name": " Lagos "}).json()["name"] == "Lagos"
    assert client.put(url, headers=ada["headers"], json={"name": "HOME"}).status_code == 400
    assert client.put(url, headers=ada["headers"], json={"name": " "}).status_code == 400
    assert client.put(url, headers=ben["headers"], json={"name": "Mine"}).status_code == 404

    page = {"file": ("x.html", b"<script>", "text/html")}
    assert client.post(f"{url}/photos", headers=ada["headers"], files=page).status_code == 400
    photo = client.post(f"{url}/photos", headers=ada["headers"], files={"file": ("a.png", PNG, "image/png")})
    path = photo.json()["file_path"]
    assert stored(path)
    client.delete(url, headers=ada["headers"])
    assert not stored(path)


def test_receipts_follow_their_expense(client, ada):
    budget = client.post("/budgets/", headers=ada["headers"], json={"name": "Food", "total_limit": 9}).json()
    url = f"/budgets/{budget['id']}/expenses"
    first, second = (upload(client, ada).json()["url"] for _ in range(2))
    body = {"name": "Rice", "amount": 5, "expense_date": "2026-12-31"}
    expense = client.post(url, headers=ada["headers"], json={**body, "receipt_url": first}).json()
    one = f"{url}/{expense['id']}"
    # An edit that does not mention the receipt keeps it
    assert client.put(one, headers=ada["headers"], json=body).json()["receipt_url"] == first
    assert client.put(one, headers=ada["headers"], json={**body, "receipt_url": second}).json()["receipt_url"] == second
    assert not stored(first)
    client.delete(one, headers=ada["headers"])
    assert not stored(second)
