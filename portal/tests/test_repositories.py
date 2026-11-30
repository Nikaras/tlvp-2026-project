"""Contract tests: οι ίδιοι έλεγχοι για κάθε υλοποίηση των Repositories (LSP)."""
from pathlib import Path

import pytest

from collab.domain import Contact, Post, PrivateConversation, User
from collab.repositories import (
    ContactRepository,
    ConversationRepository,
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryPostRepository,
    InMemoryUserRepository,
    PostRepository,
    SqliteContactRepository,
    SqliteConversationRepository,
    SqlitePostRepository,
    SqliteUserRepository,
    UserRepository,
)

TEXT = "Ψάχνω συμφοιτητές για την εργασία."


@pytest.fixture(params=["memory", "sqlite"])
def posts(request: pytest.FixtureRequest, tmp_path: Path) -> PostRepository:
    if request.param == "memory":
        return InMemoryPostRepository()
    return SqlitePostRepository(str(tmp_path / "posts.db"))


@pytest.fixture(params=["memory", "sqlite"])
def users(request: pytest.FixtureRequest, tmp_path: Path) -> UserRepository:
    if request.param == "memory":
        return InMemoryUserRepository()
    return SqliteUserRepository(str(tmp_path / "users.db"))


@pytest.fixture(params=["memory", "sqlite"])
def contacts(request: pytest.FixtureRequest, tmp_path: Path) -> ContactRepository:
    if request.param == "memory":
        return InMemoryContactRepository()
    return SqliteContactRepository(str(tmp_path / "contacts.db"))


@pytest.fixture(params=["memory", "sqlite"])
def conversations(request: pytest.FixtureRequest, tmp_path: Path) -> ConversationRepository:
    if request.param == "memory":
        return InMemoryConversationRepository()
    return SqliteConversationRepository(str(tmp_path / "conversations.db"))


def test_add_assigns_ids_and_get_returns_equal_post(posts: PostRepository) -> None:
    first = posts.add(Post(0, 1, "study/mathematics", "Γραμμική Άλγεβρα", TEXT))
    second = posts.add(Post(0, 2, "hobby/arts", "Ομάδα ζωγραφικής", TEXT))
    assert (first.id, second.id) == (1, 2)
    assert posts.get(1) == first and posts.get(99) is None


def test_search_filters_by_category_and_text_newest_first(posts: PostRepository) -> None:
    for title, category in [("Γραμμική Άλγεβρα", "study/mathematics"),
                            ("Ομάδα Python", "study/computing/programming"),
                            ("Ομάδα ζωγραφικής", "hobby/arts"),
                            ("Ανάλυση ΙΙ", "study/mathematics")]:
        posts.add(Post(0, 1, category, title, TEXT))
    study = {"study/mathematics", "study/computing/programming"}
    assert [p.title for p in posts.search(study, "", 10, 0)] == [
        "Ανάλυση ΙΙ", "Ομάδα Python", "Γραμμική Άλγεβρα"]
    assert [p.title for p in posts.search(study, "ομάδα", 10, 0)] == ["Ομάδα Python"]
    assert [p.title for p in posts.search(study, "ΆΛΓΕΒΡΑ", 10, 0)] == ["Γραμμική Άλγεβρα"]
    assert len(posts.search(study | {"hobby/arts"}, "ΣΥΜΦΟΙΤΗΤΈΣ", 10, 0)) == 4   # στο περιεχόμενο
    assert posts.search(study, "100%", 10, 0) == []        # το % δεν είναι μπαλαντέρ
    assert posts.search(set(), "", 10, 0) == []


def test_search_pagination(posts: PostRepository) -> None:
    for i in range(1, 6):
        posts.add(Post(0, 1, "hobby/arts", f"Τίτλος {i}", TEXT))
    pages = [[p.id for p in posts.search({"hobby/arts"}, "", 2, offset)] for offset in (0, 2, 4, 6)]
    assert pages == [[5, 4], [3, 2], [1], []]


def test_count_by_category(posts: PostRepository) -> None:
    for category in ["hobby/arts", "hobby/arts", "team/startup"]:
        posts.add(Post(0, 1, category, "Τίτλος", TEXT))
    assert posts.count_by_category() == {"hobby/arts": 2, "team/startup": 1}


def test_user_repository_contract(users: UserRepository) -> None:
    anna = users.add(User(0, "Άννα", "Anna@Example.org", "hash1"))
    babis = users.add(User(0, "Μπάμπης", "babis@example.org", ""))
    assert (anna.id, babis.id) == (1, 2)
    assert users.get(1) == anna and users.get(99) is None
    assert users.by_email("  ANNA@example.org ") == anna
    assert users.by_email("missing@example.org") is None


def test_contact_repository_contract(contacts: ContactRepository) -> None:
    req = Contact(1, 2, accepted=False)
    contacts.save(req)
    assert contacts.between(1, 2) == req
    assert contacts.between(2, 1) == req
    assert contacts.for_user(1) == [req] and contacts.for_user(2) == [req]

    req.accepted = True
    contacts.save(req)
    found = contacts.between(2, 1)
    assert found is not None and found.accepted is True

    contacts.remove(req)
    assert contacts.between(1, 2) is None and contacts.for_user(1) == []
    contacts.remove(req)  # διπλή διαγραφή χωρίς σφάλμα


def test_conversation_repository_contract(conversations: ConversationRepository) -> None:
    private = PrivateConversation(conversations.next_id(), 1, 2)
    private.post(1, "Γεια σου")
    conversations.save(private)

    loaded = conversations.get(private.id)
    assert loaded is not None
    assert loaded.member_ids == [1, 2]
    assert loaded.is_between(2, 1)
    assert loaded.unseen_count(2) == 1

    loaded.mark_seen(2)
    conversations.save(loaded)
    reloaded = conversations.get(private.id)
    assert reloaded is not None and reloaded.unseen_count(2) == 0

    group = reloaded.extended_with(3, conversations.next_id)
    group.post(1, "Καλώς ήρθες στην ομάδα")
    group.mark_seen(2)
    conversations.save(group)

    for_carol = conversations.for_user(3)
    assert len(for_carol) == 1
    assert for_carol[0].id == group.id
    assert for_carol[0].member_ids == [1, 2, 3]
    assert for_carol[0].unseen_count(2) == 0 and for_carol[0].unseen_count(3) == 1
    assert conversations.get(999) is None


def test_sqlite_keeps_all_entities_between_connections(tmp_path: Path) -> None:
    path = str(tmp_path / "collab.db")
    saved_user = SqliteUserRepository(path).add(User(0, "Άννα", "anna@example.org", "h"))
    saved_post = SqlitePostRepository(path).add(Post(0, saved_user.id, "hobby/arts", "Τίτλος", TEXT))
    SqliteContactRepository(path).save(Contact(1, 2, accepted=True))

    conv_repo = SqliteConversationRepository(path)
    private = PrivateConversation(conv_repo.next_id(), 1, 2)
    private.post(1, "Μόνιμο μήνυμα")
    conv_repo.save(private)
    group = private.extended_with(3, conv_repo.next_id)
    group.post(2, "Ομαδικό μήνυμα")
    conv_repo.save(group)

    # Νέες συνδέσεις (προσομοίωση επανεκκίνησης)
    assert SqliteUserRepository(path).get(saved_user.id) == saved_user
    assert SqlitePostRepository(path).get(saved_post.id) == saved_post
    contact = SqliteContactRepository(path).between(2, 1)
    assert contact is not None and contact.accepted is True

    reopened = SqliteConversationRepository(path)
    assert reopened.next_id() == 3
    loaded_group = reopened.get(group.id)
    assert loaded_group is not None and loaded_group.member_ids == [1, 2, 3]
    assert [m.text for m in loaded_group.messages] == ["Ομαδικό μήνυμα"]