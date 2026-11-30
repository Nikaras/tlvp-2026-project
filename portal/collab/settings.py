"""Ρυθμίσεις: ένα αντικείμενο για όλη την εφαρμογή, χωρίς κλασικό Singleton.

Η @cache εγγυάται ότι οι ρυθμίσεις διαβάζονται μία φορά. Όποιος τις χρειάζεται
τις παίρνει ως όρισμα (έγχυση εξάρτησης), άρα στα tests δίνουμε άλλες.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import cache


@dataclass(frozen=True)
class Settings:
    secret_key: str = "dev-only-change-me"
    database: str = ""         # κενό = στη μνήμη, SQLite αρχείο ή PostgreSQL DSN
    per_page: int = 10
    home_posts: int = 8
    keepalive: float = 15.0    # δευτερόλεπτα ανάμεσα στα keep-alive του SSE
    github_client_id: str = ""
    github_client_secret: str = ""


@cache
def get_settings() -> Settings:
    return Settings(
        secret_key=os.environ.get("COLLAB_SECRET", Settings.secret_key),
        database=os.environ.get("COLLAB_DB") or os.environ.get("DATABASE_URL", ""),
        github_client_id=os.environ.get("GITHUB_CLIENT_ID", ""),
        github_client_secret=os.environ.get("GITHUB_CLIENT_SECRET", ""),
    )