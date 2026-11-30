"""LSP contract tests: InMemory, SQLite και PostgreSQL περνούν τους ίδιους ελέγχους."""
from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from app.domain import ConflictError, NotFound, Todo, TodoItem, User
from app.postgres_repositories import (
    PostgresTodoRepository,
    PostgresTokenBlocklistRepository,
    PostgresUserRepository,
)
from app.repositories import (
    InMemoryTodoRepository,
    InMemoryTokenBlocklistRepository,
    InMemoryUserRepository,
    SqliteTodoRepository,
    SqliteTokenBlocklistRepository,
    SqliteUserRepository,
    TodoRepository,
    TokenBlocklistRepository,
    UserRepository,
)


def _postgres_dsn() -> str:
    dsn = os.environ.get("TEST_TODO_PG_URL", "")
    if not dsn:
        pytest.skip("ορίστε TEST_TODO_PG_URL για εκτέλεση contract tests σε PostgreSQL")
    return dsn


def _drop_tables(dsn: str, *tables: str) -> None:
    with psycopg.connect(dsn) as conn:
        for table in tables:
            conn.execute(f"DROP TABLE IF EXISTS {table} CASCADE")


@pytest.fixture(params=["memory", "sqlite", "postgres"])
def user_repo(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[UserRepository]:
    if request.param == "memory":
        yield InMemoryUserRepository()
        return
    if request.param == "postgres":
        dsn = _postgres_dsn()
        _drop_tables(dsn, "users")
        yield PostgresUserRepository(dsn)
        return
    repo = SqliteUserRepository(str(tmp_path / "users.db"))
    try:
        yield repo
    finally:
        repo.close()


@pytest.fixture(params=["memory", "sqlite", "postgres"])
def todo_repo(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[TodoRepository]:
    if request.param == "memory":
        yield InMemoryTodoRepository()
        return
    if request.param == "postgres":
        dsn = _postgres_dsn()
        _drop_tables(dsn, "todo_items", "todos")
        yield PostgresTodoRepository(dsn)
        return
    repo = SqliteTodoRepository(str(tmp_path / "todos.db"))
    try:
        yield repo
    finally:
        repo.close()


@pytest.fixture(params=["memory", "sqlite", "postgres"])
def blocklist_repo(
    request: pytest.FixtureRequest, tmp_path: Path
) -> Iterator[TokenBlocklistRepository]:
    if request.param == "memory":
        yield InMemoryTokenBlocklistRepository()
        return
    if request.param == "postgres":
        dsn = _postgres_dsn()
        _drop_tables(dsn, "revoked_tokens")
        yield PostgresTokenBlocklistRepository(dsn)
        return
    repo = SqliteTokenBlocklistRepository(str(tmp_path / "tokens.db"))
    try:
        yield repo
    finally:
        repo.close()


# ---- UserRepository contract ------------------------------------------------

def test_user_add_get_and_duplicate_email(user_repo: UserRepository) -> None:
    first = user_repo.add(User(0, "Άννα", "Anna@Example.com", "hash1"))
    second = user_repo.add(User(0, "Νίκος", "nikos@example.com", "hash2"))
    assert (first.id, second.id) == (1, 2)
    assert user_repo.get(first.id) == first
    assert user_repo.get(999) is None
    assert user_repo.get_by_email("ANNA@example.com") == first
    assert user_repo.get_by_email("missing@example.com") is None

    with pytest.raises(ConflictError):
        user_repo.add(User(0, "Άλλη", "anna@example.com", "hash3"))


# ---- TodoRepository contract ------------------------------------------------

def test_todo_crud_and_items_cascade(todo_repo: TodoRepository) -> None:
    t1 = todo_repo.add(Todo(0, "Διάβασμα", created_by=1))
    t2 = todo_repo.add(Todo(0, "Άλλο", created_by=2))
    assert [t.id for t in todo_repo.list_by_user(1)] == [t1.id]
    assert [t.id for t in todo_repo.list_by_user(2)] == [t2.id]

    i1 = todo_repo.add_item(t1.id, TodoItem(0, t1.id, "Κεφάλαιο 1", False))
    i2 = todo_repo.add_item(t1.id, TodoItem(0, t1.id, "Κεφάλαιο 2", True))
    assert todo_repo.get_item(t1.id, i1.id) == i1
    assert todo_repo.get_item(t2.id, i1.id) is None

    updated_todo = todo_repo.update(Todo(t1.id, "Διάβασμα ΤΛΒΠ", 1))
    assert updated_todo.title == "Διάβασμα ΤΛΒΠ"
    assert updated_todo.items == [i1, i2]

    listed = todo_repo.list_by_user(1)
    assert len(listed) == 1 and listed[0].items == [i1, i2]

    updated_item = todo_repo.update_item(TodoItem(i1.id, t1.id, "Κεφάλαιο 1+", True))
    assert updated_item.name == "Κεφάλαιο 1+" and updated_item.done is True

    assert todo_repo.delete_item(t1.id, i1.id) is True
    assert todo_repo.delete_item(t1.id, i1.id) is False
    assert todo_repo.get_item(t1.id, i1.id) is None

    assert todo_repo.delete(t1.id) is True
    assert todo_repo.delete(t1.id) is False
    assert todo_repo.get(t1.id) is None
    assert todo_repo.get_item(t1.id, i2.id) is None


def test_todo_missing_entities_raise_not_found(todo_repo: TodoRepository) -> None:
    with pytest.raises(NotFound):
        todo_repo.update(Todo(999, "Άγνωστο", 1))
    with pytest.raises(NotFound):
        todo_repo.add_item(999, TodoItem(0, 999, "Ορφανό", False))
    with pytest.raises(NotFound):
        todo_repo.update_item(TodoItem(1, 999, "Ορφανό", True))


# ---- TokenBlocklistRepository contract --------------------------------------

def test_blocklist_revoke_is_idempotent(blocklist_repo: TokenBlocklistRepository) -> None:
    assert blocklist_repo.is_revoked("jti-1") is False
    blocklist_repo.revoke("jti-1", 1_900_000_000)
    blocklist_repo.revoke("jti-1", 1_900_000_000)
    assert blocklist_repo.is_revoked("jti-1") is True
    assert blocklist_repo.is_revoked("jti-2") is False