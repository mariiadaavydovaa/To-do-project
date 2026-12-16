from datetime import timedelta

import pytest

from app.services import tasks as task_service
from conftest import register_and_login


def test_authentication(client, tokens, headers):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/tasks").status_code == 401
    assert (
        client.get(
            "/tasks", headers={"Authorization": "Bearer invalid"}
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/tasks",
            headers={"Authorization": f"Bearer {tokens['refresh_token']}"},
        ).status_code
        == 401
    )

    duplicate = {
        "first_name": "Maria",
        "last_name": "Test",
        "username": "maria",
        "password": "password123",
    }
    assert client.post("/auth/register", json=duplicate).status_code == 409
    for username in ("maria", "unknown"):
        assert (
            client.post(
                "/auth/login",
                json={"username": username, "password": "badpassword"},
            ).status_code
            == 401
        )

    assert (
        client.post(
            "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/auth/refresh", json={"refresh_token": tokens["access_token"]}
        ).status_code
        == 401
    )

    assert (
        client.patch(
            "/auth/password",
            headers=headers,
            json={"old_password": "wrongpass", "new_password": "newpass123"},
        ).status_code
        == 400
    )
    assert (
        client.patch(
            "/auth/password",
            headers=headers,
            json={"old_password": "password123", "new_password": "newpass123"},
        ).status_code
        == 204
    )
    assert client.get("/tasks", headers=headers).status_code == 401
    assert (
        client.post(
            "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/login", json={"username": "maria", "password": "newpass123"}
        ).status_code
        == 200
    )


def test_registration_validation(client):
    assert (
        client.post(
            "/auth/register",
            json={
                "first_name": " ",
                "last_name": "Test",
                "username": "x",
                "password": "123",
            },
        ).status_code
        == 422
    )


def test_categories_and_tasks(client, headers):
    result = client.post(
        "/categories", headers=headers, json={"name": "Study"}
    )
    assert result.status_code == 201
    category_id = result.json()["id"]
    category = f"/categories/{category_id}"
    assert client.get(category, headers=headers).json()["name"] == "Study"
    assert client.get("/categories", headers=headers).json() == [result.json()]
    assert (
        client.post(
            "/categories", headers=headers, json={"name": "Study"}
        ).status_code
        == 409
    )
    assert (
        client.patch(
            category, headers=headers, json={"name": "University"}
        ).json()["name"]
        == "University"
    )

    first = client.post(
        "/tasks",
        headers=headers,
        json={
            "title": "Read notes",
            "category_id": category_id,
            "priority": 1,
            "due_date": "2027-01-15",
        },
    )
    second = client.post(
        "/tasks",
        headers=headers,
        json={
            "title": "Solve exercises",
            "category_id": category_id,
            "priority": 3,
            "due_date": "2027-01-10",
        },
    )
    assert first.status_code == second.status_code == 201
    first_id = first.json()["id"]
    second_id = second.json()["id"]
    path = f"/tasks/{first_id}"
    assert client.get(path, headers=headers).json()["title"] == "Read notes"
    assert (
        client.patch(
            path,
            headers=headers,
            json={"title": "Review notes", "priority": 2},
        ).json()["title"]
        == "Review notes"
    )

    assert client.delete(category, headers=headers).status_code == 409
    updated = client.patch(
        f"{path}/status", headers=headers, json={"status": "completed"}
    ).json()
    assert updated["completed_at"] is not None
    repeated = client.patch(
        f"{path}/status", headers=headers, json={"status": "completed"}
    ).json()
    assert repeated["completed_at"] == updated["completed_at"]

    for sort in ("priority", "due_date"):
        page = client.get(
            "/tasks", headers=headers, params={"sort": sort, "limit": 1}
        ).json()
        assert page["total"] == 2 and page["items"][0]["id"] == second_id
    page = client.get(
        "/tasks",
        headers=headers,
        params={
            "status": "completed",
            "category_id": category_id,
        },
    ).json()
    assert page["total"] == 1 and page["items"][0]["id"] == first_id
    assert (
        len(
            client.get(
                "/tasks", headers=headers, params={"offset": 1, "limit": 1}
            ).json()["items"]
        )
        == 1
    )

    assert (
        client.patch(
            f"{path}/status", headers=headers, json={"status": "pending"}
        ).json()["completed_at"]
        is None
    )
    assert (
        client.patch(
            path, headers=headers, json={"category_id": None, "due_date": None}
        ).json()["category_id"]
        is None
    )

    assert client.delete(path, headers=headers).status_code == 204
    assert client.get(path, headers=headers).status_code == 404
    assert (
        client.delete(f"/tasks/{second_id}", headers=headers).status_code
        == 204
    )
    assert client.delete(category, headers=headers).status_code == 204
    assert client.get(category, headers=headers).status_code == 404


@pytest.mark.parametrize(
    "data",
    [
        {"title": ""},
        {"title": "   "},
        {"title": "x", "priority": 4},
        {"title": "x", "priority": "3"},
        {"title": "x", "category_id": -1},
        {"title": "x", "due_date": "not-a-date"},
        {"title": "x", "user_id": 1},
    ],
)
def test_task_validation(client, headers, data):
    assert client.post("/tasks", headers=headers, json=data).status_code == 422


def test_bad_inputs_and_isolation(client, headers):
    owner_category = client.post(
        "/categories", headers=headers, json={"name": "Personal"}
    ).json()["id"]
    owner_task = client.post(
        "/tasks", headers=headers, json={"title": "Private"}
    ).json()["id"]
    other = register_and_login(client, "other")
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    assert client.get("/tasks", headers=other_headers).json()["total"] == 0
    assert client.get("/categories", headers=other_headers).json() == []
    path = f"/tasks/{owner_task}"
    cat = f"/categories/{owner_category}"
    for url in (path, cat):
        assert client.get(url, headers=other_headers).status_code == 404
        assert client.delete(url, headers=other_headers).status_code == 404
    assert (
        client.patch(
            path, headers=other_headers, json={"title": "Changed"}
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"{path}/status",
            headers=other_headers,
            json={"status": "completed"},
        ).status_code
        == 404
    )
    assert (
        client.patch(
            cat, headers=other_headers, json={"name": "Changed"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/tasks",
            headers=other_headers,
            json={
                "title": "Invalid",
                "category_id": owner_category,
            },
        ).status_code
        == 404
    )

    for params in (
        {"limit": 101},
        {"offset": -1},
        {"status": "done"},
        {"sort": "id;DROP TABLE tasks"},
        {"category_id": 0},
    ):
        assert (
            client.get("/tasks", headers=headers, params=params).status_code
            == 422
        )
    for data in ({"title": None}, {"priority": None}, {"category_id": 9999}):
        expected = 404 if "category_id" in data else 422
        assert (
            client.patch(path, headers=headers, json=data).status_code
            == expected
        )
    assert (
        client.patch(
            f"{path}/status", headers=headers, json={"status": "done"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/categories", headers=headers, json={"name": " "}
        ).status_code
        == 422
    )

    # SQL-like text is stored as data, not executed.
    text = "'); DROP TABLE tasks; --"
    assert (
        client.post("/tasks", headers=headers, json={"title": text}).json()[
            "title"
        ]
        == text
    )
    assert client.get("/tasks", headers=headers).json()["total"] == 2


def test_prediction(client, headers, monkeypatch):
    assert client.get("/tasks/prediction", headers=headers).json() == {
        "estimated_minutes": None,
        "samples": 0,
        "source": "none",
    }
    category_id = client.post(
        "/categories", headers=headers, json={"name": "Study"}
    ).json()["id"]
    task_id = client.post(
        "/tasks",
        headers=headers,
        json={
            "title": "Homework",
            "category_id": category_id,
        },
    ).json()["id"]
    now = task_service.utc_now()
    # Simulate the passage of time without slowing down the test.
    monkeypatch.setattr(
        "app.api.tasks.utc_now", lambda: now + timedelta(hours=2)
    )
    assert (
        client.patch(
            f"/tasks/{task_id}/status",
            headers=headers,
            json={"status": "completed"},
        ).status_code
        == 200
    )
    result = client.get(
        "/tasks/prediction",
        headers=headers,
        params={"category_id": category_id},
    ).json()
    assert result["samples"] == 1
    assert result["source"] == "category"
    assert result["estimated_minutes"] == pytest.approx(120, abs=0.1)
    assert (
        client.get("/tasks/prediction", headers=headers).json()["source"]
        == "history"
    )
    assert (
        client.get(
            "/tasks/prediction",
            headers=headers,
            params={
                "category_id": 9999,
            },
        ).status_code
        == 404
    )
