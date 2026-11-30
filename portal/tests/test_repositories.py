"""Contract test: οι ίδιοι έλεγχοι για κάθε υλοποίηση του PostRepository (LSP)."""
from pathlib import Path

import pytest

from collab.domain import Post
from collab.repositories import InMemoryPostRepository, PostRepository, SqlitePostRepository

TEXT = "Ψάχνω συμφοιτητές για την εργασία."


@pytest.fixture(params=["memory", "sqlite"])
def posts(request: pytest.FixtureRequest, tmp_path: Path) -> PostRepository:
    if request.param == "memory":
        return InMemoryPostRepository()
    return SqlitePostRepository(str(tmp_path / "posts.db"))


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


def test_sqlite_keeps_posts_between_connections(tmp_path: Path) -> None:
    path = str(tmp_path / "posts.db")
    saved = SqlitePostRepository(path).add(Post(0, 1, "hobby/arts", "Τίτλος", TEXT))
    assert SqlitePostRepository(path).get(saved.id) == saved
