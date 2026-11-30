from collections.abc import Callable
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from collab.identity import GitHubAdapter, GoogleAdapter
from collab.settings import Settings
from collab.web import create_app


class FakeGitHub:
    """Στη θέση του πραγματικού GitHub: τα tests δεν βγαίνουν στο δίκτυο."""

    def get_user(self, token: str) -> dict[str, Any]:
        if token == "hidden":
            return {"id": 7, "login": "ghost", "name": None, "email": None}
        return {"id": 42, "login": "octocat", "name": None, "email": "Octo@Example.org"}


class FakeGoogle:
    def userinfo(self, token: str) -> dict[str, Any]:
        return {"sub": "1093", "email": "eleni@example.org", "name": "Ελένη",
                "email_verified": token != "unverified"}


@pytest.fixture
def app() -> Flask:
    settings = Settings(secret_key="test", per_page=2, home_posts=2, keepalive=0.05)
    return create_app(settings, {"github": GitHubAdapter(FakeGitHub()),
                                 "google": GoogleAdapter(FakeGoogle())})


@pytest.fixture
def signup(app: Flask) -> Callable[[str], FlaskClient]:
    """Κάθε χρήστης έχει δικό του client, άρα και δικό του cookie συνεδρίας."""
    def make(name: str) -> FlaskClient:
        client = app.test_client()
        r = client.post("/signup", json={"name": name, "email": f"{name}@example.org",
                                         "password": "correct horse"})
        assert r.status_code == 201, r.get_json()
        return client
    return make
