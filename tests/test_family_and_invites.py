from fastapi.testclient import TestClient

from tests.conftest import create_user_and_space


def test_member_edit_and_delete_permissions(client: TestClient):
    manager = create_user_and_space(client, "mgr@example.com", space_name="Alpha")
    joiner = create_user_and_space(client, "mem@example.com", space_name="")

    # Manager creates an invite link
    link_res = client.post(
        "/family/invites/link",
        headers=manager["headers"],
        json={"role": "member", "expires_in_days": 7, "max_uses": 2},
    )
    assert link_res.status_code == 201
    token = link_res.json()["token"]

    # Joiner inspects link publicly and joins
    inspect_res = client.get(f"/family/invites/link/{token}")
    assert inspect_res.status_code == 200
    assert inspect_res.json()["space_name"] == "Alpha"

    join_res = client.post(f"/family/invites/link/{token}/join", headers=joiner["headers"])
    assert join_res.status_code == 200
    joiner_member_id = join_res.json()["id"]

    # Non-manager cannot delete or edit members
    members_res = client.get("/family/members", headers=manager["headers"])
    assert len(members_res.json()) == 2
    manager_member_id = [m["id"] for m in members_res.json() if m["user_id"] == manager["user_id"]][0]

    forbid_del = client.delete(f"/family/members/{manager_member_id}", headers=joiner["headers"])
    assert forbid_del.status_code == 403

    # Manager cannot remove self
    self_del = client.delete(f"/family/members/{manager_member_id}", headers=manager["headers"])
    assert self_del.status_code == 400

    # Manager edits extended member profile
    edit_res = client.put(
        f"/family/members/{joiner_member_id}",
        headers=manager["headers"],
        json={"display_name": "Kiddo", "birthdate": "2012-05-01", "passport": "P12345"},
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["display_name"] == "Kiddo"
    assert edit_res.json()["passport"] == "P12345"

    # Manager removes joiner
    del_res = client.delete(f"/family/members/{joiner_member_id}", headers=manager["headers"])
    assert del_res.status_code == 204

    # Revoke invite link and verify subsequent join/inspect fails
    revoke_res = client.delete(f"/family/invites/link/{token}", headers=manager["headers"])
    assert revoke_res.status_code == 204

    gone_res = client.get(f"/family/invites/link/{token}")
    assert gone_res.status_code == 410

    third_user = create_user_and_space(client, "third@example.com", space_name="")
    bad_join = client.post(f"/family/invites/link/{token}/join", headers=third_user["headers"])
    assert bad_join.status_code == 400
