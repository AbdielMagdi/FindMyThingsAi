"""Authentication & user profile REST endpoints."""
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import AuthContext, get_auth_context, get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    LogoutResponse,
    ProfileUpdateRequest,
    RegisterRequest,
    UserOut,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    return AuthService(db).register(payload)


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Sign in with email and password",
)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    return AuthService(db).login(payload)


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Sign out and revoke the active Bearer token",
)
def logout(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    AuthService(db).logout(token=auth.token, user=auth.user, claims=auth.claims)
    return LogoutResponse()


@router.get(
    "/profile",
    response_model=UserOut,
    summary="Get the authenticated user's profile",
)
def get_profile(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)


@router.patch(
    "/profile",
    response_model=UserOut,
    summary="Update the authenticated user's profile",
)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    return AuthService(db).update_profile(current_user, payload)
