"""Repository: οι υπηρεσίες εξαρτώνται από τις διεπαφές (Protocol), όχι από την αποθήκη.

Μικρές διεπαφές, μία ανά οντότητα (ISP). Οι υλοποιήσεις στη μνήμη αρκούν για
ανάπτυξη και tests· η SqlitePostRepository δείχνει ότι η αποθήκη αλλάζει χωρίς
να αλλάξει καμία υπηρεσία (DIP, LSP).
"""
from __future__ import annotations

import sqlite3
from collections.abc import Collection
from dataclasses import replace
from datetime import datetime
from itertools import count
from typing import Protocol

from .domain import Contact, Conversation, Post, User


class UserRepository(Protocol):
    def add(self, user: User) -> User: ...
    def get(self, user_id: int) -> User | None: ...
    def by_email(self, email: str) -> User | None: ...


class PostRepository(Protocol):
    def add(self, post: Post) -> Post: ...
    def get(self, post_id: int) -> Post | None: ...
    def search(self, categories: Collection[str], q: str, limit: int, offset: int) -> list[Post]:
        """Posts των κατηγοριών που περιέχουν το q σε τίτλο ή περιεχόμενο, νεότερα πρώτα."""
        ...
    def count_by_category(self) -> dict[str, int]: ...


class ConversationRepository(Protocol):
    def next_id(self) -> int: ...
    def save(self, conversation: Conversation) -> None: ...
    def get(self, conversation_id: int) -> Conversation | None: ...
    def for_user(self, user_id: int) -> list[Conversation]: ...


class ContactRepository(Protocol):
    def save(self, contact: Contact) -> None: ...
    def remove(self, contact: Contact) -> None: ...
    def between(self, a: int, b: int) -> Contact | None: ...
    def for_user(self, user_id: int) -> list[Contact]: ...


# ---- Υλοποιήσεις στη μνήμη ----

class InMemoryUserRepository:
    def __init__(self) -> None:
        self._users: dict[int, User] = {}

    def add(self, user: User) -> User:
        saved = replace(user, id=len(self._users) + 1)
        self._users[saved.id] = saved
        return saved

    def get(self, user_id: int) -> User | None:
        return self._users.get(user_id)

    def by_email(self, email: str) -> User | None:
        return next((u for u in self._users.values() if u.email == email.strip().lower()), None)


class InMemoryPostRepository:
    def __init__(self) -> None:
        self._posts: dict[int, Post] = {}

    def add(self, post: Post) -> Post:
        saved = replace(post, id=len(self._posts) + 1)
        self._posts[saved.id] = saved
        return saved

    def get(self, post_id: int) -> Post | None:
        return self._posts.get(post_id)

    def search(self, categories: Collection[str], q: str, limit: int, offset: int) -> list[Post]:
        needle = q.casefold()
        found = [p for p in reversed(self._posts.values()) if p.category in categories
                 and (needle in p.title.casefold() or needle in p.content.casefold())]
        return found[offset:offset + limit]

    def count_by_category(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for post in self._posts.values():
            counts[post.category] = counts.get(post.category, 0) + 1
        return counts


class InMemoryConversationRepository:
    def __init__(self) -> None:
        self._conversations: dict[int, Conversation] = {}
        self._ids = count(1)

    def next_id(self) -> int:
        return next(self._ids)

    def save(self, conversation: Conversation) -> None:
        self._conversations[conversation.id] = conversation

    def get(self, conversation_id: int) -> Conversation | None:
        return self._conversations.get(conversation_id)

    def for_user(self, user_id: int) -> list[Conversation]:
        return [c for c in self._conversations.values() if user_id in c.member_ids]


class InMemoryContactRepository:
    def __init__(self) -> None:
        self._contacts: dict[frozenset[int], Contact] = {}   # μία εγγραφή ανά ζεύγος

    def save(self, contact: Contact) -> None:
        self._contacts[frozenset((contact.user_id, contact.contact_id))] = contact

    def remove(self, contact: Contact) -> None:
        self._contacts.pop(frozenset((contact.user_id, contact.contact_id)), None)

    def between(self, a: int, b: int) -> Contact | None:
        return self._contacts.get(frozenset((a, b)))

    def for_user(self, user_id: int) -> list[Contact]:
        return [c for pair, c in self._contacts.items() if user_id in pair]


# ---- Η ίδια διεπαφή posts πάνω σε SQLite ----

class SqlitePostRepository:
    """Ικανοποιεί το PostRepository· το ελέγχει το ίδιο contract test με την InMemory."""

    def __init__(self, path: str) -> None:
        self._db = sqlite3.connect(path, check_same_thread=False)
        # Το LIKE της SQLite αγνοεί πεζά-κεφαλαία μόνο στα λατινικά· για τα ελληνικά
        # ορίζουμε συνάρτηση fold(), ώστε η αναζήτηση να δίνει ό,τι και στη μνήμη.
        self._db.create_function("fold", 1, str.casefold, deterministic=True)
        self._db.execute("CREATE TABLE IF NOT EXISTS posts (id INTEGER PRIMARY KEY, author_id "
                         "INTEGER NOT NULL, category TEXT NOT NULL, title TEXT NOT NULL, "
                         "content TEXT NOT NULL, created_at TEXT NOT NULL)")

    @staticmethod
    def _post(row: tuple[int, int, str, str, str, str]) -> Post:
        return Post(*row[:5], created_at=datetime.fromisoformat(row[5]))

    def add(self, post: Post) -> Post:
        with self._db:                          # συναλλαγή: commit ή rollback
            cursor = self._db.execute(
                "INSERT INTO posts (author_id, category, title, content, created_at) "
                "VALUES (?, ?, ?, ?, ?)",       # παράμετροι, ποτέ συνένωση κειμένου
                (post.author_id, post.category, post.title, post.content,
                 post.created_at.isoformat()))
        return replace(post, id=cursor.lastrowid or 0)

    def get(self, post_id: int) -> Post | None:
        row = self._db.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        return self._post(row) if row else None

    def search(self, categories: Collection[str], q: str, limit: int, offset: int) -> list[Post]:
        marks = ", ".join("?" * len(categories))
        rows = self._db.execute(
            f"SELECT * FROM posts WHERE category IN ({marks}) "
            "AND (instr(fold(title), ?) > 0 OR instr(fold(content), ?) > 0) "
            "ORDER BY id DESC LIMIT ? OFFSET ?",
            (*categories, q.casefold(), q.casefold(), limit, offset)).fetchall()
        return [self._post(row) for row in rows]

    def count_by_category(self) -> dict[str, int]:
        return dict(self._db.execute("SELECT category, COUNT(*) FROM posts GROUP BY category"))
