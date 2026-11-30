"""Ρυθμίσεις εφαρμογής από μεταβλητές περιβάλλοντος (@cache + DI αντί για Singleton)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import cache


@dataclass(frozen=True)
class Settings:
    secret_key: str = "dev-todo-secret-key-change-in-production-32bytes"
    database: str = ""
    jwt_algorithm: str = "HS256"
    jwt_exp_minutes: int = 60


@cache
def get_settings() -> Settings:
    return Settings(
        secret_key=os.environ.get(
            "TODO_SECRET", "dev-todo-secret-key-change-in-production-32bytes"
        ),
        database=os.environ.get("TODO_DB") or os.environ.get("DATABASE_URL", ""),
        jwt_algorithm=os.environ.get("TODO_JWT_ALG", "HS256"),
        jwt_exp_minutes=int(os.environ.get("TODO_JWT_EXP_MINUTES", "60")),
    )