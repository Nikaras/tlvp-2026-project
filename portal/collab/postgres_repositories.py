"""Υλοποιήσεις Repository πάνω σε PostgreSQL (psycopg v3) — OCP, DIP, LSP."""
from __future__ import annotations

import json
from collections.abc import Callable, Collection
from dataclasses import replace
from datetime import datetime
from typing import Any

import psycopg

from .domain import (
    Contact,
    Conversation,
    GroupConversation,
    Post,
    PrivateConversation,
    User,
)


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

    @staticmethod
    def _user(row: tuple[Any, ...]) -> User:
        return User(int(row[0]), str(row[1]), str(row[2]), str(row[3]))

    def add(self, user: User) -> User:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "INSERT INTO users (name, email, password_hash) "
                "VALUES (%s, %s, %s) RETURNING id",
                (user.name, user.email, user.password_hash),
            ).fetchone()
        assert row is not None
        return replace(user, id=int(row[0]))

    def get(self, user_id: int) -> User | None:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT id, name, email, password_hash FROM users WHERE id = %s",
                (user_id,),
            ).fetchone()
        return self._user(row) if row else None

    def by_email(self, email: str) -> User | None:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT id, name, email, password_hash FROM users WHERE email = %s",
                (email.strip().lower(),),
            ).fetchone()
        return self._user(row) if row else None


class PostgresPostRepository:
    """Ικανοποιεί το PostRepository πάνω σε PostgreSQL με case-insensitive αναζήτηση."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS posts ("
                "id SERIAL PRIMARY KEY, "
                "author_id INTEGER NOT NULL, "
                "category TEXT NOT NULL, "
                "title TEXT NOT NULL, "
                "content TEXT NOT NULL, "
                "created_at TEXT NOT NULL)"
            )

    @staticmethod
    def _post(row: tuple[Any, ...]) -> Post:
        return Post(
            int(row[0]),
            int(row[1]),
            str(row[2]),
            str(row[3]),
            str(row[4]),
            created_at=datetime.fromisoformat(str(row[5])),
        )

    def add(self, post: Post) -> Post:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "INSERT INTO posts (author_id, category, title, content, created_at) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (
                    post.author_id,
                    post.category,
                    post.title,
                    post.content,
                    post.created_at.isoformat(),
                ),
            ).fetchone()
        assert row is not None
        return replace(post, id=int(row[0]))

    def get(self, post_id: int) -> Post | None:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT id, author_id, category, title, content, created_at "
                "FROM posts WHERE id = %s",
                (post_id,),
            ).fetchone()
        return self._post(row) if row else None

    def search(
        self, categories: Collection[str], q: str, limit: int, offset: int
    ) -> list[Post]:
        cat_list = list(categories)
        if not cat_list:
            return []
        with psycopg.connect(self._dsn) as conn:
            rows = conn.execute(
                "SELECT id, author_id, category, title, content, created_at "
                "FROM posts WHERE category = ANY(%s) "
                "AND (STRPOS(LOWER(title), LOWER(%s)) > 0 "
                "OR STRPOS(LOWER(content), LOWER(%s)) > 0) "
                "ORDER BY id DESC LIMIT %s OFFSET %s",
                (cat_list, q, q, limit, offset),
            ).fetchall()
        return [self._post(row) for row in rows]

    def count_by_category(self) -> dict[str, int]:
        with psycopg.connect(self._dsn) as conn:
            rows = conn.execute(
                "SELECT category, COUNT(*) FROM posts GROUP BY category"
            ).fetchall()
        return {str(r[0]): int(r[1]) for r in rows}


class PostgresContactRepository:
    """Ικανοποιεί το ContactRepository με μοναδικότητα ανά ζεύγος χρηστών."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS contacts ("
                "pair_low INTEGER NOT NULL, "
                "pair_high INTEGER NOT NULL, "
                "user_id INTEGER NOT NULL, "
                "contact_id INTEGER NOT NULL, "
                "accepted BOOLEAN NOT NULL, "
                "PRIMARY KEY (pair_low, pair_high))"
            )

    def save(self, contact: Contact) -> None:
        low = min(contact.user_id, contact.contact_id)
        high = max(contact.user_id, contact.contact_id)
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                "INSERT INTO contacts (pair_low, pair_high, user_id, contact_id, accepted) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (pair_low, pair_high) DO UPDATE SET "
                "user_id = EXCLUDED.user_id, "
                "contact_id = EXCLUDED.contact_id, "
                "accepted = EXCLUDED.accepted",
                (low, high, contact.user_id, contact.contact_id, contact.accepted),
            )

    def remove(self, contact: Contact) -> None:
        low = min(contact.user_id, contact.contact_id)
        high = max(contact.user_id, contact.contact_id)
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                "DELETE FROM contacts WHERE pair_low = %s AND pair_high = %s",
                (low, high),
            )

    def between(self, a: int, b: int) -> Contact | None:
        low, high = min(a, b), max(a, b)
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT user_id, contact_id, accepted FROM contacts "
                "WHERE pair_low = %s AND pair_high = %s",
                (low, high),
            ).fetchone()
        return Contact(int(row[0]), int(row[1]), bool(row[2])) if row else None

    def for_user(self, user_id: int) -> list[Contact]:
        with psycopg.connect(self._dsn) as conn:
            rows = conn.execute(
                "SELECT user_id, contact_id, accepted FROM contacts "
                "WHERE user_id = %s OR contact_id = %s",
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


class PostgresConversationRepository:
    """Ικανοποιεί το ConversationRepository χωρίς if/isinstance (πολυμορφισμός)."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        with psycopg.connect(self._dsn) as conn:
            conn.execute("CREATE SEQUENCE IF NOT EXISTS conversation_id_seq")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS conversations ("
                "id INTEGER PRIMARY KEY, "
                "kind TEXT NOT NULL, "
                "name TEXT NOT NULL, "
                "created_at TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS conversation_members ("
                "conversation_id INTEGER NOT NULL, "
                "position INTEGER NOT NULL, "
                "user_id INTEGER NOT NULL, "
                "PRIMARY KEY (conversation_id, user_id))"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS messages ("
                "id SERIAL PRIMARY KEY, "
                "conversation_id INTEGER NOT NULL, "
                "position INTEGER NOT NULL, "
                "author_id INTEGER NOT NULL, "
                "text TEXT NOT NULL, "
                "created_at TEXT NOT NULL, "
                "seen BOOLEAN NOT NULL, "
                "readers_json TEXT NOT NULL)"
            )

    def next_id(self) -> int:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute("SELECT nextval('conversation_id_seq')").fetchone()
        assert row is not None
        return int(row[0])

    def save(self, conversation: Conversation) -> None:
        with psycopg.connect(self._dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO conversations (id, kind, name, created_at) "
                    "VALUES (%s, %s, %s, %s) "
                    "ON CONFLICT (id) DO UPDATE SET "
                    "kind = EXCLUDED.kind, "
                    "name = EXCLUDED.name, "
                    "created_at = EXCLUDED.created_at",
                    (
                        conversation.id,
                        conversation.kind,
                        conversation.title,
                        conversation.created_at.isoformat(),
                    ),
                )
                cur.execute(
                    "DELETE FROM conversation_members WHERE conversation_id = %s",
                    (conversation.id,),
                )
                if conversation.member_ids:
                    cur.executemany(
                        "INSERT INTO conversation_members (conversation_id, position, user_id) "
                        "VALUES (%s, %s, %s)",
                        [
                            (conversation.id, pos, uid)
                            for pos, uid in enumerate(conversation.member_ids)
                        ],
                    )
                cur.execute(
                    "DELETE FROM messages WHERE conversation_id = %s",
                    (conversation.id,),
                )
                msg_rows: list[tuple[int, int, int, str, str, bool, str]] = []
                for pos, m in enumerate(conversation.messages):
                    seen_flag, reader_ids = m.persistence_state()
                    msg_rows.append((
                        conversation.id,
                        pos,
                        m.author_id,
                        m.text,
                        m.created_at.isoformat(),
                        seen_flag,
                        json.dumps(reader_ids),
                    ))
                if msg_rows:
                    cur.executemany(
                        "INSERT INTO messages "
                        "(conversation_id, position, author_id, text, created_at, seen, readers_json) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        msg_rows,
                    )

    @staticmethod
    def _load(
        conn: psycopg.Connection[tuple[Any, ...]], row: tuple[Any, ...]
    ) -> Conversation:
        conv_id = int(row[0])
        kind = str(row[1])
        name = str(row[2])
        created_at_str = str(row[3])
        member_rows = conn.execute(
            "SELECT user_id FROM conversation_members "
            "WHERE conversation_id = %s ORDER BY position",
            (conv_id,),
        ).fetchall()
        member_ids = [int(r[0]) for r in member_rows]
        conversation = _CONVERSATION_BUILDERS[kind](conv_id, name, member_ids)
        conversation.created_at = datetime.fromisoformat(created_at_str)
        msg_rows = conn.execute(
            "SELECT author_id, text, created_at, seen, readers_json FROM messages "
            "WHERE conversation_id = %s ORDER BY position",
            (conv_id,),
        ).fetchall()
        for author_id, text, msg_created, seen_val, readers_json in msg_rows:
            readers = [int(uid) for uid in json.loads(str(readers_json))]
            conversation.messages.append(
                conversation.restore_message(
                    int(author_id),
                    str(text),
                    datetime.fromisoformat(str(msg_created)),
                    bool(seen_val),
                    readers,
                )
            )
        return conversation

    def get(self, conversation_id: int) -> Conversation | None:
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT id, kind, name, created_at FROM conversations WHERE id = %s",
                (conversation_id,),
            ).fetchone()
            return self._load(conn, row) if row else None

    def for_user(self, user_id: int) -> list[Conversation]:
        with psycopg.connect(self._dsn) as conn:
            rows = conn.execute(
                "SELECT c.id, c.kind, c.name, c.created_at FROM conversations c "
                "JOIN conversation_members m ON m.conversation_id = c.id "
                "WHERE m.user_id = %s ORDER BY c.id",
                (user_id,),
            ).fetchall()
            return [self._load(conn, row) for row in rows]