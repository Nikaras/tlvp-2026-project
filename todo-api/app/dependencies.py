"""FastAPI Dependencies (DI): ανάκτηση υπηρεσιών και επαλήθευση Bearer JWT."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .domain import AuthError, User
from .services import AuthService, TodoService

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Services:
    auth: AuthService
    todos: TodoService
    closers: tuple[Callable[[], None], ...] = field(default_factory=tuple)


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


def get_auth_service(
    services: Annotated[Services, Depends(get_services)],
) -> AuthService:
    return services.auth


def get_todo_service(
    services: Annotated[Services, Depends(get_services)],
) -> TodoService:
    return services.todos


def get_bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> str:
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise AuthError("απαιτείται έγκυρο Bearer token στην κεφαλίδα Authorization")
    return credentials.credentials


def get_current_user(
    token: Annotated[str, Depends(get_bearer_token)],
    auth: Annotated[AuthService, Depends(get_auth_service)],
) -> User:
    return auth.authenticate(token)