from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from conftest import FakeGitHub, FakeGoogle

from collab.domain import Forbidden
from collab.identity import (
    ExternalIdentity,
    GitHubAdapter,
    GoogleAdapter,
    HttpGitHubClient,
    IdentityProvider,
)
from collab.settings import Settings
from collab.web import create_app


class FakeExchanger:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def exchange(self, code: str, redirect_uri: str) -> str:
        self.calls.append((code, redirect_uri))
        return "gh-access-token"


def test_adapters_translate_each_provider_to_the_same_target() -> None:
    providers: list[IdentityProvider] = [GitHubAdapter(FakeGitHub()), GoogleAdapter(FakeGoogle())]
    assert [p.identify("token") for p in providers] == [
        ExternalIdentity("github", "42", "Octo@Example.org", "octocat"),   # name=None -> login
        ExternalIdentity("google", "1093", "eleni@example.org", "Ελένη")]


def test_adapters_refuse_identities_without_usable_email() -> None:
    with pytest.raises(Forbidden):
        GitHubAdapter(FakeGitHub()).identify("hidden")
    with pytest.raises(Forbidden):
        GoogleAdapter(FakeGoogle()).identify("unverified")


def test_http_github_client_falls_back_to_primary_verified_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = HttpGitHubClient()

    def fake_get_json(url: str, token: str) -> Any:
        if url.endswith("/user"):
            return {"id": 99, "login": "nikaras", "name": "Nikos", "email": None}
        return [
            {"email": "old@example.org", "primary": False, "verified": True},
            {"email": "main@example.org", "primary": True, "verified": True},
        ]

    monkeypatch.setattr(client, "_get_json", fake_get_json)
    identity = GitHubAdapter(client).identify("tok")
    assert identity == ExternalIdentity("github", "99", "main@example.org", "Nikos")


def test_github_oauth_web_flow_and_csrf_protection() -> None:
    exchanger = FakeExchanger()
    settings = Settings(
        secret_key="test",
        github_client_id="cid-123",
        github_client_secret="csec-456",
    )
    app = create_app(
        settings,
        providers={"github": GitHubAdapter(FakeGitHub())},
        github_exchanger=exchanger,
    )
    client = app.test_client()

    start = client.get("/auth/github")
    assert start.status_code == 302
    location = start.headers["Location"]
    assert location.startswith("https://github.com/login/oauth/authorize?")
    params = parse_qs(urlparse(location).query)
    assert params["client_id"] == ["cid-123"]
    state = params["state"][0]

    # Λάθος state -> 401
    bad = app.test_client().get(f"/auth/github/callback?code=abc&state={state}")
    assert bad.status_code == 401

    # Έγκυρο state -> σύνδεση και ανακατεύθυνση στο /
    done = client.get(f"/auth/github/callback?code=code-789&state={state}")
    assert done.status_code == 302 and done.headers["Location"] == "/"
    assert exchanger.calls[0][0] == "code-789"
    assert client.get("/me").get_json()["email"] == "octo@example.org"

    # Όταν δεν έχει ρυθμιστεί OAuth -> 404
    unconfigured = create_app(Settings(secret_key="test")).test_client()
    assert unconfigured.get("/auth/github").status_code == 404