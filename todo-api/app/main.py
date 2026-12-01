"""Application factory και composition root για το Todo REST API (FastAPI)."""
from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from .dependencies import Services
from .domain import AuthError, ConflictError, Forbidden, NotFound, ValidationError
from .postgres_repositories import (
    PostgresTodoRepository,
    PostgresTokenBlocklistRepository,
    PostgresUserRepository,
    is_postgres_dsn,
)
from .repositories import (
    InMemoryTodoRepository,
    InMemoryTokenBlocklistRepository,
    InMemoryUserRepository,
    SqliteTodoRepository,
    SqliteTokenBlocklistRepository,
    SqliteUserRepository,
    TodoRepository,
    TokenBlocklistRepository,
    UserRepository,
)
from .routers import auth as auth_router
from .routers import todos as todos_router
from .security import JwtTokenProvider, Pbkdf2PasswordHasher
from .services import AuthService, TodoService
from .settings import Settings, get_settings


def build_services(settings: Settings) -> Services:
    """Composition root: το μοναδικό σημείο που επιλέγει συγκεκριμένες υλοποιήσεις."""
    users: UserRepository
    todos: TodoRepository
    blocklist: TokenBlocklistRepository
    closers: list[Callable[[], None]] = []

    if is_postgres_dsn(settings.database):
        users = PostgresUserRepository(settings.database)
        todos = PostgresTodoRepository(settings.database)
        blocklist = PostgresTokenBlocklistRepository(settings.database)
    elif settings.database:
        sql_users = SqliteUserRepository(settings.database)
        sql_todos = SqliteTodoRepository(settings.database)
        sql_blocklist = SqliteTokenBlocklistRepository(settings.database)
        users, todos, blocklist = sql_users, sql_todos, sql_blocklist
        closers.extend([sql_users.close, sql_todos.close, sql_blocklist.close])
    else:
        users = InMemoryUserRepository()
        todos = InMemoryTodoRepository()
        blocklist = InMemoryTokenBlocklistRepository()

    hasher = Pbkdf2PasswordHasher()
    tokens = JwtTokenProvider(
        settings.secret_key, settings.jwt_algorithm, settings.jwt_exp_minutes
    )
    return Services(
        auth=AuthService(users, blocklist, hasher, tokens),
        todos=TodoService(todos),
        closers=tuple(closers),
    )


def _error_handler(
    status_code: int, headers: dict[str, str] | None = None
) -> Callable[[Request, Exception], JSONResponse]:
    def handle(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=status_code,
            content={"detail": str(exc)},
            headers=headers,
        )

    return handle


def create_app(
    settings: Settings | None = None,
    services: Services | None = None,
) -> FastAPI:
    """Application factory: ανεξάρτητο instance ανά κλήση (χρήσιμο για tests και DI)."""
    resolved_settings = settings or get_settings()
    resolved_services = services or build_services(resolved_settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        for close in resolved_services.closers:
            close()

    application = FastAPI(
        title="Todo REST API — ΤΛΒΠ 2026-2027",
        version="1.0.0",
        description=(
            "REST API διαχείρισης λιστών εκκρεμοτήτων (todos & todo items) με "
            "JWT αυθεντικοποίηση και αρχιτεκτονική Router / Service / Repository."
        ),
        lifespan=lifespan,
    )
    application.state.services = resolved_services

    application.add_exception_handler(ValidationError, _error_handler(422))
    application.add_exception_handler(
        AuthError, _error_handler(401, headers={"WWW-Authenticate": "Bearer"})
    )
    application.add_exception_handler(Forbidden, _error_handler(403))
    application.add_exception_handler(NotFound, _error_handler(404))
    application.add_exception_handler(ConflictError, _error_handler(409))

    @application.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/docs")
    
    application.include_router(auth_router.router)
    application.include_router(todos_router.router)
    return application


app = create_app()