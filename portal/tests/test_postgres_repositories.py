"""Contract tests των 4 PostgreSQL repositories του portal (εκτελούνται με TEST_PORTAL_PG_URL)."""
from __future__ import annotations

import os

import psycopg
import pytest

from collab.domain import Contact, GroupConversation, Post, PrivateConversation, User
from collab.postgres_repositories import (
    PostgresContactRepository,
    PostgresConversationRepository,
    PostgresPostRepository,
    PostgresUserRepository,
)

TEXT = "Αυτό είναι ένα έγκυρο περιεχόμενο post με πάνω από είκοσι χαρακτήρες."


def _dsn() -> str:
    dsn = os.environ.get("TEST_PORTAL_PG_URL", "")
    if not dsn:
        pytest.skip("ορίστε TEST_PORTAL_PG_URL για δοκιμή PostgreSQL repositories")
    return dsn


def _reset_schema(dsn: str) -> None:
    with psycopg.connect(dsn) as conn:
        for table in ("messages", "conversation_members", "conversations", "contacts", "posts", "users"):
            conn.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
        conn.execute("DROP SEQUENCE IF EXISTS conversation_id_seq")


def test_postgres_users_posts_contacts_and_polymorphic_conversations() -> None:
    dsn = _dsn()
    _reset_schema(dsn)

    # 1. Users
    users = PostgresUserRepository(dsn)
    u1 = users.add(User(0, "Άννα", "Anna@Example.com", "hash1"))
    u2 = users.add(User(0, "Νίκος", "nikos@example.com", "hash2"))
    assert (u1.id, u2.id) == (1, 2)
    assert users.get(u1.id) == u1
    assert users.by_email("ANNA@example.com") == u1
    assert users.get(999) is None

    # 2. Posts (φίλτρο, ελληνική case-insensitive αναζήτηση, count_by_category)
    posts = PostgresPostRepository(dsn)
    p1 = posts.add(Post(0, u1.id, "study/mathematics", "Γραμμική Άλγεβρα", TEXT))
    p2 = posts.add(Post(0, u2.id, "hobby/arts", "Ομάδα ζωγραφικής", TEXT))
    assert (p1.id, p2.id) == (1, 2)
    assert posts.get(p1.id) == p1
    assert posts.search(["study/mathematics"], "άλγεβρα", limit=10, offset=0) == [p1]
    assert posts.search(["study/mathematics", "hobby/arts"], "", limit=1, offset=0) == [p2]
    assert posts.count_by_category() == {"study/mathematics": 1, "hobby/arts": 1}

    # 3. Contacts (μοναδικότητα ζεύγους προς οποιαδήποτε κατεύθυνση)
    contacts = PostgresContactRepository(dsn)
    c = Contact(u1.id, u2.id, accepted=False)
    contacts.save(c)
    assert contacts.between(u2.id, u1.id) == c
    contacts.save(Contact(u1.id, u2.id, accepted=True))
    assert contacts.between(u1.id, u2.id) == Contact(u1.id, u2.id, accepted=True)
    assert len(contacts.for_user(u2.id)) == 1
    contacts.remove(c)
    assert contacts.between(u1.id, u2.id) is None

    # 4. Conversations (πολυμορφική αποθήκευση/ανάκτηση ιδιωτικής & ομαδικής)
    convs = PostgresConversationRepository(dsn)
    priv = PrivateConversation(convs.next_id(), u1.id, u2.id)
    priv.post(u1.id, "Γεια σου Νίκο!")
    convs.save(priv)

    loaded_priv = convs.get(priv.id)
    assert loaded_priv is not None
    assert loaded_priv.kind == "private"
    assert loaded_priv.unseen_count(u2.id) == 1
    loaded_priv.mark_seen(u2.id)
    convs.save(loaded_priv)
    reloaded_priv = convs.get(priv.id)
    assert reloaded_priv is not None and reloaded_priv.unseen_count(u2.id) == 0

    grp = GroupConversation(convs.next_id(), "Ομάδα ΤΛΒΠ", [u1.id, u2.id, 3])
    grp.post(u1.id, "Καλώς ήρθατε!")
    grp.mark_seen(u2.id)
    convs.save(grp)

    loaded_grp = convs.get(grp.id)
    assert loaded_grp is not None
    assert loaded_grp.kind == "group"
    assert loaded_grp.title == "Ομάδα ΤΛΒΠ"
    assert loaded_grp.unseen_count(u2.id) == 0
    assert loaded_grp.unseen_count(3) == 1
    assert [x.id for x in convs.for_user(u1.id)] == [priv.id, grp.id]