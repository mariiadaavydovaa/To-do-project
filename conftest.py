import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as test_client:
        yield test_client


def register_and_login(client, username="maria"):
    data = {
        "first_name": "Maria",
        "last_name": "Test",
        "username": username,
        "password": "password123",
    }
    assert client.post("/auth/register", json=data).status_code == 201
    result = client.post(
        "/auth/login",
        json={"username": username, "password": data["password"]},
    )
    assert result.status_code == 200
    return result.json()


@pytest.fixture
def tokens(client):
    return register_and_login(client)


@pytest.fixture
def headers(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}
