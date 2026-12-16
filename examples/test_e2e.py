"""A real HTTP journey against a separate Uvicorn process."""

import os
import socket
import subprocess
import sys
import time

import httpx


def test_e2e(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    env = dict(os.environ, DATABASE_PATH=str(tmp_path / "e2e.db"))
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False
        ) as client:
            for _ in range(100):
                try:
                    if client.get("/health").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.1)
            else:
                raise AssertionError("Uvicorn did not start")

            assert (
                client.post(
                    "/auth/register",
                    json={
                        "first_name": "Maria",
                        "last_name": "Test",
                        "username": "e2e_user",
                        "password": "password123",
                    },
                ).status_code
                == 201
            )
            token = client.post(
                "/auth/login",
                json={
                    "username": "e2e_user",
                    "password": "password123",
                },
            ).json()["access_token"]
            client.headers["Authorization"] = f"Bearer {token}"
            category = client.post(
                "/categories", json={"name": "Study"}
            ).json()["id"]
            task = client.post(
                "/tasks",
                json={
                    "title": "Prepare for exam",
                    "category_id": category,
                },
            ).json()["id"]
            assert (
                client.patch(
                    f"/tasks/{task}/status", json={"status": "completed"}
                ).status_code
                == 200
            )
            assert (
                client.get("/tasks", params={"status": "completed"}).json()[
                    "total"
                ]
                == 1
            )
            assert client.delete(f"/tasks/{task}").status_code == 204
            assert client.get("/tasks").json()["total"] == 0
            assert client.delete(f"/categories/{category}").status_code == 204
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
