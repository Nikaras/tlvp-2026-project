import pytest

from collab.domain import (Forbidden, GroupConversation, GroupMessage, Post,
                           PrivateConversation, PrivateMessage, User, ValidationError)

GOOD = "Κείμενο με τουλάχιστον είκοσι χαρακτήρες."


@pytest.mark.parametrize("title, content, ok", [
    ("abcde", "x" * 20, True), ("a" * 255, "x" * 1000, True),
    ("abcd", "x" * 20, False), ("a" * 256, "x" * 20, False),
    ("abcde", "x" * 19, False), ("abcde", "x" * 1001, False),
])
def test_post_validation_limits(title: str, content: str, ok: bool) -> None:
    if ok:
        assert Post(0, 1, "hobby/arts", title, content).title == title
    else:
        with pytest.raises(ValidationError):
            Post(0, 1, "hobby/arts", title, content)


def test_user_is_normalised_and_validated() -> None:
    assert User(0, "  Άννα ", " Anna@Example.ORG ").email == "anna@example.org"
    with pytest.raises(ValidationError):
        User(0, "Άννα", "not-an-email")


def test_factory_method_private_conversation_creates_private_messages() -> None:
    conversation = PrivateConversation(1, sender_id=1, recipient_id=2)
    message = conversation.post(1, "  Γεια σου  ")
    assert isinstance(message, PrivateMessage) and message.text == "Γεια σου"
    assert conversation.unseen_count(1) == 0 and conversation.unseen_count(2) == 1
    conversation.mark_seen(1)                      # ο αποστολέας δεν «διαβάζει» το δικό του
    assert conversation.unseen_count(2) == 1
    conversation.mark_seen(2)
    assert conversation.unseen_count(2) == 0


def test_factory_method_group_conversation_tracks_each_reader() -> None:
    conversation = GroupConversation(1, "Ομάδα", [1, 2, 3])
    assert isinstance(conversation.post(1, "Καλημέρα"), GroupMessage)
    conversation.mark_seen(2)
    assert [conversation.unseen_count(u) for u in (1, 2, 3)] == [0, 0, 1]
    assert conversation.recipients(1) == [2, 3]


def test_same_rules_for_every_conversation() -> None:
    for conversation in (PrivateConversation(1, 1, 2), GroupConversation(2, "Ομάδα", [1, 2])):
        with pytest.raises(Forbidden):
            conversation.post(9, "Δεν είμαι μέλος")
        with pytest.raises(ValidationError):
            conversation.post(1, "   ")


def test_extending_a_conversation_is_polymorphic() -> None:
    private = PrivateConversation(1, 1, 2)
    group = private.extended_with(3, lambda: 2)
    assert group is not private and group.member_ids == [1, 2, 3] and group.id == 2
    assert private.member_ids == [1, 2]            # η ιδιωτική δεν άλλαξε
    assert group.extended_with(4, lambda: 99) is group and group.member_ids == [1, 2, 3, 4]
    assert private.is_between(2, 1) and not group.is_between(1, 2)
    with pytest.raises(ValidationError):
        PrivateConversation(3, 1, 1)
