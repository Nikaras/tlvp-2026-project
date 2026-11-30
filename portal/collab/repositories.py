"""Repository: οι υπηρεσίες εξαρτώνται από τις διεπαφές (Protocol), όχι από την αποθήκη.

Μικρές διεπαφές, μία ανά οντότητα (ISP). Οι υλοποιήσεις στη μνήμη αρκούν για
ανάπτυξη και tests· οι υλοποιήσεις SQLite δείχνουν ότι η αποθήκη αλλάζει χωρίς
να αλλάξει καμία υπηρεσία (DIP, LSP).
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Collection
from dataclasses import replace
from datetime import datetime
from itertools import count
from typing import Protocol

from .domain import Contact, Conversation, GroupConversation, Post, PrivateConversation, User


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


# ---- Υλοποιήσεις πάνω σε SQLite ----

def _connect(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=30.0, check_same_thread=False)
    if path != ":memory:":
        db.execute("PRAGMA journal_mode=WAL")
    return db


class SqliteUserRepository:
    """Ικανοποιεί το UserRepository πάνω σε SQLite."""

    def __init__(self, path: str) -> None:
        self._db = _connect(path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS users ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "name TEXT NOT NULL, "
            "email TEXT NOT NULL UNIQUE, "
            "password_hash TEXT NOT NULL)"
        )

    @staticmethod
    def _user(row: tuple[int, str, str, str]) -> User:
        return User(*row)

    def add(self, user: User) -> User:
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (user.name, user.email, user.password_hash),
            )
        return replace(user, id=cursor.lastrowid or 0)

    def get(self, user_id: int) -> User | None:
        row = self._db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self._user(row) if row else None

    def by_email(self, email: str) -> User | None:
        row = self._db.execute(
            "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
        ).fetchone()
        return self._user(row) if row else None


class SqlitePostRepository:
    """Ικανοποιεί το PostRepository· το ελέγχει το ίδιο contract test με την InMemory."""

    def __init__(self, path: str) -> None:
        self._db = _connect(path)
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


class SqliteContactRepository:
    """Ικανοποιεί το ContactRepository με μοναδικότητα ανά ζεύγος χρηστών."""

    def __init__(self, path: str) -> None:
        self._db = _connect(path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS contacts ("
            "pair_low INTEGER NOT NULL, "
            "pair_high INTEGER NOT NULL, "
            "user_id INTEGER NOT NULL, "
            "contact_id INTEGER NOT NULL, "
            "accepted INTEGER NOT NULL, "
            "PRIMARY KEY (pair_low, pair_high))"
        )

    def save(self, contact: Contact) -> None:
        low, high = min(contact.user_id, contact.contact_id), max(contact.user_id, contact.contact_id)
        with self._db:
            self._db.execute(
                "INSERT INTO contacts (pair_low, pair_high, user_id, contact_id, accepted) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(pair_low, pair_high) DO UPDATE SET "
                "user_id = excluded.user_id, contact_id = excluded.contact_id, "
                "accepted = excluded.accepted",
                (low, high, contact.user_id, contact.contact_id, int(contact.accepted)),
            )

    def remove(self, contact: Contact) -> None:
        low, high = min(contact.user_id, contact.contact_id), max(contact.user_id, contact.contact_id)
        with self._db:
            self._db.execute(
                "DELETE FROM contacts WHERE pair_low = ? AND pair_high = ?",
                (low, high),
            )

    def between(self, a: int, b: int) -> Contact | None:
        low, high = min(a, b), max(a, b)
        row = self._db.execute(
            "SELECT user_id, contact_id, accepted FROM contacts "
            "WHERE pair_low = ? AND pair_high = ?",
            (low, high),
        ).fetchone()
        return Contact(int(row[0]), int(row[1]), bool(row[2])) if row else None

    def for_user(self, user_id: int) -> list[Contact]:
        rows = self._db.execute(
            "SELECT user_id, contact_id, accepted FROM contacts "
            "WHERE user_id = ? OR contact_id = ?",
            (user_id, user_id),
        ).fetchall()
        return [Contact(int(r[0]), int(r[1]), bool(r[2])) for r in rows]


def _build_private(conv_id: int, _name: str, members: list[int]) -> Conversation:
    return PrivateConversation(conv_id, members[0], members[1])


def _build_group(conv_id: int, name: str, members: list[int]) -> Conversation:
    return GroupConversation(conv_id, name, members)


_CONVERSATION_BUILDERS: dict[str, Callable[[int, str, list[int]], Conversation]] = {
    "private": _build_private,
    "group": _build_group,
}


class SqliteConversationRepository:
    """Ικανοποιεί το ConversationRepository χωρίς ελέγχους τύπου (πολυμορφισμός)."""

    def __init__(self, path: str) -> None:
        self._db = _connect(path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS conversation_ids (id INTEGER PRIMARY KEY AUTOINCREMENT)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS conversations ("
            "id INTEGER PRIMARY KEY, "
            "kind TEXT NOT NULL, "
            "name TEXT NOT NULL, "
            "created_at TEXT NOT NULL)"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS conversation_members ("
            "conversation_id INTEGER NOT NULL, "
            "position INTEGER NOT NULL, "
            "user_id INTEGER NOT NULL, "
            "PRIMARY KEY (conversation_id, user_id))"
        )
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS messages ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "conversation_id INTEGER NOT NULL, "
            "position INTEGER NOT NULL, "
            "author_id INTEGER NOT NULL, "
            "text TEXT NOT NULL, "
            "created_at TEXT NOT NULL, "
            "seen INTEGER NOT NULL, "
            "readers_json TEXT NOT NULL)"
        )

    def next_id(self) -> int:
        with self._db:
            cursor = self._db.execute("INSERT INTO conversation_ids DEFAULT VALUES")
        return int(cursor.lastrowid or 1)

    def save(self, conversation: Conversation) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO conversations (id, kind, name, created_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "kind = excluded.kind, name = excluded.name, created_at = excluded.created_at",
                (conversation.id, conversation.kind, conversation.title,
                 conversation.created_at.isoformat()),
            )
            self._db.execute(
                "DELETE FROM conversation_members WHERE conversation_id = ?",
                (conversation.id,),
            )
            self._db.executemany(
                "INSERT INTO conversation_members (conversation_id, position, user_id) "
                "VALUES (?, ?, ?)",
                [(conversation.id, pos, uid) for pos, uid in enumerate(conversation.member_ids)],
            )
            self._db.execute(
                "DELETE FROM messages WHERE conversation_id = ?",
                (conversation.id,),
            )
            msg_rows: list[tuple[int, int, int, str, str, int, str]] = []
            for pos, m in enumerate(conversation.messages):
                seen_flag, reader_ids = m.persistence_state()
                msg_rows.append((
                    conversation.id,
                    pos,
                    m.author_id,
                    m.text,
                    m.created_at.isoformat(),
                    int(seen_flag),
                    json.dumps(reader_ids),
                ))
            self._db.executemany(
                "INSERT INTO messages "
                "(conversation_id, position, author_id, text, created_at, seen, readers_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                msg_rows,
            )

    def _load(self, row: tuple[int, str, str, str]) -> Conversation:
        conv_id, kind, name, created_at_str = row
        member_rows = self._db.execute(
            "SELECT user_id FROM conversation_members "
            "WHERE conversation_id = ? ORDER BY position",
            (conv_id,),
        ).fetchall()
        member_ids = [int(r[0]) for r in member_rows]
        conversation = _CONVERSATION_BUILDERS[kind](conv_id, name, member_ids)
        conversation.created_at = datetime.fromisoformat(created_at_str)
        msg_rows = self._db.execute(
            "SELECT author_id, text, created_at, seen, readers_json FROM messages "
            "WHERE conversation_id = ? ORDER BY position",
            (conv_id,),
        ).fetchall()
        for author_id, text, msg_created, seen_int, readers_json in msg_rows:
            readers = [int(uid) for uid in json.loads(str(readers_json))]
            conversation.messages.append(
                conversation.restore_message(
                    int(author_id),
                    str(text),
                    datetime.fromisoformat(str(msg_created)),
                    bool(seen_int),
                    readers,
                )
            )
        return conversation

    def get(self, conversation_id: int) -> Conversation | None:
        row = self._db.execute(
            "SELECT id, kind, name, created_at FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        return self._load(row) if row else None

    def for_user(self, user_id: int) -> list[Conversation]:
        rows = self._db.execute(
            "SELECT c.id, c.kind, c.name, c.created_at FROM conversations c "
            "JOIN conversation_members m ON m.conversation_id = c.id "
            "WHERE m.user_id = ? ORDER BY c.id",
            (user_id,),
        ).fetchall()
        return [self._load(row) for row in rows]