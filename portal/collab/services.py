"""Υπηρεσίες: μία ευθύνη ανά κλάση (SRP). Οι εξαρτήσεις δίνονται στον κατασκευαστή (DI)."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

from .categories import CategoryGroup, OutlineVisitor, PostCountVisitor, TreeJsonVisitor
from .domain import (AuthError, Contact, Conversation, Forbidden, Message, NotFound, Post,
                     PrivateConversation, User, ValidationError)
from .events import Notification, NotificationCenter
from .identity import IdentityProvider
from .repositories import (ContactRepository, ConversationRepository, PostRepository,
                           UserRepository)


class AuthService:
    def __init__(self, users: UserRepository, providers: Mapping[str, IdentityProvider]) -> None:
        self._users = users
        self._providers = providers

    def signup(self, name: str, email: str, password: str) -> User:
        if len(password) < 8:
            raise ValidationError("ο κωδικός πρέπει να έχει τουλάχιστον 8 χαρακτήρες")
        if self._users.by_email(email):
            raise ValidationError("το email χρησιμοποιείται ήδη")
        return self._users.add(User(0, name, email, generate_password_hash(password)))

    def login(self, email: str, password: str) -> User:
        user = self._users.by_email(email)
        if (user is None or not user.password_hash
                or not check_password_hash(user.password_hash, password)):
            raise AuthError("λάθος email ή κωδικός")
        return user

    def login_external(self, provider: str, token: str) -> User:
        if provider not in self._providers:
            raise NotFound(f"άγνωστος πάροχος: {provider}")
        identity = self._providers[provider].identify(token)    # Adapter
        return (self._users.by_email(identity.email)
                or self._users.add(User(0, identity.name, identity.email)))

    def user(self, user_id: int) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise NotFound("άγνωστος χρήστης")
        return user


class PostService:
    def __init__(self, posts: PostRepository, tree: CategoryGroup, per_page: int = 10,
                 home_posts: int = 8) -> None:
        self._posts = posts
        self._tree = tree
        self._per_page = per_page
        self._home_posts = home_posts

    def _leaves(self, path: str) -> set[str]:
        # Composite: ίδιος κώδικας είτε το path είναι ενότητα, ομάδα ή μία κατηγορία.
        node = self._tree.find(path)
        if node is None:
            raise NotFound(f"άγνωστη κατηγορία: {path}")
        return {leaf.path for leaf in node.leaves()}

    def create(self, author_id: int, category: str, title: str, content: str) -> Post:
        if category not in self._leaves(""):
            raise ValidationError("η κατηγορία πρέπει να είναι φύλλο του δέντρου κατηγοριών")
        return self._posts.add(Post(0, author_id, category, title.strip(), content.strip()))

    def get(self, post_id: int) -> Post:
        post = self._posts.get(post_id)
        if post is None:
            raise NotFound("άγνωστο post")
        return post

    def search(self, category: str = "", q: str = "", page: int = 1) -> list[Post]:
        offset = (max(page, 1) - 1) * self._per_page
        return self._posts.search(self._leaves(category), q.strip(), self._per_page, offset)

    def home(self) -> dict[str, list[Post]]:
        return {branch.name: self._posts.search({leaf.path for leaf in branch.leaves()}, "",
                                                self._home_posts, 0)
                for branch in self._tree.children}

    def stats(self) -> dict[str, int]:
        visitor = PostCountVisitor(self._posts.count_by_category())
        self._tree.accept(visitor)
        return visitor.totals

    def outline(self) -> list[str]:
        visitor = OutlineVisitor()
        for branch in self._tree.children:
            branch.accept(visitor)
        return visitor.lines

    def tree_json(self) -> list[dict[str, Any]]:
        visitor = TreeJsonVisitor()
        self._tree.accept(visitor)
        return visitor.nodes


class ContactService:
    def __init__(self, contacts: ContactRepository, users: UserRepository,
                 center: NotificationCenter) -> None:
        self._contacts = contacts
        self._users = users
        self._center = center

    def request(self, user_id: int, contact_id: int) -> Contact:
        if user_id == contact_id:
            raise ValidationError("δεν γίνεται επαφή με τον εαυτό σου")
        if self._users.get(contact_id) is None:
            raise NotFound("άγνωστος χρήστης")
        if self._contacts.between(user_id, contact_id):
            raise ValidationError("υπάρχει ήδη επαφή ή αίτημα για αυτό το ζεύγος")
        contact = Contact(user_id, contact_id)
        self._contacts.save(contact)
        self._center.notify(Notification(contact_id, "contact_request", {"from": user_id}))
        return contact

    def accept(self, user_id: int, requester_id: int) -> Contact:
        contact = self._between(user_id, requester_id)
        if contact.contact_id != user_id:
            raise Forbidden("το αίτημα το αποδέχεται μόνο ο παραλήπτης του")
        contact.accepted = True
        self._contacts.save(contact)
        self._center.notify(Notification(requester_id, "contact_accepted", {"from": user_id}))
        return contact

    def remove(self, user_id: int, other_id: int) -> None:
        """Απόρριψη αιτήματος ή αφαίρεση επαφής, από οποιονδήποτε από τους δύο."""
        contact = self._between(user_id, other_id)
        self._contacts.remove(contact)
        if not contact.accepted and contact.contact_id == user_id:    # ο παραλήπτης απέρριψε
            self._center.notify(Notification(other_id, "contact_declined", {"from": user_id}))

    def for_user(self, user_id: int) -> list[Contact]:
        return self._contacts.for_user(user_id)

    def are_contacts(self, a: int, b: int) -> bool:
        contact = self._contacts.between(a, b)
        return contact is not None and contact.accepted

    def _between(self, a: int, b: int) -> Contact:
        contact = self._contacts.between(a, b)
        if contact is None:
            raise NotFound("δεν υπάρχει επαφή ή αίτημα")
        return contact


class ConversationService:
    def __init__(self, conversations: ConversationRepository, posts: PostService,
                 contacts: ContactService, center: NotificationCenter) -> None:
        self._conversations = conversations
        self._posts = posts
        self._contacts = contacts
        self._center = center

    def private_between(self, a: int, b: int) -> Conversation | None:
        return next((c for c in self._conversations.for_user(a) if c.is_between(a, b)), None)

    def contact_author(self, user_id: int, post_id: int, text: str) -> Conversation:
        """Πρώτο μήνυμα προς τον συντάκτη ενός post. Μία ιδιωτική συνομιλία ανά ζεύγος."""
        author_id = self._posts.get(post_id).author_id
        if author_id == user_id:
            raise ValidationError("το post είναι δικό σου")
        conversation = self.private_between(user_id, author_id)
        if conversation is None:
            conversation = PrivateConversation(self._conversations.next_id(), user_id, author_id)
            self._conversations.save(conversation)
        self.send(user_id, conversation.id, text)
        return conversation

    def send(self, user_id: int, conversation_id: int, text: str) -> Message:
        conversation = self._get(conversation_id)
        message = conversation.post(user_id, text)       # Factory Method μέσα στην post()
        self._conversations.save(conversation)
        for recipient in conversation.recipients(user_id):
            self._center.notify(Notification(recipient, "message", {
                "conversation": conversation.id, "from": user_id, "text": message.text}))
        return message

    def open(self, user_id: int, conversation_id: int) -> Conversation:
        """Ο χρήστης ανοίγει τη συνομιλία: τα μηνύματά της θεωρούνται διαβασμένα."""
        conversation = self._member(user_id, conversation_id)
        conversation.mark_seen(user_id)
        self._conversations.save(conversation)
        return conversation

    def peek(self, user_id: int, conversation_id: int) -> Conversation:
        """Ανάκτηση συνομιλίας χωρίς σήμανση (π.χ. φόρτωση παλαιότερου ιστορικού)."""
        return self._member(user_id, conversation_id)

    def for_user(self, user_id: int) -> list[Conversation]:
        return sorted(self._conversations.for_user(user_id),
                      key=lambda c: c.last_activity, reverse=True)

    def add_member(self, user_id: int, conversation_id: int, contact_id: int) -> Conversation:
        """Ιδιωτική συνομιλία -> νέα ομαδική. Ομαδική -> νέο μέλος. Χωρίς έλεγχο τύπου."""
        conversation = self._member(user_id, conversation_id)
        if contact_id in conversation.member_ids:
            raise ValidationError("ο χρήστης είναι ήδη μέλος της συνομιλίας")
        if not self._contacts.are_contacts(user_id, contact_id):
            raise Forbidden("προσθέτεις μόνο χρήστες που είναι επαφές σου")
        result = conversation.extended_with(contact_id, self._conversations.next_id)
        self._conversations.save(result)
        self.send(user_id, result.id, f"Νέο μέλος στη συνομιλία: χρήστης {contact_id}")
        return result

    def _get(self, conversation_id: int) -> Conversation:
        conversation = self._conversations.get(conversation_id)
        if conversation is None:
            raise NotFound("άγνωστη συνομιλία")
        return conversation

    def _member(self, user_id: int, conversation_id: int) -> Conversation:
        conversation = self._get(conversation_id)
        if user_id not in conversation.member_ids:
            raise Forbidden("δεν είσαι μέλος της συνομιλίας")
        return conversation
