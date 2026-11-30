"""Έλεγχοι για τα UI backend endpoints, TreeJsonVisitor και σελιδοποίηση ιστορικού."""
from collections.abc import Callable

from flask import Flask
from flask.testing import FlaskClient

Signup = Callable[[str], FlaskClient]
TEXT = "Ψάχνω συμφοιτητές για την εργασία."


def test_ui_categories_returns_tree_with_leaves(app: Flask) -> None:
    data = app.test_client().get("/api/ui/categories").get_json()
    assert [b["name"] for b in data] == ["hobby", "study", "team"]
    study = next(b for b in data if b["name"] == "study")
    assert [leaf["path"] for leaf in study["leaves"]] == [
        "study/mathematics",
        "study/computing/programming",
        "study/computing/databases",
    ]


def test_ui_post_includes_author_name_and_existing_conversation(
    app: Flask, signup: Signup
) -> None:
    anna, babis = signup("anna"), signup("babis")
    post_id = anna.post(
        "/posts",
        json={"title": "Ομάδα Python", "content": TEXT, "category": "study/computing/programming"},
    ).get_json()["id"]

    guest_view = app.test_client().get(f"/api/ui/posts/{post_id}").get_json()
    assert guest_view["author_name"] == "anna"
    assert guest_view["is_mine"] is False and guest_view["existing_conversation_id"] is None

    anna_view = anna.get(f"/api/ui/posts/{post_id}").get_json()
    assert anna_view["is_mine"] is True

    babis.post(f"/posts/{post_id}/contact", json={"text": "Γεια σου Άννα"})
    babis_view = babis.get(f"/api/ui/posts/{post_id}").get_json()
    assert babis_view["existing_conversation_id"] == 1


def test_ui_state_and_polymorphic_message_pagination(app: Flask, signup: Signup) -> None:
    anna, babis, carol = signup("anna"), signup("babis"), signup("carol")
    post_id = anna.post(
        "/posts",
        json={"title": "Γραμμική Άλγεβρα", "content": TEXT, "category": "study/mathematics"},
    ).get_json()["id"]

    # 12 μηνύματα σε ιδιωτική συνομιλία (page_size=10)
    babis.post(f"/posts/{post_id}/contact", json={"text": "Μήνυμα 1"})
    for i in range(2, 13):
        babis.post("/conversations/1/messages", json={"text": f"Μήνυμα {i}"})

    babis.post("/contacts", json={"user_id": 1})
    state = anna.get("/api/ui/state").get_json()
    assert state["unread_conversations"] == 1
    assert state["pending_requests_count"] == 1
    assert state["conversations"][0]["title"] == "babis"
    assert state["conversations"][0]["other_user_id"] == 2
    assert state["conversations"][0]["page_size"] == 10

    page1 = anna.get("/api/ui/conversations/1").get_json()
    assert len(page1["messages"]) == 10 and page1["has_more"] is True
    assert page1["messages"][0]["text"] == "Μήνυμα 3"
    assert page1["messages"][-1]["text"] == "Μήνυμα 12"
    assert page1["unseen"] == 0

    page2 = anna.get(f"/api/ui/conversations/1?before={page1['next_before']}").get_json()
    assert [m["text"] for m in page2["messages"]] == ["Μήνυμα 1", "Μήνυμα 2"]
    assert page2["has_more"] is False

    # 18 μηνύματα σε ομαδική συνομιλία (page_size=15)
    anna.post("/contacts", json={"user_id": 3})
    carol.put("/contacts/1")
    group_id = anna.post("/conversations/1/members", json={"user_id": 3}).get_json()["id"]
    for i in range(2, 19):
        anna.post(f"/conversations/{group_id}/messages", json={"text": f"Ομαδικό {i}"})

    g_page1 = carol.get(f"/api/ui/conversations/{group_id}").get_json()
    assert g_page1["page_size"] == 15 and g_page1["other_user_id"] is None
    assert len(g_page1["messages"]) == 15 and g_page1["has_more"] is True

    g_page2 = carol.get(
        f"/api/ui/conversations/{group_id}?before={g_page1['next_before']}"
    ).get_json()
    assert len(g_page2["messages"]) == 3 and g_page2["has_more"] is False