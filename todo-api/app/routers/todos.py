"""Router διαχείρισης Todos και Todo Items (9 endpoints προστατευμένα με JWT)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from ..dependencies import get_current_user, get_todo_service
from ..domain import User
from ..schemas import (
    TodoCreateRequest,
    TodoItemCreateRequest,
    TodoItemResponse,
    TodoItemUpdateRequest,
    TodoResponse,
    TodoUpdateRequest,
)
from ..services import TodoService

router = APIRouter(prefix="/todos", tags=["Todos"])


@router.get("", response_model=list[TodoResponse], summary="Λίστα όλων των todos του χρήστη")
def list_todos(
    current_user: Annotated[User, Depends(get_current_user)],
    todos: Annotated[TodoService, Depends(get_todo_service)],
) -> list[TodoResponse]:
    return [TodoResponse.from_domain(t) for t in todos.list_todos(current_user.id)]


@router.post(
    "",
    response_model=TodoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Δημιουργία νέου todo",
)
def create_todo(
    payload: TodoCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    todos: Annotated[TodoService, Depends(get_todo_service)],
) -> TodoResponse:
    created = todos.create_todo(current_user.id, payload.title)
    return TodoResponse.from_domain(created)


@router.get("/{todo_id}", response_model=TodoResponse, summary="Λήψη ενός todo")
def get_todo(
    todo_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    todos: Annotated[TodoService, Depends(get_todo_service)],
) -> TodoResponse:
    return TodoResponse.from_domain(todos.get_todo(current_user.id, todo_id))


@router.put("/{todo_id}", response_model=TodoResponse, summary="Ενημέρωση ενός todo")
def update_todo(
    todo_id: int,
    payload: TodoUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    todos: Annotated[TodoService, Depends(get_todo_service)],
) -> TodoResponse:
    updated = todos.update_todo(current_user.id, todo_id, payload.title)
    return TodoResponse.from_domain(updated)


@router.delete(
    "/{todo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Διαγραφή todo και όλων των items του",
)
def delete_todo(
    todo_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    todos: Annotated[TodoService, Depends(get_todo_service)],
) -> Response:
    todos.delete_todo(current_user.id, todo_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{todo_id}/items/{item_id}",
    response_model=TodoItemResponse,
    summary="Λήψη ενός todo item",
)
def get_todo_item(
    todo_id: int,
    item_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    todos: Annotated[TodoService, Depends(get_todo_service)],
) -> TodoItemResponse:
    item = todos.get_item(current_user.id, todo_id, item_id)
    return TodoItemResponse.from_domain(item)


@router.post(
    "/{todo_id}/items",
    response_model=TodoItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Δημιουργία νέου todo item",
)
def create_todo_item(
    todo_id: int,
    payload: TodoItemCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    todos: Annotated[TodoService, Depends(get_todo_service)],
) -> TodoItemResponse:
    item = todos.create_item(current_user.id, todo_id, payload.name, payload.done)
    return TodoItemResponse.from_domain(item)


@router.put(
    "/{todo_id}/items/{item_id}",
    response_model=TodoItemResponse,
    summary="Ενημέρωση ενός todo item",
)
def update_todo_item(
    todo_id: int,
    item_id: int,
    payload: TodoItemUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    todos: Annotated[TodoService, Depends(get_todo_service)],
) -> TodoItemResponse:
    item = todos.update_item(
        current_user.id, todo_id, item_id, name=payload.name, done=payload.done
    )
    return TodoItemResponse.from_domain(item)


@router.delete(
    "/{todo_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Διαγραφή ενός todo item",
)
def delete_todo_item(
    todo_id: int,
    item_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    todos: Annotated[TodoService, Depends(get_todo_service)],
) -> Response:
    todos.delete_item(current_user.id, todo_id, item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)