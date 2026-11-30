from collab.events import Inbox, LiveStreams, Notification, NotificationCenter


class Recorder:
    def __init__(self) -> None:
        self.seen: list[Notification] = []

    def update(self, notification: Notification) -> None:
        self.seen.append(notification)


def test_every_attached_observer_is_notified_once() -> None:
    center, a, b = NotificationCenter(), Recorder(), Recorder()
    center.attach(a)
    center.attach(a)                               # η διπλή εγγραφή αγνοείται
    center.attach(b)
    center.notify(Notification(1, "message"))
    center.detach(b)
    center.notify(Notification(1, "message"))
    assert len(a.seen) == 2 and len(b.seen) == 1
    center.detach(b)                               # detach δύο φορές: χωρίς σφάλμα


def test_observer_may_detach_itself_during_notification() -> None:
    center, later = NotificationCenter(), Recorder()

    class OneShot:
        def update(self, notification: Notification) -> None:
            center.detach(self)

    center.attach(OneShot())
    center.attach(later)
    center.notify(Notification(1, "message"))
    assert len(later.seen) == 1                    # δεν χάθηκε ο επόμενος παρατηρητής


def test_inbox_is_per_user_and_emptied_on_read() -> None:
    inbox = Inbox()
    inbox.update(Notification(1, "message", {"text": "α"}))
    inbox.update(Notification(2, "contact_request", {"from": 1}))
    assert [n.kind for n in inbox.take(1)] == ["message"]
    assert inbox.take(1) == [] and len(inbox.take(2)) == 1


def test_live_streams_deliver_only_to_open_connections_of_the_recipient() -> None:
    streams = LiveStreams()
    mine, other = streams.open(1), streams.open(2)
    streams.update(Notification(1, "message"))
    assert mine.qsize() == 1 and other.qsize() == 0
    streams.close(1, mine)
    streams.update(Notification(1, "message"))
    assert mine.qsize() == 1
