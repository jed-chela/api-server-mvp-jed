from io import BytesIO
from fastapi.testclient import TestClient

from tests.conftest import create_user_and_space


def test_core_domains_crud_and_cross_space_isolation(client: TestClient):
    user_a = create_user_and_space(client, "a@example.com", space_name="Space A")
    user_b = create_user_and_space(client, "b@example.com", space_name="Space B")

    # Events
    ev_res = client.post(
        "/events/",
        headers=user_a["headers"],
        json={
            "name": "Picnic",
            "description": "Park outing",
            "date": "2026-12-20",
            "time": "14:00",
            "category": "Family",
        },
    )
    assert ev_res.status_code == 201
    ev_id = ev_res.json()["id"]
    assert client.put(f"/events/{ev_id}", headers=user_b["headers"], json={"name": "Hack"}).status_code == 404

    # Chores
    chore_res = client.post(
        "/chores/",
        headers=user_a["headers"],
        json={"title": "Dishes", "points_reward": 20, "status": "open"},
    )
    assert chore_res.status_code == 201
    chore_id = chore_res.json()["id"]
    assert client.patch(f"/chores/{chore_id}/toggle", headers=user_a["headers"]).json()["status"] == "closed"

    # Budgets & Expenses
    budget_res = client.post(
        "/budgets/",
        headers=user_a["headers"],
        json={"name": "Groceries", "total_limit": 500.0},
    )
    assert budget_res.status_code == 201
    budget_id = budget_res.json()["id"]

    exp_res = client.post(
        f"/budgets/{budget_id}/expenses",
        headers=user_a["headers"],
        json={"name": "Milk", "amount": 25.0, "expense_date": "2026-12-16", "category": "Food"},
    )
    assert exp_res.status_code == 201
    exp_id = exp_res.json()["id"]
    edited = {"name": "Milk", "amount": 40.0, "expense_date": "2026-12-17", "category": "Food"}
    exp_url = f"/budgets/{budget_id}/expenses/{exp_id}"
    assert client.put(exp_url, headers=user_b["headers"], json=edited).status_code == 404
    put_res = client.put(exp_url, headers=user_a["headers"], json=edited)
    assert put_res.status_code == 200
    assert (put_res.json()["amount"], put_res.json()["expense_date"]) == (40.0, "2026-12-17")
    budget = next(b for b in client.get("/budgets/", headers=user_a["headers"]).json() if b["id"] == budget_id)
    assert (budget["spend"], budget["remaining"]) == (40.0, 460.0)
    assert client.delete(f"/budgets/{budget_id}/expenses/{exp_id}", headers=user_a["headers"]).status_code == 204

    # Meals
    meal_res = client.post(
        "/meals/",
        headers=user_a["headers"],
        json={"title": "Oatmeal", "category": "Breakfast", "day": "Monday"},
    )
    assert meal_res.status_code == 201
    meal_id = meal_res.json()["id"]
    assert client.patch(f"/meals/{meal_id}/toggle", headers=user_a["headers"]).json()["selected"] is True

    # Albums & individual photo delete
    album_res = client.post(
        "/albums/",
        headers=user_a["headers"],
        json={"name": "Holidays", "description": "Winter trip"},
    )
    assert album_res.status_code == 201
    album_id = album_res.json()["id"]

    photo_res = client.post(
        f"/albums/{album_id}/photos",
        headers=user_a["headers"],
        files={"file": ("snow.png", BytesIO(b"\x89PNG\r\n\x1a\n"), "image/png")},
    )
    assert photo_res.status_code == 201
    photo_id = photo_res.json()["id"]

    assert client.delete(f"/albums/{album_id}/photos/{photo_id}", headers=user_b["headers"]).status_code == 404
    assert client.delete(f"/albums/{album_id}/photos/{photo_id}", headers=user_a["headers"]).status_code == 204
