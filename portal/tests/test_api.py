"""Έλεγχοι από άκρη σε άκρη, μέσω HTTP, με τον test client του Flask."""
from collections.abc import Callable
from pathlib import Path

from flask import Flask
from flask.testing import FlaskClient

from collab.settings import Settings
from collab.web import create_app

Signup = Callable[[str], FlaskClient]
TEXT = "Ψάχνω συμφοιτητές για την εργασία."


def new_post(client: FlaskClient, title: str, category: str = "study/mathematics") -> int:
    r = client.post("/posts", json={"title": title, "content": TEXT, "category": category})
    assert r.status_code == 201, r.get_json()
    return int(r.get_json()["id"])


def test_signup_login_logout(app: Flask, signup: Signup) -> None:
    anna = signup("anna")
    assert anna.get("/me").get_json() == {"id": 1, "name": "anna", "email": "anna@example.org"}
    assert anna.post("/logout").status_code == 204
    assert anna.get("/me").status_code == 401
    bad = {"email": "anna@example.org", "password": "wrong password"}
    assert anna.post("/login", json=bad).status_code == 401
    good = {"email": "ANNA@example.org", "password": "correct horse"}
    assert anna.post("/login", json=good).status_code == 200
    assert anna.get("/me").status_code == 200


def test_signup_rules(app: Flask, signup: Signup) -> None:
    signup("anna")
    client = app.test_client()
    for payload in [{"name": "anna", "email": "anna@example.org", "password": "correct horse"},
                    {"name": "b", "email": "b@example.org", "password": "short"},
                    {"name": "b", "email": "not-an-email", "password": "correct horse"},
                    {"name": "b", "email": "b@example.org"},
                    {"name": "b", "email": "b@example.org", "password": 12345678}]:
        assert client.post("/signup", json=payload).status_code == 422, payload
    assert client.post("/signup", data="not json").status_code == 422


def test_external_login_through_adapters(app: Flask) -> None:
    client = app.test_client()
    r = client.post("/login/github", json={"token": "t"})
    assert r.status_code == 200 and r.get_json()["email"] == "octo@example.org"
    again = app.test_client().post("/login/github", json={"token": "t"})
    assert again.get_json()["id"] == r.get_json()["id"]          # ίδιος χρήστης, όχι δεύτερος
    assert client.post("/login/google", json={"token": "t"}).get_json()["name"] == "Ελένη"
    assert client.post("/login/google", json={"token": "unverified"}).status_code == 403
    assert client.post("/login/facebook", json={"token": "t"}).status_code == 404
    # λογαριασμός χωρίς κωδικό δεν συνδέεται με κωδικό
    no_password = {"email": "octo@example.org", "password": ""}
    assert client.post("/login", json=no_password).status_code == 401


def test_posts_create_validate_search_paginate(app: Flask, signup: Signup) -> None:
    guest, anna = app.test_client(), signup("anna")
    post = {"title": "Γραμμική Άλγεβρα", "content": TEXT, "category": "study/mathematics"}
    assert guest.post("/posts", json=post).status_code == 401
    assert anna.post("/posts", json={**post, "title": "abcd"}).status_code == 422
    assert anna.post("/posts", json={**post, "content": "σύντομο"}).status_code == 422
    assert anna.post("/posts", json={**post, "category": "study"}).status_code == 422
    created = anna.post("/posts", json=post)
    assert created.status_code == 201 and created.headers["Location"] == "/posts/1"
    new_post(anna, "Ομάδα Python", "study/computing/programming")
    new_post(anna, "Ομάδα ζωγραφικής", "hobby/arts")
    new_post(anna, "Ανάλυση ΙΙ")

    def titles(query: str) -> list[str]:
        return [p["title"] for p in guest.get(f"/posts?{query}").get_json()]

    assert titles("category=study") == ["Ανάλυση ΙΙ", "Ομάδα Python"]        # per_page=2
    assert titles("category=study&page=2") == ["Γραμμική Άλγεβρα"]
    assert titles("category=study&page=3") == []
    assert titles("category=study/computing") == ["Ομάδα Python"]
    assert titles("q=ομάδα") == ["Ομάδα ζωγραφικής", "Ομάδα Python"]
    assert titles("category=hobby&q=ΟΜΆΔΑ") == ["Ομάδα ζωγραφικής"]
    assert guest.get("/posts?category=nope").status_code == 404
    assert guest.get("/posts/1").get_json()["title"] == "Γραμμική Άλγεβρα"
    assert guest.get("/posts/99").status_code == 404

    home = guest.get("/").get_json()
    assert [p["title"] for p in home["study"]] == ["Ανάλυση ΙΙ", "Ομάδα Python"]   # home_posts=2
    assert len(home["hobby"]) == 1 and home["team"] == []
    stats = guest.get("/stats").get_json()
    assert (stats["study"], stats["study/computing"], stats["hobby"], stats["all"]) == (3, 1, 1, 4)
    outline = guest.get("/categories").get_data(as_text=True).splitlines()
    assert outline[:2] == ["hobby/", "  arts"] and "    programming" in outline


def test_private_conversation_from_post(app: Flask, signup: Signup) -> None:
    anna, babis = signup("anna"), signup("babis")
    post_id = new_post(anna, "Γραμμική Άλγεβρα")
    assert anna.post(f"/posts/{post_id}/contact", json={"text": "εγώ"}).status_code == 422
    first = babis.post(f"/posts/{post_id}/contact", json={"text": "Γεια, ενδιαφέρομαι"})
    assert first.status_code == 201 and first.get_json()["members"] == [2, 1]
    again = babis.post(f"/posts/{post_id}/contact", json={"text": "Είσαι εκεί;"})
    assert again.get_json()["id"] == first.get_json()["id"]       # μία συνομιλία ανά ζεύγος

    assert anna.get("/conversations").get_json() == [
        {"id": 1, "title": "Ιδιωτική συνομιλία", "unseen": 2}]
    assert [n["text"] for n in anna.get("/notifications").get_json()] == [
        "Γεια, ενδιαφέρομαι", "Είσαι εκεί;"]
    assert anna.get("/notifications").get_json() == []            # διαβάστηκαν
    opened = anna.get("/conversations/1").get_json()
    assert opened["unseen"] == 0 and len(opened["messages"]) == 2
    assert anna.get("/conversations").get_json()[0]["unseen"] == 0

    assert anna.post("/conversations/1/messages", json={"text": "Ναι!"}).status_code == 201
    assert babis.get("/conversations").get_json()[0]["unseen"] == 1
    carol = signup("carol")
    assert carol.get("/conversations/1").status_code == 403
    assert carol.post("/conversations/1/messages", json={"text": "γεια"}).status_code == 403
    assert carol.post("/conversations/9/messages", json={"text": "γεια"}).status_code == 404
    assert anna.post("/conversations/1/messages", json={"text": "  "}).status_code == 422


def test_contacts_request_accept_remove(app: Flask, signup: Signup) -> None:
    anna, babis = signup("anna"), signup("babis")
    assert anna.post("/contacts", json={"user_id": 1}).status_code == 422
    assert anna.post("/contacts", json={"user_id": 99}).status_code == 404
    assert anna.post("/contacts", json={"user_id": "2"}).status_code == 422
    assert anna.post("/contacts", json={"user_id": True}).status_code == 422
    assert anna.post("/contacts", json={"user_id": 2}).status_code == 201
    assert babis.post("/contacts", json={"user_id": 1}).status_code == 422   # ένα ανά ζεύγος
    assert babis.get("/notifications").get_json() == [{"kind": "contact_request", "from": 1}]
    assert babis.get("/contacts").get_json() == [
        {"user_id": 1, "accepted": False, "requested_by_me": False}]
    assert anna.put("/contacts/2").status_code == 403           # δέχεται μόνο ο παραλήπτης
    assert babis.put("/contacts/1").get_json()["accepted"] is True
    assert anna.get("/notifications").get_json() == [{"kind": "contact_accepted", "from": 2}]
    assert anna.delete("/contacts/2").status_code == 204
    assert anna.get("/contacts").get_json() == [] and babis.get("/contacts").get_json() == []
    assert anna.delete("/contacts/2").status_code == 404

    carol = signup("carol")                                     # απόρριψη: ειδοποιείται ο αιτών
    carol.post("/contacts", json={"user_id": 1})
    assert anna.get("/notifications").get_json() == [{"kind": "contact_request", "from": 3}]
    assert anna.delete("/contacts/3").status_code == 204
    assert carol.get("/notifications").get_json() == [{"kind": "contact_declined", "from": 1}]
    carol.post("/contacts", json={"user_id": 2})                # ανάκληση από τον αιτούντα:
    assert carol.delete("/contacts/2").status_code == 204       # καμία ειδοποίηση απόρριψης
    assert [n["kind"] for n in babis.get("/notifications").get_json()] == ["contact_request"]
    assert carol.get("/notifications").get_json() == []


def test_group_conversation_and_ordering(app: Flask, signup: Signup) -> None:
    anna, babis, carol, dimos = (signup(n) for n in ("anna", "babis", "carol", "dimos"))
    babis.post(f"/posts/{new_post(anna, 'Γραμμική Άλγεβρα')}/contact", json={"text": "Γεια"})
    add_carol = {"user_id": 3}
    assert anna.post("/conversations/1/members", json=add_carol).status_code == 403  # όχι επαφή
    anna.post("/contacts", json=add_carol)
    assert anna.post("/conversations/1/members", json=add_carol).status_code == 403  # εκκρεμεί
    carol.put("/contacts/1")
    group = anna.post("/conversations/1/members", json=add_carol)
    assert group.status_code == 201
    assert group.get_json()["id"] == 2 and group.get_json()["members"] == [2, 1, 3]
    assert group.get_json()["title"] == "Ομάδα 2"
    assert len(anna.get("/conversations/1").get_json()["members"]) == 2   # η ιδιωτική έμεινε

    assert anna.post("/conversations/2/members", json=add_carol).status_code == 422  # ήδη μέλος
    assert anna.post("/conversations/1/members", json={"user_id": 2}).status_code == 422
    assert dimos.post("/conversations/2/members", json=add_carol).status_code == 403  # όχι μέλος
    anna.post("/contacts", json={"user_id": 4})
    dimos.put("/contacts/1")
    bigger = anna.post("/conversations/2/members", json={"user_id": 4})
    assert bigger.get_json()["id"] == 2 and bigger.get_json()["members"] == [2, 1, 3, 4]

    carol.post("/conversations/2/messages", json={"text": "Καλησπέρα σε όλους"})
    for client in (anna, babis, dimos):                          # όλοι εκτός από την αποστολέα
        kinds = [n for n in client.get("/notifications").get_json() if n.get("from") == 3
                 and n["kind"] == "message"]
        assert [n["text"] for n in kinds] == ["Καλησπέρα σε όλους"]
    assert babis.get("/conversations").get_json()[0] == {"id": 2, "title": "Ομάδα 2", "unseen": 3}
    assert babis.get("/conversations/2").get_json()["unseen"] == 0
    assert dimos.get("/conversations").get_json() == [{"id": 2, "title": "Ομάδα 2", "unseen": 3}]

    babis.post("/conversations/1/messages", json={"text": "Πίσω στα ιδιωτικά"})
    assert [c["id"] for c in anna.get("/conversations").get_json()] == [1, 2]   # πρόσφατη πρώτη


def test_server_sent_events_push(app: Flask, signup: Signup) -> None:
    anna, babis = signup("anna"), signup("babis")
    post_id = new_post(anna, "Γραμμική Άλγεβρα")
    assert app.test_client().get("/notifications/stream").status_code == 401
    stream = anna.get("/notifications/stream", buffered=False)
    assert stream.mimetype == "text/event-stream"
    chunks = stream.iter_encoded()
    assert next(chunks) == b": connected\n\n"
    babis.post(f"/posts/{post_id}/contact", json={"text": "Γεια σου Άννα"})
    event = next(chunks).decode()
    assert event.startswith("event: message\ndata: ") and "Γεια σου Άννα" in event
    assert next(chunks) == b": keep-alive\n\n"                   # keepalive=0.05 στα tests
    stream.close()
    babis.post("/conversations/1/messages", json={"text": "δεύτερο"})    # η ουρά έκλεισε
    assert len(anna.get("/notifications").get_json()) == 2       # το Inbox τα έχει και τα δύο


def test_same_api_over_sqlite(tmp_path: Path) -> None:
    settings = Settings(secret_key="test", database=str(tmp_path / "collab.db"))
    client = create_app(settings).test_client()
    client.post("/signup", json={"name": "anna", "email": "a@example.org",
                                 "password": "correct horse"})
    new_post(client, "Γραμμική Άλγεβρα")
    restarted = create_app(settings).test_client()               # νέα εφαρμογή, ίδιο αρχείο
    assert [p["title"] for p in restarted.get("/posts?q=άλγεβρα").get_json()] == [
        "Γραμμική Άλγεβρα"]
