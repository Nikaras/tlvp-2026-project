"""TDD unit tests για AuthService και TodoService με InMemory repositories (χωρίς DB)."""
from __future__ import annotations

import pytest

from app.domain import AuthError, ConflictError, Forbidden, NotFound, ValidationError
from app.repositories import (
    InMemoryTodoRepository,
    InMemoryTokenBlocklistRepository,
    InMemoryUserRepository,
)
from app.security import JwtTokenProvider, Pbkdf2PasswordHasher
from app.services import AuthService, TodoService

TEST_SECRET = "test-secret-key-for-unit-tests-at-least-32-bytes"


@pytest.fixture()
def auth_service() -> AuthService:
    return AuthService(
        users=InMemoryUserRepository(),
        blocklist=InMemoryTokenBlocklistRepository(),
        hasher=Pbkdf2PasswordHasher(iterations=1_000),
        tokens=JwtTokenProvider(TEST_SECRET, exp_minutes=30),
    )


@pytest.fixture()
def todo_service() -> TodoService:
    return TodoService(todos=InMemoryTodoRepository())


# ---- AuthService ------------------------------------------------------------

def test_signup_hashes_password_and_returns_valid_token(auth_service: AuthService) -> None:
    res = auth_service.signup("Άννα", "Anna@Example.com", "strong-pass-1")
    assert res.user.id == 1
    assert res.user.email == "anna@example.com"
    assert res.user.password_hash != "strong-pass-1"
    authenticated = auth_service.authenticate(res.access_token)
    assert authenticated.id == res.user.id


def test_signup_rejects_short_password_and_duplicate_email(auth_service: AuthService) -> None:
    with pytest.raises(ValidationError):
        auth_service.signup("Άννα", "anna@example.com", "short")

    auth_service.signup("Άννα", "anna@example.com", "strong-pass-1")
    with pytest.raises(ConflictError):
        auth_service.signup("Άννα 2", "ANNA@example.com", "another-pass-2")


def test_login_and_invalid_credentials(auth_service: AuthService) -> None:
    auth_service.signup("Νίκος", "nikos@example.com", "secret-1234")
    logged = auth_service.login("NIKOS@example.com", "secret-1234")
    assert logged.user.name == "Νίκος"
    assert auth_service.authenticate(logged.access_token).id == logged.user.id

    with pytest.raises(AuthError):
        auth_service.login("nikos@example.com", "wrong-password")
    with pytest.raises(AuthError):
        auth_service.login("unknown@example.com", "secret-1234")


def test_logout_revokes_only_current_token(auth_service: AuthService) -> None:
    first = auth_service.signup("Μαρία", "maria@example.com", "secret-1234")
    second = auth_service.login("maria@example.com", "secret-1234")

    auth_service.logout(first.access_token)

    with pytest.raises(AuthError):
        auth_service.authenticate(first.access_token)
    assert auth_service.authenticate(second.access_token).id == first.user.id


def test_authenticate_rejects_garbage_token(auth_service: AuthService) -> None:
    with pytest.raises(AuthError):
        auth_service.authenticate("not.a.valid.jwt")


# ---- TodoService: CRUD & Ιδιοκτησία ----------------------------------------

def test_todo_crud_and_user_isolation(todo_service: TodoService) -> None:
    t1 = todo_service.create_todo(user_id=1, title="Εργασία ΤΛΒΠ")
    t2 = todo_service.create_todo(user_id=2, title="Ψώνια")

    assert t1.created_by == 1
    assert [t.id for t in todo_service.list_todos(1)] == [t1.id]
    assert [t.id for t in todo_service.list_todos(2)] == [t2.id]

    updated = todo_service.update_todo(1, t1.id, "Εργασία ΤΛΒΠ — Τελικό")
    assert updated.title == "Εργασία ΤΛΒΠ — Τελικό"
    assert todo_service.get_todo(1, t1.id).title == "Εργασία ΤΛΒΠ — Τελικό"

    with pytest.raises(Forbidden):
        todo_service.get_todo(2, t1.id)
    with pytest.raises(Forbidden):
        todo_service.update_todo(2, t1.id, "Χάκινγκ")
    with pytest.raises(Forbidden):
        todo_service.delete_todo(2, t1.id)

    todo_service.delete_todo(1, t1.id)
    with pytest.raises(NotFound):
        todo_service.get_todo(1, t1.id)


def test_todo_items_crud_and_cascade_delete(todo_service: TodoService) -> None:
    todo = todo_service.create_todo(1, "Λίστα Σταδίου 4")
    item1 = todo_service.create_item(1, todo.id, "Γράψε tests")
    item2 = todo_service.create_item(1, todo.id, "Τρέξε mypy", done=True)

    assert item1.done is False
    assert item2.done is True

    fetched_todo = todo_service.get_todo(1, todo.id)
    assert [i.name for i in fetched_todo.items] == ["Γράψε tests", "Τρέξε mypy"]

    got = todo_service.get_item(1, todo.id, item1.id)
    assert got == item1

    updated = todo_service.update_item(1, todo.id, item1.id, done=True)
    assert updated.name == "Γράψε tests"
    assert updated.done is True

    renamed = todo_service.update_item(1, todo.id, item1.id, name="Γράψε TDD tests")
    assert renamed.name == "Γράψε TDD tests"
    assert renamed.done is True

    with pytest.raises(Forbidden):
        todo_service.create_item(2, todo.id, "Ξένο item")
    with pytest.raises(Forbidden):
        todo_service.get_item(2, todo.id, item1.id)
    with pytest.raises(Forbidden):
        todo_service.update_item(2, todo.id, item1.id, done=False)
    with pytest.raises(Forbidden):
        todo_service.delete_item(2, todo.id, item1.id)

    todo_service.delete_item(1, todo.id, item1.id)
    with pytest.raises(NotFound):
        todo_service.get_item(1, todo.id, item1.id)

    todo_service.delete_todo(1, todo.id)
    with pytest.raises(NotFound):
        todo_service.get_item(1, todo.id, item2.id)


def test_validation_errors_on_blank_title_or_item_name(todo_service: TodoService) -> None:
    with pytest.raises(ValidationError):
        todo_service.create_todo(1, "   ")
    todo = todo_service.create_todo(1, "Έγκυρο")
    with pytest.raises(ValidationError):
        todo_service.create_item(1, todo.id, "   ")