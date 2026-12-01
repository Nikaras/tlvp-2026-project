"""End-to-end HTTP tests για όλα τα 12 endpoints, JWT auth, απομόνωση και OpenAPI."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

TEST_SECRET = "api-test-secret-key-at-least-32-bytes-long"


@pytest.fixture(params=["memory", "sqlite"])
def client(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[TestClient]:
    db = "" if request.param == "memory" else str(tmp_path / "api.db")
    application = create_app(Settings(secret_key=TEST_SECRET, database=db))
    with TestClient(application) as test_client:
        yield test_client


def signup_headers(
    client: TestClient, name: str, email: str, password: str = "Str0ngPass!1"
) -> dict[str, str]:
    res = client.post(
        "/signup", json={"name": name, "email": email, "password": password}
    )
    assert res.status_code == 201, res.text
    token: str = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_full_auth_and_todos_items_lifecycle(client: TestClient) -> None:
    # 1. Signup & Login
    res = client.post(
        "/signup",
        json={"name": "Άννα", "email": "anna@example.com", "password": "Str0ngPass!1"},
    )
    assert res.status_code == 201
    body: dict[str, Any] = res.json()
    assert body["user"]["email"] == "anna@example.com"
    assert "password_hash" not in body["user"]

    login_res = client.post(
        "/auth/login",
        json={"email": "anna@example.com", "password": "Str0ngPass!1"},
    )
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # 2. Todos CRUD
    assert client.get("/todos", headers=headers).json() == []

    created_todo = client.post(
        "/todos", json={"title": "Εργασία ΤΛΒΠ"}, headers=headers
    )
    assert created_todo.status_code == 201
    todo_id: int = created_todo.json()["id"]
    assert created_todo.json()["created_by"] == body["user"]["id"]

    got_todo = client.get(f"/todos/{todo_id}", headers=headers)
    assert got_todo.status_code == 200
    assert got_todo.json()["title"] == "Εργασία ΤΛΒΠ"

    upd_todo = client.put(
        f"/todos/{todo_id}", json={"title": "Εργασία ΤΛΒΠ — Έτοιμη"}, headers=headers
    )
    assert upd_todo.status_code == 200
    assert upd_todo.json()["title"] == "Εργασία ΤΛΒΠ — Έτοιμη"

    # 3. Items CRUD
    created_item = client.post(
        f"/todos/{todo_id}/items",
        json={"name": "Δοκιμές httpie", "done": False},
        headers=headers,
    )
    assert created_item.status_code == 201
    item_id: int = created_item.json()["id"]

    got_item = client.get(f"/todos/{todo_id}/items/{item_id}", headers=headers)
    assert got_item.status_code == 200
    assert got_item.json() == {
        "id": item_id,
        "todo_id": todo_id,
        "name": "Δοκιμές httpie",
        "done": False,
    }

    upd_item = client.put(
        f"/todos/{todo_id}/items/{item_id}",
        json={"name": "Δοκιμές httpie & OpenAPI", "done": True},
        headers=headers,
    )
    assert upd_item.status_code == 200
    assert upd_item.json()["done"] is True
    assert upd_item.json()["name"] == "Δοκιμές httpie & OpenAPI"

    listed = client.get("/todos", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert len(listed.json()[0]["items"]) == 1

    del_item = client.delete(f"/todos/{todo_id}/items/{item_id}", headers=headers)
    assert del_item.status_code == 204
    assert client.get(f"/todos/{todo_id}/items/{item_id}", headers=headers).status_code == 404

    # 4. Delete todo (cascade) & Logout
    client.post(f"/todos/{todo_id}/items", json={"name": "Θα διαγραφεί"}, headers=headers)
    del_todo = client.delete(f"/todos/{todo_id}", headers=headers)
    assert del_todo.status_code == 204
    assert client.get(f"/todos/{todo_id}", headers=headers).status_code == 404

    logout_res = client.post("/auth/logout", headers=headers)
    assert logout_res.status_code == 204
    assert client.get("/todos", headers=headers).status_code == 401


def test_user_isolation_returns_403_for_other_users_todos(client: TestClient) -> None:
    anna = signup_headers(client, "Άννα", "anna@example.com")
    nikos = signup_headers(client, "Νίκος", "nikos@example.com")

    todo_id: int = client.post("/todos", json={"title": "Ιδιωτικό"}, headers=anna).json()["id"]
    item_id: int = client.post(
        f"/todos/{todo_id}/items", json={"name": "Μυστικό"}, headers=anna
    ).json()["id"]

    assert client.get("/todos", headers=nikos).json() == []
    assert client.get(f"/todos/{todo_id}", headers=nikos).status_code == 403
    assert client.put(f"/todos/{todo_id}", json={"title": "X"}, headers=nikos).status_code == 403
    assert client.delete(f"/todos/{todo_id}", headers=nikos).status_code == 403
    assert client.get(f"/todos/{todo_id}/items/{item_id}", headers=nikos).status_code == 403
    assert (
        client.post(f"/todos/{todo_id}/items", json={"name": "X"}, headers=nikos).status_code
        == 403
    )
    assert (
        client.put(f"/todos/{todo_id}/items/{item_id}", json={"done": True}, headers=nikos).status_code
        == 403
    )
    assert client.delete(f"/todos/{todo_id}/items/{item_id}", headers=nikos).status_code == 403


def test_error_codes_401_404_409_422(client: TestClient) -> None:
    # 401 χωρίς token ή με λάθος credentials
    assert client.get("/todos").status_code == 401
    assert client.post("/auth/logout").status_code == 401
    assert client.get("/todos", headers={"Authorization": "Bearer bad"}).status_code == 401
    assert (
        client.post("/auth/login", json={"email": "no@example.com", "password": "wrong"}).status_code
        == 401
    )

    headers = signup_headers(client, "Άννα", "anna@example.com")

    # 409 διπλό email
    dup = client.post(
        "/signup",
        json={"name": "Άννα 2", "email": "anna@example.com", "password": "Str0ngPass!1"},
    )
    assert dup.status_code == 409

    # 404 ανύπαρκτοι πόροι
    assert client.get("/todos/999", headers=headers).status_code == 404
    assert client.delete("/todos/999", headers=headers).status_code == 404

    # 422 κενός τίτλος (μόνο κενά) & σύντομος κωδικός
    assert client.post("/todos", json={"title": "   "}, headers=headers).status_code == 422
    assert (
        client.post(
            "/signup", json={"name": "X", "email": "x@example.com", "password": "123"}
        ).status_code
        == 422
    )


def test_openapi_documents_all_12_endpoints() -> None:
    application = create_app(Settings(secret_key=TEST_SECRET, database=""))
    with TestClient(application) as test_client:
        assert test_client.get("/docs").status_code == 200
        spec = test_client.get("/openapi.json")
        assert spec.status_code == 200
        paths: dict[str, Any] = spec.json()["paths"]

        expected: dict[str, set[str]] = {
            "/signup": {"post"},
            "/auth/login": {"post"},
            "/auth/logout": {"post"},
            "/todos": {"get", "post"},
            "/todos/{todo_id}": {"get", "put", "delete"},
            "/todos/{todo_id}/items": {"post"},
            "/todos/{todo_id}/items/{item_id}": {"get", "put", "delete"},
        }
        for path, methods in expected.items():
            assert path in paths, f"Λείπει το path {path} από το OpenAPI"
            assert methods.issubset(paths[path].keys()), f"Λείπουν methods για {path}"

def test_root_redirects_to_docs_without_polluting_openapi() -> None:
    application = create_app(Settings(secret_key=TEST_SECRET, database=""))
    with TestClient(application) as test_client:
        res = test_client.get("/", follow_redirects=False)
        assert res.status_code == 307
        assert res.headers["location"] == "/docs"
        assert "/" not in test_client.get("/openapi.json").json()["paths"]