"""Εξωτερικοί πάροχοι ταυτότητας: Adapter.

Κάθε πάροχος επιστρέφει τα στοιχεία του χρήστη με δικά του ονόματα πεδίων.
Η εφαρμογή γνωρίζει μόνο τη διεπαφή-στόχο IdentityProvider.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .domain import AuthError, Forbidden


@dataclass(frozen=True)
class ExternalIdentity:
    provider: str
    subject: str               # το αναγνωριστικό του χρήστη στον πάροχο
    email: str
    name: str


class IdentityProvider(Protocol):
    """Target: αυτό που χρειάζεται η AuthService."""

    def identify(self, token: str) -> ExternalIdentity: ...


class GitHubClient(Protocol):
    """Adaptee: GET https://api.github.com/user -> {"id", "login", "name", "email"}."""

    def get_user(self, token: str) -> dict[str, Any]: ...


class GoogleClient(Protocol):
    """Adaptee: OpenID Connect UserInfo -> {"sub", "email", "email_verified", "name"}."""

    def userinfo(self, token: str) -> dict[str, Any]: ...


class OAuthTokenExchanger(Protocol):
    """Ανταλλάσσει authorization code (OAuth 2.0) με access token."""

    def exchange(self, code: str, redirect_uri: str) -> str: ...


class GitHubAdapter:
    def __init__(self, client: GitHubClient) -> None:
        self._client = client

    def identify(self, token: str) -> ExternalIdentity:
        raw = self._client.get_user(token)
        if not raw.get("email"):               # στο GitHub το email μπορεί να είναι κρυφό
            raise Forbidden("ο λογαριασμός GitHub δεν δίνει email")
        return ExternalIdentity("github", str(raw["id"]), raw["email"],
                                raw.get("name") or raw["login"])


class GoogleAdapter:
    def __init__(self, client: GoogleClient) -> None:
        self._client = client

    def identify(self, token: str) -> ExternalIdentity:
        raw = self._client.userinfo(token)
        if not raw.get("email_verified"):
            raise Forbidden("το email του λογαριασμού Google δεν είναι επιβεβαιωμένο")
        return ExternalIdentity("google", raw["sub"], raw["email"],
                                raw.get("name") or raw["email"])


class HttpGitHubClient:
    """Πραγματικός HTTP client για το GitHub API (ικανοποιεί το GitHubClient)."""

    def __init__(self, timeout: float = 10.0) -> None:
        self._timeout = timeout

    def _get_json(self, url: str, token: str) -> Any:
        req = Request(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "collab-portal",
            },
        )
        try:
            with urlopen(req, timeout=self._timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (HTTPError, URLError, ValueError) as exc:
            raise AuthError("αποτυχία επικοινωνίας με το GitHub") from exc

    def get_user(self, token: str) -> dict[str, Any]:
        raw = self._get_json("https://api.github.com/user", token)
        if not isinstance(raw, dict):
            raise AuthError("μη έγκυρη απάντηση από το GitHub")
        result: dict[str, Any] = dict(raw)
        if not result.get("email"):
            emails = self._get_json("https://api.github.com/user/emails", token)
            if isinstance(emails, list):
                primary = next(
                    (
                        e.get("email")
                        for e in emails
                        if isinstance(e, dict) and e.get("primary") and e.get("verified")
                    ),
                    None,
                )
                fallback = next(
                    (
                        e.get("email")
                        for e in emails
                        if isinstance(e, dict) and e.get("verified")
                    ),
                    None,
                )
                result["email"] = primary or fallback
        return result


class HttpGitHubOAuthExchanger:
    """Ανταλλάσσει το OAuth 2.0 authorization code του GitHub με access token."""

    def __init__(self, client_id: str, client_secret: str, timeout: float = 10.0) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._timeout = timeout

    def exchange(self, code: str, redirect_uri: str) -> str:
        body = urlencode({
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "code": code,
            "redirect_uri": redirect_uri,
        }).encode("utf-8")
        req = Request(
            "https://github.com/login/oauth/access_token",
            data=body,
            headers={"Accept": "application/json", "User-Agent": "collab-portal"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=self._timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (HTTPError, URLError, ValueError) as exc:
            raise AuthError("αποτυχία ανταλλαγής κωδικού GitHub OAuth") from exc
        token = data.get("access_token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            raise AuthError("το GitHub δεν επέστρεψε access token")
        return token