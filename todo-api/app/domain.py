"""Οντότητες πεδίου και επιχειρησιακοί κανόνες για το Todo REST API."""
from __future__ import annotations

from dataclasses import dataclass, field


class DomainError(Exception):
    """Βασικό σφάλμα πεδίου."""


class ValidationError(DomainError):
    """Μη έγκυρα δεδομένα εισόδου (HTTP 422)."""


class AuthError(DomainError):
    """Αποτυχία αυθεντικοποίησης ή μη έγκυρο token (HTTP 401)."""


class Forbidden(DomainError):
    """Απαγόρευση πρόσβασης σε πόρο άλλου χρήστη (HTTP 403)."""


class NotFound(DomainError):
    """Ο πόρος δεν βρέθηκε (HTTP 404)."""


class ConflictError(DomainError):
    """Σύγκρουση μοναδικότητας, π.χ. email που υπάρχει ήδη (HTTP 409)."""


@dataclass
class User:
    id: int
    name: str
    email: str
    password_hash: str

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.email = self.email.strip().lower()
        if not self.name:
            raise ValidationError("το όνομα είναι υποχρεωτικό")
        local, sep, domain = self.email.partition("@")
        if not sep or not local or "." not in domain:
            raise ValidationError("μη έγκυρη διεύθυνση email")
        if not self.password_hash:
            raise ValidationError("λείπει το hash κωδικού")


@dataclass
class TodoItem:
    id: int
    todo_id: int
    name: str
    done: bool = False

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if not 1 <= len(self.name) <= 255:
            raise ValidationError("το όνομα του item πρέπει να έχει 1 έως 255 χαρακτήρες")


@dataclass
class Todo:
    id: int
    title: str
    created_by: int
    items: list[TodoItem] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.title = self.title.strip()
        if not 1 <= len(self.title) <= 255:
            raise ValidationError("ο τίτλος του todo πρέπει να έχει 1 έως 255 χαρακτήρες")

    def ensure_owner(self, user_id: int) -> None:
        if self.created_by != user_id:
            raise Forbidden("δεν έχετε δικαίωμα πρόσβασης σε αυτό το todo")