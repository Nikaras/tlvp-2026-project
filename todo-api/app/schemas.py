"""Pydantic v2 schemas εισόδου/εξόδου για επικύρωση HTTP και αυτόματο OpenAPI/Swagger."""
from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field

from .domain import Todo, TodoItem, User


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100, examples=["Άννα Παπαδοπούλου"])
    email: EmailStr = Field(examples=["anna@example.com"])
    password: str = Field(min_length=8, max_length=128, examples=["Str0ngPass!123"])


class LoginRequest(BaseModel):
    email: EmailStr = Field(examples=["anna@example.com"])
    password: str = Field(min_length=1, max_length=128, examples=["Str0ngPass!123"])


class UserResponse(BaseModel):
    id: int
    name: str
    email: str

    @classmethod
    def from_domain(cls, user: User) -> UserResponse:
        return cls(id=user.id, name=user.name, email=user.email)


class AuthResponse(BaseModel):
    user: UserResponse
    access_token: str
    token_type: str = "bearer"


class TodoCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255, examples=["Εργασία ΤΛΒΠ"])


class TodoUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255, examples=["Εργασία ΤΛΒΠ — Τελικό"])


class TodoItemCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, examples=["Υλοποίηση REST API"])
    done: bool = False


class TodoItemUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    done: bool | None = None


class TodoItemResponse(BaseModel):
    id: int
    todo_id: int
    name: str
    done: bool

    @classmethod
    def from_domain(cls, item: TodoItem) -> TodoItemResponse:
        return cls(id=item.id, todo_id=item.todo_id, name=item.name, done=item.done)


class TodoResponse(BaseModel):
    id: int
    title: str
    created_by: int
    items: list[TodoItemResponse]

    @classmethod
    def from_domain(cls, todo: Todo) -> TodoResponse:
        return cls(
            id=todo.id,
            title=todo.title,
            created_by=todo.created_by,
            items=[TodoItemResponse.from_domain(i) for i in todo.items],
        )