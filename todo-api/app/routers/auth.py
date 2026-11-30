"""Router αυθεντικοποίησης: POST /signup, POST /auth/login, POST /auth/logout."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from ..dependencies import get_auth_service, get_bearer_token, get_current_user
from ..domain import User
from ..schemas import AuthResponse, LoginRequest, SignupRequest, UserResponse
from ..services import AuthService

router = APIRouter(tags=["Auth"])


@router.post(
    "/signup",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Εγγραφή νέου χρήστη",
)
def signup(
    payload: SignupRequest,
    auth: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthResponse:
    result = auth.signup(payload.name, str(payload.email), payload.password)
    return AuthResponse(
        user=UserResponse.from_domain(result.user),
        access_token=result.access_token,
    )


@router.post(
    "/auth/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Σύνδεση χρήστη και έκδοση JWT",
)
def login(
    payload: LoginRequest,
    auth: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthResponse:
    result = auth.login(str(payload.email), payload.password)
    return AuthResponse(
        user=UserResponse.from_domain(result.user),
        access_token=result.access_token,
    )


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Αποσύνδεση (ακύρωση τρέχοντος JWT)",
)
def logout(
    _current_user: Annotated[User, Depends(get_current_user)],
    token: Annotated[str, Depends(get_bearer_token)],
    auth: Annotated[AuthService, Depends(get_auth_service)],
) -> Response:
    auth.logout(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)