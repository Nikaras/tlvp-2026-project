"""Υλοποιήσεις Repository πάνω σε PostgreSQL (psycopg v3) — OCP & LSP."""
from __future__ import annotations

from typing import Any

import psycopg
from psycopg.errors import ForeignKeyViolation, UniqueViolation

from .domain import ConflictError, NotFound, Todo, TodoItem, User


def is_postgres_dsn(database: str) -> bool:
    return database.startswith(("postgresql://", "postgres://"))


class PostgresUserRepository:
    """Ικανοποιεί το UserRepository πάνω σε PostgreSQL."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS users ("
                "id SERIAL PRIMARY KEY, "
                "name TEXT NOT NULL, "
                "email TEXT NOT NULL UNIQUE, "
                "password_hash TEXT NOT NULL)"
            )

    def add(self, user: User) -> User:
        try:
            with psycopg.connect(self._dsn) as conn:
                row = conn.execute(
                    "INSERT INTO users (name, email, password_hash) "
                    "VALUES (%s, %s, %s) RETURNING id",
                    (user.name, user.email, user.password_hash),
                ).fetchone()
        except UniqueViolation as exc:
            raise ConflictError("υπάρχει ήδη χρήστης με αυτό το email") from exc
        assert row is not None
        return User(int(row[0]), user.name, user.email, user.password_hash)

    def get(self, user_id: int) -> User | None:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT id, name, email, password_hash FROM users WHERE id = %s",
                (user_id,),
            ).fetchone()
        return self._row_to_user(row) if row else None

    def get_by_email(self, email: str) -> User | None:
        target = email.strip().lower()
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT id, name, email, password_hash FROM users WHERE email = %s",
                (target,),
            ).fetchone()
        return self._row_to_user(row) if row else None

    @staticmethod
    def _row_to_user(row: tuple[Any, ...]) -> User:
        return User(int(row[0]), str(row[1]), str(row[2]), str(row[3]))


class PostgresTodoRepository:
    """Ικανοποιεί το TodoRepository πάνω σε PostgreSQL με ON DELETE CASCADE."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS todos ("
                "id SERIAL PRIMARY KEY, "
                "title TEXT NOT NULL, "
                "created_by INTEGER NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS todo_items ("
                "id SERIAL PRIMARY KEY, "
                "todo_id INTEGER NOT NULL REFERENCES todos(id) ON DELETE CASCADE, "
                "name TEXT NOT NULL, "
                "done BOOLEAN NOT NULL DEFAULT FALSE)"
            )

    @staticmethod
    def _items_for(conn: psycopg.Connection[tuple[Any, ...]], todo_id: int) -> list[TodoItem]:
        rows = conn.execute(
            "SELECT id, todo_id, name, done FROM todo_items "
            "WHERE todo_id = %s ORDER BY id ASC",
            (todo_id,),
        ).fetchall()
        return [TodoItem(int(r[0]), int(r[1]), str(r[2]), bool(r[3])) for r in rows]

    def list_by_user(self, user_id: int) -> list[Todo]:
        with psycopg.connect(self._dsn) as conn:
            rows = conn.execute(
                "SELECT id, title, created_by FROM todos "
                "WHERE created_by = %s ORDER BY id ASC",
                (user_id,),
            ).fetchall()
            return [
                Todo(int(r[0]), str(r[1]), int(r[2]), self._items_for(conn, int(r[0])))
                for r in rows
            ]

    def get(self, todo_id: int) -> Todo | None:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT id, title, created_by FROM todos WHERE id = %s",
                (todo_id,),
            ).fetchone()
            if row is None:
                return None
            return Todo(int(row[0]), str(row[1]), int(row[2]), self._items_for(conn, int(row[0])))

    def add(self, todo: Todo) -> Todo:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "INSERT INTO todos (title, created_by) VALUES (%s, %s) RETURNING id",
                (todo.title, todo.created_by),
            ).fetchone()
        assert row is not None
        return Todo(int(row[0]), todo.title, todo.created_by, [])

    def update(self, todo: Todo) -> Todo:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "UPDATE todos SET title = %s WHERE id = %s "
                "RETURNING id, title, created_by",
                (todo.title, todo.id),
            ).fetchone()
            if row is None:
                raise NotFound("το todo δεν βρέθηκε")
            return Todo(int(row[0]), str(row[1]), int(row[2]), self._items_for(conn, int(row[0])))

    def delete(self, todo_id: int) -> bool:
        with psycopg.connect(self._dsn) as conn:
            cur = conn.execute("DELETE FROM todos WHERE id = %s", (todo_id,))
            return cur.rowcount > 0

    def add_item(self, todo_id: int, item: TodoItem) -> TodoItem:
        try:
            with psycopg.connect(self._dsn) as conn:
                row = conn.execute(
                    "INSERT INTO todo_items (todo_id, name, done) "
                    "VALUES (%s, %s, %s) RETURNING id",
                    (todo_id, item.name, item.done),
                ).fetchone()
        except ForeignKeyViolation as exc:
            raise NotFound("το todo δεν βρέθηκε") from exc
        assert row is not None
        return TodoItem(int(row[0]), todo_id, item.name, item.done)

    def get_item(self, todo_id: int, item_id: int) -> TodoItem | None:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT id, todo_id, name, done FROM todo_items "
                "WHERE todo_id = %s AND id = %s",
                (todo_id, item_id),
            ).fetchone()
        return TodoItem(int(row[0]), int(row[1]), str(row[2]), bool(row[3])) if row else None

    def update_item(self, item: TodoItem) -> TodoItem:
        with psycopg.connect(self._dsn) as conn:
            cur = conn.execute(
                "UPDATE todo_items SET name = %s, done = %s "
                "WHERE todo_id = %s AND id = %s",
                (item.name, item.done, item.todo_id, item.id),
            )
            if cur.rowcount == 0:
                raise NotFound("το item δεν βρέθηκε")
        return TodoItem(item.id, item.todo_id, item.name, item.done)

    def delete_item(self, todo_id: int, item_id: int) -> bool:
        with psycopg.connect(self._dsn) as conn:
            cur = conn.execute(
                "DELETE FROM todo_items WHERE todo_id = %s AND id = %s",
                (todo_id, item_id),
            )
            return cur.rowcount > 0


class PostgresTokenBlocklistRepository:
    """Ικανοποιεί το TokenBlocklistRepository πάνω σε PostgreSQL."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS revoked_tokens ("
                "jti TEXT PRIMARY KEY, "
                "expires_at BIGINT NOT NULL)"
            )

    def revoke(self, jti: str, expires_at: int) -> None:
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                "INSERT INTO revoked_tokens (jti, expires_at) VALUES (%s, %s) "
                "ON CONFLICT (jti) DO UPDATE SET expires_at = EXCLUDED.expires_at",
                (jti, expires_at),
            )

    def is_revoked(self, jti: str) -> bool:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT 1 FROM revoked_tokens WHERE jti = %s",
                (jti,),
            ).fetchone()
        return row is not None