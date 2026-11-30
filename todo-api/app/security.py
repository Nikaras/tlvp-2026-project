"""Πρωτόκολλα και υλοποιήσεις ασφάλειας: PBKDF2 hashing και JWT (PyJWT)."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any, Protocol

import jwt

from .domain import AuthError


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...
    def verify(self, password: str, password_hash: str) -> bool: ...


class Pbkdf2PasswordHasher:
    """Ασφαλές password hashing με PBKDF2-HMAC-SHA256 (stdlib, χωρίς εξωτερικές εξαρτήσεις)."""

    def __init__(self, iterations: int = 200_000) -> None:
        self._iterations = iterations

    def hash(self, password: str) -> str:
        salt = secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), self._iterations
        ).hex()
        return f"pbkdf2_sha256${self._iterations}${salt}${digest}"

    def verify(self, password: str, password_hash: str) -> bool:
        parts = password_hash.split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return False
        try:
            iterations = int(parts[1])
        except ValueError:
            return False
        salt, expected = parts[2], parts[3]
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
        ).hex()
        return hmac.compare_digest(actual, expected)


@dataclass(frozen=True)
class TokenClaims:
    user_id: int
    jti: str
    exp: int


class TokenProvider(Protocol):
    def create_access_token(self, user_id: int) -> str: ...
    def decode_access_token(self, token: str) -> TokenClaims: ...


class JwtTokenProvider:
    """Έκδοση και επαλήθευση JWT με μοναδικό jti για υποστήριξη logout."""

    def __init__(
        self, secret_key: str, algorithm: str = "HS256", exp_minutes: int = 60
    ) -> None:
        self._secret_key = secret_key
        self._algorithm = algorithm
        self._exp_minutes = exp_minutes

    def create_access_token(self, user_id: int) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "sub": str(user_id),
            "jti": uuid.uuid4().hex,
            "iat": now,
            "exp": now + self._exp_minutes * 60,
        }
        return jwt.encode(payload, self._secret_key, algorithm=self._algorithm)

    def decode_access_token(self, token: str) -> TokenClaims:
        try:
            raw: dict[str, Any] = jwt.decode(
                token, self._secret_key, algorithms=[self._algorithm]
            )
            user_id = int(raw["sub"])
            jti = str(raw["jti"])
            exp = int(raw["exp"])
        except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
            raise AuthError("μη έγκυρο ή ληγμένο token") from exc
        if not jti:
            raise AuthError("μη έγκυρο token")
        return TokenClaims(user_id=user_id, jti=jti, exp=exp)