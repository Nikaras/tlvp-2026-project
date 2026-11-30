"""Οντότητες και κανόνες του πεδίου. Δεν εξαρτώνται από Flask ή από βάση δεδομένων."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone


class ValidationError(ValueError):
    """Τα δεδομένα παραβιάζουν κανόνα του πεδίου (HTTP 422)."""


class NotFound(LookupError):
    """Το αντικείμενο που ζητήθηκε δεν υπάρχει (HTTP 404)."""


class Forbidden(PermissionError):
    """Ο χρήστης δεν έχει δικαίωμα για την ενέργεια (HTTP 403)."""


class AuthError(Exception):
    """Λάθος στοιχεία ή μη συνδεδεμένος χρήστης (HTTP 401)."""


def now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class User:
    id: int                    # 0 = δεν έχει αποθηκευτεί ακόμη
    name: str
    email: str
    password_hash: str = ""    # κενό για λογαριασμούς εξωτερικού παρόχου

    def __post_init__(self) -> None:
        self.name, self.email = self.name.strip(), self.email.strip().lower()
        if not self.name or "@" not in self.email:
            raise ValidationError("απαιτούνται όνομα και έγκυρο email")


@dataclass
class Post:
    id: int
    author_id: int
    category: str              # διαδρομή φύλλου του δέντρου, π.χ. "hobby/arts"
    title: str
    content: str
    created_at: datetime = field(default_factory=now)

    def __post_init__(self) -> None:
        if not 5 <= len(self.title) <= 255:
            raise ValidationError("ο τίτλος πρέπει να έχει 5 έως 255 χαρακτήρες")
        if not 20 <= len(self.content) <= 1000:
            raise ValidationError("το περιεχόμενο πρέπει να έχει 20 έως 1000 χαρακτήρες")


@dataclass
class Contact:
    user_id: int               # αυτός που έστειλε το αίτημα
    contact_id: int            # αυτός που το δέχεται ή το απορρίπτει
    accepted: bool = False

    def other(self, user_id: int) -> int:
        return self.contact_id if user_id == self.user_id else self.user_id


# ---- Μηνύματα: τα «προϊόντα» του Factory Method ----

@dataclass
class Message(ABC):
    author_id: int
    text: str
    created_at: datetime = field(default_factory=now)

    @abstractmethod
    def seen_by(self, user_id: int) -> bool: ...

    @abstractmethod
    def mark_seen(self, user_id: int) -> None: ...

    @abstractmethod
    def persistence_state(self) -> tuple[bool, list[int]]:
        """Επιστρέφει (seen, sorted_readers) για αποθήκευση χωρίς έλεγχο τύπου."""


@dataclass
class PrivateMessage(Message):
    seen: bool = False         # ένας μόνο παραλήπτης: αρκεί μία σημαία

    def seen_by(self, user_id: int) -> bool:
        return self.seen or user_id == self.author_id

    def mark_seen(self, user_id: int) -> None:
        if user_id != self.author_id:
            self.seen = True

    def persistence_state(self) -> tuple[bool, list[int]]:
        return (self.seen, [])


@dataclass
class GroupMessage(Message):
    readers: set[int] = field(default_factory=set)   # πολλοί παραλήπτες: ποιοι το είδαν

    def seen_by(self, user_id: int) -> bool:
        return user_id == self.author_id or user_id in self.readers

    def mark_seen(self, user_id: int) -> None:
        self.readers.add(user_id)

    def persistence_state(self) -> tuple[bool, list[int]]:
        return (False, sorted(self.readers))


# ---- Συνομιλίες: οι «δημιουργοί» του Factory Method ----

class Conversation(ABC):
    """Κοινή διεπαφή ιδιωτικής και ομαδικής συνομιλίας.

    Η post() είναι ίδια για όλες τις συνομιλίες. Το είδος του μηνύματος το
    αποφασίζει η υποκλάση, στη _create_message() (Factory Method).
    """

    def __init__(self, id: int, member_ids: Iterable[int]) -> None:
        self.id = id
        self.member_ids = list(dict.fromkeys(member_ids))   # χωρίς διπλές εγγραφές
        self.messages: list[Message] = []
        self.created_at = now()

    @abstractmethod
    def _create_message(self, author_id: int, text: str) -> Message:
        """Factory Method."""

    @abstractmethod
    def restore_message(self, author_id: int, text: str, created_at: datetime,
                        seen: bool, readers: Iterable[int]) -> Message:
        """Factory Method για επαναφορά αποθηκευμένου μηνύματος."""

    @property
    @abstractmethod
    def kind(self) -> str:
        """Τύπος συνομιλίας για αποθήκευση ('private' ή 'group')."""

    @property
    @abstractmethod
    def title(self) -> str: ...

    @property
    @abstractmethod
    def page_size(self) -> int:
        """Πλήθος μηνυμάτων ανά φόρτωση ιστορικού (10 ιδιωτική, 15 ομαδική)."""

    @abstractmethod
    def other_member_id(self, viewer_id: int) -> int | None:
        """Ο συνομιλητής σε ιδιωτική συνομιλία, ή None σε ομαδική."""

    @abstractmethod
    def display_title(self, viewer_id: int, names: Mapping[int, str]) -> str:
        """Εμφανιζόμενος τίτλος συνομιλίας για τον συγκεκριμένο χρήστη."""

    @abstractmethod
    def is_between(self, a: int, b: int) -> bool:
        """Είναι η ιδιωτική συνομιλία των a και b;"""

    @abstractmethod
    def extended_with(self, user_id: int, new_id: Callable[[], int]) -> Conversation:
        """Η συνομιλία που προκύπτει όταν προστεθεί ο user_id."""

    def post(self, author_id: int, text: str) -> Message:
        if author_id not in self.member_ids:
            raise Forbidden("δεν είσαι μέλος της συνομιλίας")
        if not text.strip():
            raise ValidationError("το μήνυμα είναι κενό")
        message = self._create_message(author_id, text.strip())
        self.messages.append(message)
        return message

    def recipients(self, author_id: int) -> list[int]:
        return [m for m in self.member_ids if m != author_id]

    def unseen_count(self, user_id: int) -> int:
        return sum(not m.seen_by(user_id) for m in self.messages)

    def mark_seen(self, user_id: int) -> None:
        for message in self.messages:
            message.mark_seen(user_id)

    @property
    def last_activity(self) -> datetime:
        return self.messages[-1].created_at if self.messages else self.created_at

    def message_slice(
        self, limit: int | None = None, before: int | None = None
    ) -> tuple[list[tuple[int, Message]], bool]:
        """Επιστρέφει ([(index, message), ...], has_more) για σταδιακή φόρτωση ιστορικού."""
        total = len(self.messages)
        end = total if before is None else max(0, min(before, total))
        size = self.page_size if limit is None or limit <= 0 else limit
        start = max(0, end - size)
        return [(idx, self.messages[idx]) for idx in range(start, end)], start > 0


class PrivateConversation(Conversation):
    def __init__(self, id: int, sender_id: int, recipient_id: int) -> None:
        if sender_id == recipient_id:
            raise ValidationError("δεν γίνεται συνομιλία με τον εαυτό σου")
        super().__init__(id, [sender_id, recipient_id])

    @property
    def kind(self) -> str:
        return "private"

    @property
    def title(self) -> str:
        return "Ιδιωτική συνομιλία"

    @property
    def page_size(self) -> int:
        return 10

    def other_member_id(self, viewer_id: int) -> int | None:
        return next((m for m in self.member_ids if m != viewer_id), None)

    def display_title(self, viewer_id: int, names: Mapping[int, str]) -> str:
        other = self.other_member_id(viewer_id)
        return names.get(other, self.title) if other is not None else self.title

    def _create_message(self, author_id: int, text: str) -> Message:
        return PrivateMessage(author_id, text)

    def restore_message(self, author_id: int, text: str, created_at: datetime,
                        seen: bool, readers: Iterable[int]) -> Message:
        return PrivateMessage(author_id, text, created_at=created_at, seen=seen)

    def is_between(self, a: int, b: int) -> bool:
        return {a, b} == set(self.member_ids)

    def extended_with(self, user_id: int, new_id: Callable[[], int]) -> Conversation:
        # Η ιδιωτική συνομιλία μένει όπως είναι· δημιουργείται νέα, ομαδική.
        group_id = new_id()
        return GroupConversation(group_id, f"Ομάδα {group_id}", [*self.member_ids, user_id])


class GroupConversation(Conversation):
    def __init__(self, id: int, name: str, member_ids: Iterable[int]) -> None:
        super().__init__(id, member_ids)
        self.name = name

    @property
    def kind(self) -> str:
        return "group"

    @property
    def title(self) -> str:
        return self.name

    @property
    def page_size(self) -> int:
        return 15

    def other_member_id(self, viewer_id: int) -> int | None:
        return None

    def display_title(self, viewer_id: int, names: Mapping[int, str]) -> str:
        return self.name

    def _create_message(self, author_id: int, text: str) -> Message:
        return GroupMessage(author_id, text)

    def restore_message(self, author_id: int, text: str, created_at: datetime,
                        seen: bool, readers: Iterable[int]) -> Message:
        return GroupMessage(author_id, text, created_at=created_at, readers=set(readers))

    def is_between(self, a: int, b: int) -> bool:
        return False

    def extended_with(self, user_id: int, new_id: Callable[[], int]) -> Conversation:
        if user_id not in self.member_ids:
            self.member_ids.append(user_id)
        return self