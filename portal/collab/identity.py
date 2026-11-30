"""Εξωτερικοί πάροχοι ταυτότητας: Adapter.

Κάθε πάροχος επιστρέφει τα στοιχεία του χρήστη με δικά του ονόματα πεδίων.
Η εφαρμογή γνωρίζει μόνο τη διεπαφή-στόχο IdentityProvider.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .domain import Forbidden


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
