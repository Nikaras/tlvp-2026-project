"""Διεπαφές Repository (ISP/DIP) με υλοποιήσεις InMemory (TDD) και SQLite."""
from __future__ import annotations

import sqlite3
import threading
from typing import Any, Protocol

from .domain import ConflictError, NotFound, Todo, TodoItem, User


class UserRepository(Protocol):
    def add(self, user: User) -> User: ...
    def get(self, user_id: int) -> User | None: ...
    def get_by_email(self, email: str) -> User | None: ...


class TodoRepository(Protocol):
    def list_by_user(self, user_id: int) -> list[Todo]: ...
    def get(self, todo_id: int) -> Todo | None: ...
    def add(self, todo: Todo) -> Todo: ...
    def update(self, todo: Todo) -> Todo: ...
    def delete(self, todo_id: int) -> bool: ...
    def add_item(self, todo_id: int, item: TodoItem) -> TodoItem: ...
    def get_item(self, todo_id: int, item_id: int) -> TodoItem | None: ...
    def update_item(self, item: TodoItem) -> TodoItem: ...
    def delete_item(self, todo_id: int, item_id: int) -> bool: ...


class TokenBlocklistRepository(Protocol):
    def revoke(self, jti: str, expires_at: int) -> None: ...
    def is_revoked(self, jti: str) -> bool: ...


# ---- InMemory υλοποιήσεις ---------------------------------------------------

class InMemoryUserRepository:
    def __init__(self) -> None:
        self._users: dict[int, User] = {}
        self._next_id = 1

    def add(self, user: User) -> User:
        if any(u.email == user.email for u in self._users.values()):
            raise ConflictError("υπάρχει ήδη χρήστης με αυτό το email")
        stored = User(self._next_id, user.name, user.email, user.password_hash)
        self._users[stored.id] = stored
        self._next_id += 1
        return self._clone(stored)

    def get(self, user_id: int) -> User | None:
        user = self._users.get(user_id)
        return self._clone(user) if user else None

    def get_by_email(self, email: str) -> User | None:
        target = email.strip().lower()
        for user in self._users.values():
            if user.email == target:
                return self._clone(user)
        return None

    @staticmethod
    def _clone(user: User) -> User:
        return User(user.id, user.name, user.email, user.password_hash)


class InMemoryTodoRepository:
    def __init__(self) -> None:
        self._todos: dict[int, Todo] = {}
        self._next_todo_id = 1
        self._next_item_id = 1

    def list_by_user(self, user_id: int) -> list[Todo]:
        return [
            self._clone_todo(t)
            for t in sorted(self._todos.values(), key=lambda x: x.id)
            if t.created_by == user_id
        ]

    def get(self, todo_id: int) -> Todo | None:
        todo = self._todos.get(todo_id)
        return self._clone_todo(todo) if todo else None

    def add(self, todo: Todo) -> Todo:
        stored = Todo(self._next_todo_id, todo.title, todo.created_by, [])
        self._todos[stored.id] = stored
        self._next_todo_id += 1
        return self._clone_todo(stored)

    def update(self, todo: Todo) -> Todo:
        stored = self._todos.get(todo.id)
        if stored is None:
            raise NotFound("το todo δεν βρέθηκε")
        stored.title = todo.title
        return self._clone_todo(stored)

    def delete(self, todo_id: int) -> bool:
        return self._todos.pop(todo_id, None) is not None

    def add_item(self, todo_id: int, item: TodoItem) -> TodoItem:
        stored_todo = self._todos.get(todo_id)
        if stored_todo is None:
            raise NotFound("το todo δεν βρέθηκε")
        stored_item = TodoItem(self._next_item_id, todo_id, item.name, item.done)
        self._next_item_id += 1
        stored_todo.items.append(stored_item)
        return self._clone_item(stored_item)

    def get_item(self, todo_id: int, item_id: int) -> TodoItem | None:
        stored_todo = self._todos.get(todo_id)
        if stored_todo is None:
            return None
        for item in stored_todo.items:
            if item.id == item_id:
                return self._clone_item(item)
        return None

    def update_item(self, item: TodoItem) -> TodoItem:
        stored_todo = self._todos.get(item.todo_id)
        if stored_todo is None:
            raise NotFound("το todo δεν βρέθηκε")
        for stored_item in stored_todo.items:
            if stored_item.id == item.id:
                stored_item.name = item.name
                stored_item.done = item.done
                return self._clone_item(stored_item)
        raise NotFound("το item δεν βρέθηκε")

    def delete_item(self, todo_id: int, item_id: int) -> bool:
        stored_todo = self._todos.get(todo_id)
        if stored_todo is None:
            return False
        before = len(stored_todo.items)
        stored_todo.items = [i for i in stored_todo.items if i.id != item_id]
        return len(stored_todo.items) < before

    @staticmethod
    def _clone_item(item: TodoItem) -> TodoItem:
        return TodoItem(item.id, item.todo_id, item.name, item.done)

    @classmethod
    def _clone_todo(cls, todo: Todo) -> Todo:
        return Todo(
            todo.id,
            todo.title,
            todo.created_by,
            [cls._clone_item(i) for i in todo.items],
        )


class InMemoryTokenBlocklistRepository:
    def __init__(self) -> None:
        self._revoked: dict[str, int] = {}

    def revoke(self, jti: str, expires_at: int) -> None:
        self._revoked[jti] = expires_at

    def is_revoked(self, jti: str) -> bool:
        return jti in self._revoked


# ---- SQLite υλοποιήσεις -----------------------------------------------------

def _open_sqlite(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


class SqliteUserRepository:
    def __init__(self, path: str) -> None:
        self._db = _open_sqlite(path)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS users ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "name TEXT NOT NULL, "
                "email TEXT NOT NULL UNIQUE, "
                "password_hash TEXT NOT NULL)"
            )
            self._db.commit()

    def close(self) -> None:
        self._db.close()

    def add(self, user: User) -> User:
        with self._lock:
            try:
                cur = self._db.execute(
                    "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                    (user.name, user.email, user.password_hash),
                )
                self._db.commit()
            except sqlite3.IntegrityError as exc:
                raise ConflictError("υπάρχει ήδη χρήστης με αυτό το email") from exc
            assert cur.lastrowid is not None
            return User(cur.lastrowid, user.name, user.email, user.password_hash)

    def get(self, user_id: int) -> User | None:
        with self._lock:
            row = self._db.execute(
                "SELECT id, name, email, password_hash FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return self._row_to_user(row) if row else None

    def get_by_email(self, email: str) -> User | None:
        target = email.strip().lower()
        with self._lock:
            row = self._db.execute(
                "SELECT id, name, email, password_hash FROM users WHERE email = ?",
                (target,),
            ).fetchone()
        return self._row_to_user(row) if row else None

    @staticmethod
    def _row_to_user(row: tuple[Any, ...]) -> User:
        return User(int(row[0]), str(row[1]), str(row[2]), str(row[3]))


class SqliteTodoRepository:
    def __init__(self, path: str) -> None:
        self._db = _open_sqlite(path)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS todos ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "title TEXT NOT NULL, "
                "created_by INTEGER NOT NULL)"
            )
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS todo_items ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "todo_id INTEGER NOT NULL, "
                "name TEXT NOT NULL, "
                "done INTEGER NOT NULL DEFAULT 0, "
                "FOREIGN KEY (todo_id) REFERENCES todos(id) ON DELETE CASCADE)"
            )
            self._db.commit()

    def close(self) -> None:
        self._db.close()

    def _items_for(self, todo_id: int) -> list[TodoItem]:
        rows = self._db.execute(
            "SELECT id, todo_id, name, done FROM todo_items "
            "WHERE todo_id = ? ORDER BY id ASC",
            (todo_id,),
        ).fetchall()
        return [self._row_to_item(r) for r in rows]

    def list_by_user(self, user_id: int) -> list[Todo]:
        with self._lock:
            todo_rows = self._db.execute(
                "SELECT id, title, created_by FROM todos "
                "WHERE created_by = ? ORDER BY id ASC",
                (user_id,),
            ).fetchall()
            return [
                Todo(int(r[0]), str(r[1]), int(r[2]), self._items_for(int(r[0])))
                for r in todo_rows
            ]

    def get(self, todo_id: int) -> Todo | None:
        with self._lock:
            row = self._db.execute(
                "SELECT id, title, created_by FROM todos WHERE id = ?",
                (todo_id,),
            ).fetchone()
            if row is None:
                return None
            return Todo(int(row[0]), str(row[1]), int(row[2]), self._items_for(int(row[0])))

    def add(self, todo: Todo) -> Todo:
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO todos (title, created_by) VALUES (?, ?)",
                (todo.title, todo.created_by),
            )
            self._db.commit()
            assert cur.lastrowid is not None
            return Todo(cur.lastrowid, todo.title, todo.created_by, [])

    def update(self, todo: Todo) -> Todo:
        with self._lock:
            cur = self._db.execute(
                "UPDATE todos SET title = ? WHERE id = ?",
                (todo.title, todo.id),
            )
            self._db.commit()
            if cur.rowcount == 0:
                raise NotFound("το todo δεν βρέθηκε")
            row = self._db.execute(
                "SELECT id, title, created_by FROM todos WHERE id = ?",
                (todo.id,),
            ).fetchone()
            assert row is not None
            return Todo(int(row[0]), str(row[1]), int(row[2]), self._items_for(int(row[0])))

    def delete(self, todo_id: int) -> bool:
        with self._lock:
            cur = self._db.execute("DELETE FROM todos WHERE id = ?", (todo_id,))
            self._db.commit()
            return cur.rowcount > 0

    def add_item(self, todo_id: int, item: TodoItem) -> TodoItem:
        with self._lock:
            try:
                cur = self._db.execute(
                    "INSERT INTO todo_items (todo_id, name, done) VALUES (?, ?, ?)",
                    (todo_id, item.name, int(item.done)),
                )
                self._db.commit()
            except sqlite3.IntegrityError as exc:
                raise NotFound("το todo δεν βρέθηκε") from exc
            assert cur.lastrowid is not None
            return TodoItem(cur.lastrowid, todo_id, item.name, item.done)

    def get_item(self, todo_id: int, item_id: int) -> TodoItem | None:
        with self._lock:
            row = self._db.execute(
                "SELECT id, todo_id, name, done FROM todo_items "
                "WHERE todo_id = ? AND id = ?",
                (todo_id, item_id),
            ).fetchone()
        return self._row_to_item(row) if row else None

    def update_item(self, item: TodoItem) -> TodoItem:
        with self._lock:
            cur = self._db.execute(
                "UPDATE todo_items SET name = ?, done = ? WHERE todo_id = ? AND id = ?",
                (item.name, int(item.done), item.todo_id, item.id),
            )
            self._db.commit()
            if cur.rowcount == 0:
                raise NotFound("το item δεν βρέθηκε")
            return TodoItem(item.id, item.todo_id, item.name, item.done)

    def delete_item(self, todo_id: int, item_id: int) -> bool:
        with self._lock:
            cur = self._db.execute(
                "DELETE FROM todo_items WHERE todo_id = ? AND id = ?",
                (todo_id, item_id),
            )
            self._db.commit()
            return cur.rowcount > 0

    @staticmethod
    def _row_to_item(row: tuple[Any, ...]) -> TodoItem:
        return TodoItem(int(row[0]), int(row[1]), str(row[2]), bool(row[3]))


class SqliteTokenBlocklistRepository:
    def __init__(self, path: str) -> None:
        self._db = _open_sqlite(path)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS revoked_tokens ("
                "jti TEXT PRIMARY KEY, "
                "expires_at INTEGER NOT NULL)"
            )
            self._db.commit()

    def close(self) -> None:
        self._db.close()

    def revoke(self, jti: str, expires_at: int) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO revoked_tokens (jti, expires_at) VALUES (?, ?)",
                (jti, expires_at),
            )
            self._db.commit()

    def is_revoked(self, jti: str) -> bool:
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM revoked_tokens WHERE jti = ?", (jti,)
            ).fetchone()
        return row is not None