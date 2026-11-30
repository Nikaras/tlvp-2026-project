"""Δοκιμές των σελίδων HTML και της συμβατότητας με το JSON API."""
from __future__ import annotations

from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from collab.ui import flatten_categories, wants_html
from collab.web import create_app

HTML = {"Accept": "text/html"}
PASSWORD = "Str0ngPass!123"


# ---- Βοηθητικά ---------------------------------------------------------------

@pytest.fixture()
def app() -> Flask:
    application = create_app()
    application.config["TESTING"] = True
    return application


def register(app: Flask, name: str) -> FlaskClient:
    """Νέος client (δικό του cookie jar) με εγγεγραμμένο και συνδεδεμένο χρήστη."""
    client = app.test_client()
    response = client.post(
        "/signup",
        json={"name": name, "email": f"{name.lower()}@example.com", "password": PASSWORD},
    )
    assert response.status_code == 201, response.get_data(as_text=True)
    return client


def leaf_category(client: FlaskClient) -> str:
    leaves = [n for n in flatten_categories(client.get("/api/ui/categories").get_json())
              if n.is_leaf]
    assert leaves, "το tree_json() δεν περιέχει φύλλα"
    return leaves[0].value


def make_post(client: FlaskClient, title: str = "Ψάχνω παρέα για ποδηλασία") -> int:
    response = client.post("/posts", json={
        "category": leaf_category(client),
        "title": title,
        "content": "Θέλω να οργανώσουμε εκδρομές με ποδήλατο κάθε Κυριακή.",
    })
    assert response.status_code == 201, response.get_data(as_text=True)
    post_id: int = response.get_json()["id"]
    return post_id


# ---- Content negotiation -----------------------------------------------------

@pytest.mark.parametrize(("accept", "expected"), [
    ("text/html", True),
    ("text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", True),
    ("application/json", False),
    ("*/*", False),
    ("text/html;q=0.5,application/json", False),
])
def test_wants_html(app: Flask, accept: str, expected: bool) -> None:
    with app.test_request_context("/", headers={"Accept": accept}):
        assert wants_html() is expected


def test_wants_html_without_accept_header(app: Flask) -> None:
    with app.test_request_context("/"):
        assert wants_html() is False


# ---- Συμβατότητα JSON API (χωρίς Accept: text/html) --------------------------

def test_home_returns_json_by_default(app: Flask) -> None:
    response = app.test_client().get("/")
    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert isinstance(response.get_json(), dict)


def test_home_returns_json_for_explicit_json(app: Flask) -> None:
    response = app.test_client().get("/", headers={"Accept": "application/json"})
    assert response.mimetype == "application/json"


def test_post_returns_json_by_default(app: Flask) -> None:
    client = register(app, "Maria")
    post_id = make_post(client)
    response = app.test_client().get(f"/posts/{post_id}")
    assert response.mimetype == "application/json"
    body: dict[str, Any] = response.get_json()
    assert body["id"] == post_id
    assert body["author_name"] == "Maria"


def test_json_endpoints_still_require_login(app: Flask) -> None:
    client = app.test_client()
    for url in ("/conversations", "/contacts", "/me"):
        assert client.get(url).status_code == 401, url


def test_search_posts_json(app: Flask) -> None:
    client = register(app, "Maria")
    make_post(client)
    response = client.get("/posts")
    assert response.status_code == 200
    assert isinstance(response.get_json(), list)


def test_github_oauth_is_404_when_unconfigured(app: Flask) -> None:
    response = app.test_client().get("/auth/github")
    assert response.status_code == 404
    assert response.mimetype == "application/json"


# ---- Αρχική ------------------------------------------------------------------

def test_home_html_for_guest(app: Flask) -> None:
    response = app.test_client().get("/", headers=HTML)
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert response.mimetype == "text/html"
    assert "CollabField" in page
    for branch in ("hobby", "study", "team"):
        assert f"/branches/{branch}" in page
    assert 'href="/login"' in page and 'href="/signup"' in page
    assert "/messenger" not in page                     # μόνο για συνδεδεμένους


def test_home_html_shows_recent_post_and_escapes_html(app: Flask) -> None:
    client = register(app, "Maria")
    make_post(client, "<script>alert(1)</script> τίτλος")
    page = client.get("/", headers=HTML).get_data(as_text=True)
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page
    assert "post-card" in page


def test_home_html_for_logged_in_user_has_navbar_widgets(app: Flask) -> None:
    client = register(app, "Maria")
    page = client.get("/", headers=HTML).get_data(as_text=True)
    assert "Maria" in page
    assert 'id="nav-conv-badge"' in page
    assert 'id="nav-req-badge"' in page
    assert 'id="nav-contacts-list"' in page
    assert 'id="logout-btn"' in page
    assert "/messenger" in page
    assert 'id="chat-popups"' in page


# ---- Κλάδοι ------------------------------------------------------------------

@pytest.mark.parametrize("branch", ["hobby", "study", "team"])
def test_branch_pages_render(app: Flask, branch: str) -> None:
    response = app.test_client().get(f"/branches/{branch}")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'id="branch-page"' in page
    assert f'data-branch="{branch}"' in page
    assert 'id="search-form"' in page
    assert "Φόρτωση περισσότερων" in page
    assert "/login" in page                              # προτροπή σύνδεσης για επισκέπτες


def test_branch_page_shows_new_post_button_when_logged_in(app: Flask) -> None:
    client = register(app, "Maria")
    page = client.get("/branches/hobby").get_data(as_text=True)
    assert 'href="/posts/new"' in page
    assert "Νέο Post" in page


def test_unknown_branch_is_404(app: Flask) -> None:
    assert app.test_client().get("/branches/unknown").status_code == 404


# ---- Σελίδα post -------------------------------------------------------------

def test_post_html_for_guest_shows_login_prompt(app: Flask) -> None:
    post_id = make_post(register(app, "Maria"), "Ψάχνω παρέα για ποδηλασία")
    response = app.test_client().get(f"/posts/{post_id}", headers=HTML)
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert response.mimetype == "text/html"
    assert "Ψάχνω παρέα για ποδηλασία" in page
    assert "Maria" in page
    assert "συνδεθείτε" in page
    assert 'id="contact-form"' not in page


def test_post_html_for_owner_hides_contact_form(app: Flask) -> None:
    owner = register(app, "Maria")
    post_id = make_post(owner)
    page = owner.get(f"/posts/{post_id}", headers=HTML).get_data(as_text=True)
    assert 'id="contact-form"' not in page
    assert "δικό σας" in page


def test_post_html_contact_flow(app: Flask) -> None:
    post_id = make_post(register(app, "Maria"))
    visitor = register(app, "Nikos")

    before = visitor.get(f"/posts/{post_id}", headers=HTML).get_data(as_text=True)
    assert 'id="contact-form"' in before
    assert "Έχετε ήδη επικοινωνήσει με τον συντάκτη" not in before

    sent = visitor.post(f"/posts/{post_id}/contact", json={"text": "Γεια σας, ενδιαφέρομαι!"})
    assert sent.status_code == 201
    conversation_id: int = sent.get_json()["id"]

    after = visitor.get(f"/posts/{post_id}", headers=HTML).get_data(as_text=True)
    assert "Έχετε ήδη επικοινωνήσει με τον συντάκτη" in after
    assert f'data-open-chat="{conversation_id}"' in after
    assert 'id="contact-form"' not in after


def test_post_html_unknown_post_is_404(app: Flask) -> None:
    assert app.test_client().get("/posts/99999", headers=HTML).status_code == 404


# ---- Νέο post ----------------------------------------------------------------

def test_new_post_redirects_guest_to_home(app: Flask) -> None:
    response = app.test_client().get("/posts/new")
    assert response.status_code == 302
    assert response.headers["Location"] in ("/", "http://localhost/")


def test_new_post_form_lists_only_leaf_categories(app: Flask) -> None:
    client = register(app, "Maria")
    response = client.get("/posts/new")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'id="new-post-form"' in page
    assert 'minlength="5"' in page and 'maxlength="255"' in page
    assert 'minlength="20"' in page and 'maxlength="1000"' in page
    nodes = flatten_categories(client.get("/api/ui/categories").get_json())
    leaves = [n for n in nodes if n.is_leaf]
    inner = [n for n in nodes if not n.is_leaf]
    assert leaves
    for leaf in leaves:
        assert f'value="{leaf.value}"' in page
    for node in inner:
        assert f'<option value="{node.value}"' not in page


def test_create_post_validation_error_is_422_json(app: Flask) -> None:
    client = register(app, "Maria")
    response = client.post("/posts", json={
        "category": leaf_category(client), "title": "abc", "content": "μικρό"})
    assert response.status_code == 422
    assert "error" in response.get_json()


# ---- Σύνδεση / Εγγραφή -------------------------------------------------------

def test_login_page_with_disabled_github_button(app: Flask) -> None:
    response = app.test_client().get("/login")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'data-auth="/login"' in page
    assert "Σύνδεση με GitHub" in page
    assert "disabled" in page


def test_signup_page_renders(app: Flask) -> None:
    response = app.test_client().get("/signup")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'data-auth="/signup"' in page
    assert 'name="password"' in page


def test_auth_pages_redirect_logged_in_user(app: Flask) -> None:
    client = register(app, "Maria")
    assert client.get("/login").status_code == 302
    assert client.get("/signup").status_code == 302


def test_login_json_errors_for_inline_display(app: Flask) -> None:
    client = app.test_client()
    bad = client.post("/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert bad.status_code == 401
    assert "error" in bad.get_json()
    assert client.post("/login", json={"email": "x@example.com"}).status_code == 422


def test_logout_returns_to_guest_state(app: Flask) -> None:
    client = register(app, "Maria")
    assert client.post("/logout").status_code == 204
    assert client.get("/messenger").status_code == 302


# ---- Messenger ---------------------------------------------------------------

def test_messenger_redirects_guest_to_login(app: Flask) -> None:
    response = app.test_client().get("/messenger")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_messenger_renders_for_logged_in_user(app: Flask) -> None:
    response = register(app, "Maria").get("/messenger")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert 'id="messenger"' in page
    assert 'id="conv-list"' in page
    assert "Επιλέξτε μια συνομιλία" in page


# ---- Βοηθητικά endpoints του UI ----------------------------------------------

def test_ui_state_requires_login(app: Flask) -> None:
    assert app.test_client().get("/api/ui/state").status_code == 401
    assert app.test_client().get("/api/ui/activity").status_code == 401


def test_ui_state_and_activity_after_contact(app: Flask) -> None:
    owner = register(app, "Maria")
    post_id = make_post(owner)
    visitor = register(app, "Nikos")
    visitor.post(f"/posts/{post_id}/contact", json={"text": "Γεια σας!"})

    state: dict[str, Any] = owner.get("/api/ui/state").get_json()
    assert state["unread_conversations"] == 1
    assert state["pending_requests_count"] == 0
    assert len(state["conversations"]) == 1
    conversation_id: int = state["conversations"][0]["id"]

    activity: dict[str, str] = owner.get("/api/ui/activity").get_json()
    assert activity[str(conversation_id)] != ""

    opened = owner.get(f"/api/ui/conversations/{conversation_id}").get_json()
    assert opened["messages"][0]["text"] == "Γεια σας!"
    assert owner.get("/api/ui/state").get_json()["unread_conversations"] == 0


# ---- Στατικά αρχεία ----------------------------------------------------------

@pytest.mark.parametrize("path", ["/static/app.js", "/static/style.css"])
def test_static_assets_are_served(app: Flask, path: str) -> None:
    response = app.test_client().get(path)
    assert response.status_code == 200
    response.close()


# ---- Επίπεδη αναπαράσταση κατηγοριών -----------------------------------------

def test_flatten_categories_nested_dict_shape() -> None:
    tree: dict[str, Any] = {"hobby": {"Μουσική": {"Κιθάρα": {}, "Πιάνο": {}}, "Αθλητισμός": {}}}
    nodes = flatten_categories(tree)
    assert [n.value for n in nodes] == ["hobby", "Μουσική", "Κιθάρα", "Πιάνο", "Αθλητισμός"]
    assert [n.is_leaf for n in nodes] == [False, False, True, True, True]
    assert [n.depth for n in nodes] == [0, 1, 2, 2, 1]


def test_flatten_categories_list_of_objects_shape() -> None:
    tree = [{"id": "study", "label": "Σπουδές", "children": [
        {"id": "study/math", "label": "Μαθηματικά"}]}]
    nodes = flatten_categories(tree)
    assert [(n.value, n.label, n.is_leaf) for n in nodes] == [
        ("study", "Σπουδές", False), ("study/math", "Μαθηματικά", True)]
