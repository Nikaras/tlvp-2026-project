"""Ειδοποιήσεις: Observer. Οι υπηρεσίες γνωρίζουν μόνο το NotificationCenter."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from queue import Queue
from typing import Any, Protocol


@dataclass(frozen=True)
class Notification:
    user_id: int                                  # παραλήπτης
    kind: str                                     # message, contact_request, contact_accepted, ...
    data: dict[str, Any] = field(default_factory=dict)


class Observer(Protocol):
    def update(self, notification: Notification) -> None: ...


class NotificationCenter:
    """Subject: δεν γνωρίζει ποιοι παρατηρητές υπάρχουν ούτε τι κάνουν."""

    def __init__(self) -> None:
        self._observers: list[Observer] = []

    def attach(self, observer: Observer) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: Observer) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def notify(self, notification: Notification) -> None:
        for observer in list(self._observers):    # αντίγραφο: επιτρέπει detach μέσα στο update
            observer.update(notification)


class Inbox:
    """Observer τύπου pull: κρατά τις ειδοποιήσεις μέχρι να τις ζητήσει ο χρήστης."""

    def __init__(self) -> None:
        self._items: defaultdict[int, list[Notification]] = defaultdict(list)

    def update(self, notification: Notification) -> None:
        self._items[notification.user_id].append(notification)

    def take(self, user_id: int) -> list[Notification]:
        return self._items.pop(user_id, [])


class LiveStreams:
    """Observer τύπου push: μία ουρά για κάθε ανοιχτή σύνδεση Server-Sent Events."""

    def __init__(self) -> None:
        self._queues: defaultdict[int, list[Queue[Notification]]] = defaultdict(list)

    def open(self, user_id: int) -> Queue[Notification]:
        queue: Queue[Notification] = Queue()
        self._queues[user_id].append(queue)
        return queue

    def close(self, user_id: int, queue: Queue[Notification]) -> None:
        if queue in self._queues[user_id]:
            self._queues[user_id].remove(queue)

    def update(self, notification: Notification) -> None:
        for queue in list(self._queues[notification.user_id]):
            queue.put(notification)
