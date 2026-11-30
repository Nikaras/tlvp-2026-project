"""Επίπεδο υπηρεσιών (SRP + DIP): επιχειρησιακή λογική αυθεντικοποίησης και todos."""
from __future__ import annotations

from dataclasses import dataclass

from .domain import AuthError, NotFound, Todo, TodoItem, User, ValidationError
from .repositories import TodoRepository, TokenBlocklistRepository, UserRepository
from .security import PasswordHasher, TokenProvider

MIN_PASSWORD_LEN = 8


@dataclass(frozen=True)
class AuthResult:
    user: User
    access_token: str


class AuthService:
    def __init__(
        self,
        users: UserRepository,
        blocklist: TokenBlocklistRepository,
        hasher: PasswordHasher,
        tokens: TokenProvider,
    ) -> None:
        self._users = users
        self._blocklist = blocklist
        self._hasher = hasher
        self._tokens = tokens

    def signup(self, name: str, email: str, password: str) -> AuthResult:
        if len(password) < MIN_PASSWORD_LEN:
            raise ValidationError(
                f"ο κωδικός πρέπει να έχει τουλάχιστον {MIN_PASSWORD_LEN} χαρακτήρες"
            )
        password_hash = self._hasher.hash(password)
        candidate = User(0, name, email, password_hash)
        stored = self._users.add(candidate)
        return AuthResult(
            user=stored,
            access_token=self._tokens.create_access_token(stored.id),
        )

    def login(self, email: str, password: str) -> AuthResult:
        user = self._users.get_by_email(email)
        if user is None or not self._hasher.verify(password, user.password_hash):
            raise AuthError("λάθος email ή κωδικός")
        return AuthResult(
            user=user,
            access_token=self._tokens.create_access_token(user.id),
        )

    def logout(self, token: str) -> None:
        claims = self._tokens.decode_access_token(token)
        self._blocklist.revoke(claims.jti, claims.exp)

    def authenticate(self, token: str) -> User:
        claims = self._tokens.decode_access_token(token)
        if self._blocklist.is_revoked(claims.jti):
            raise AuthError("το token έχει ακυρωθεί")
        user = self._users.get(claims.user_id)
        if user is None:
            raise AuthError("ο χρήστης δεν βρέθηκε")
        return user


class TodoService:
    def __init__(self, todos: TodoRepository) -> None:
        self._todos = todos

    def _owned_todo(self, user_id: int, todo_id: int) -> Todo:
        todo = self._todos.get(todo_id)
        if todo is None:
            raise NotFound("το todo δεν βρέθηκε")
        todo.ensure_owner(user_id)
        return todo

    def list_todos(self, user_id: int) -> list[Todo]:
        return self._todos.list_by_user(user_id)

    def create_todo(self, user_id: int, title: str) -> Todo:
        return self._todos.add(Todo(0, title, user_id))

    def get_todo(self, user_id: int, todo_id: int) -> Todo:
        return self._owned_todo(user_id, todo_id)

    def update_todo(self, user_id: int, todo_id: int, title: str) -> Todo:
        todo = self._owned_todo(user_id, todo_id)
        updated = Todo(todo.id, title, todo.created_by, todo.items)
        return self._todos.update(updated)

    def delete_todo(self, user_id: int, todo_id: int) -> None:
        self._owned_todo(user_id, todo_id)
        self._todos.delete(todo_id)

    def get_item(self, user_id: int, todo_id: int, item_id: int) -> TodoItem:
        self._owned_todo(user_id, todo_id)
        item = self._todos.get_item(todo_id, item_id)
        if item is None:
            raise NotFound("το item δεν βρέθηκε")
        return item

    def create_item(
        self, user_id: int, todo_id: int, name: str, done: bool = False
    ) -> TodoItem:
        self._owned_todo(user_id, todo_id)
        return self._todos.add_item(todo_id, TodoItem(0, todo_id, name, done))

    def update_item(
        self,
        user_id: int,
        todo_id: int,
        item_id: int,
        name: str | None = None,
        done: bool | None = None,
    ) -> TodoItem:
        existing = self.get_item(user_id, todo_id, item_id)
        updated = TodoItem(
            existing.id,
            existing.todo_id,
            existing.name if name is None else name,
            existing.done if done is None else done,
        )
        return self._todos.update_item(updated)

    def delete_item(self, user_id: int, todo_id: int, item_id: int) -> None:
        self._owned_todo(user_id, todo_id)
        if not self._todos.delete_item(todo_id, item_id):
            raise NotFound("το item δεν βρέθηκε")