"""Authentication service supporting Supabase Auth and local JWT/bcrypt auth."""
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    ServiceUnavailableError,
    UnauthorizedError,
)
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.schemas.auth import (
    AuthResponse,
    AuthTokens,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    UserOut,
)


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.settings = get_settings()

    def register(self, payload: RegisterRequest) -> AuthResponse:
        if self.settings.resolved_auth_mode == "supabase":
            return self._register_supabase(payload)
        return self._register_local(payload)

    def login(self, payload: LoginRequest) -> AuthResponse:
        if self.settings.resolved_auth_mode == "supabase":
            return self._login_supabase(payload)
        return self._login_local(payload)

    def logout(self, token: str, user: User, claims: dict[str, Any]) -> None:
        jti = claims.get("jti")
        exp_ts = claims.get("exp")
        expires_at = (
            datetime.fromtimestamp(exp_ts, tz=timezone.utc) if isinstance(exp_ts, (int, float)) else None
        )
        if jti:
            self.users.revoke_token(jti=str(jti), user_id=user.id, expires_at=expires_at)
            self.db.commit()

        if self.settings.resolved_auth_mode == "supabase":
            self._logout_supabase(token)

    def update_profile(self, user: User, payload: ProfileUpdateRequest) -> UserOut:
        updated = self.users.update(
            user,
            full_name=payload.full_name,
            avatar_url=payload.avatar_url,
        )
        self.db.commit()
        return UserOut.model_validate(updated)

    def resolve_user_from_token(self, token: str) -> tuple[User, dict[str, Any]]:
        claims = decode_access_token(token)
        jti = claims.get("jti")
        if jti and self.users.is_token_revoked(str(jti)):
            raise UnauthorizedError("Authentication token has been revoked. Please sign in again.")

        subject = claims.get("sub")
        if not subject:
            raise UnauthorizedError("Authentication token is missing subject claim.")

        user = self.users.get_by_id(str(subject)) or self.users.get_by_supabase_uid(str(subject))
        if user is None and claims.get("email"):
            # Sync Supabase-authenticated user into local PostgreSQL table on first visit
            email = str(claims["email"]).strip().lower()
            user = self.users.get_by_email(email)
            if user is None:
                meta = claims.get("user_metadata") or {}
                full_name = str(meta.get("full_name") or email.split("@")[0])
                user = self.users.create(
                    email=email,
                    full_name=full_name,
                    supabase_uid=str(subject),
                )
                self.db.commit()

        if user is None or not user.is_active:
            raise UnauthorizedError("User account not found or inactive.")

        return user, claims

    # --- Local Auth Implementation ---
    def _register_local(self, payload: RegisterRequest) -> AuthResponse:
        existing = self.users.get_by_email(payload.email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        user = self.users.create(
            email=payload.email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
        )
        self.db.commit()

        token, expires_in, _ = create_access_token(subject=user.id, email=user.email)
        return AuthResponse(
            user=UserOut.model_validate(user),
            tokens=AuthTokens(access_token=token, token_type="bearer", expires_in=expires_in),
        )

    def _login_local(self, payload: LoginRequest) -> AuthResponse:
        user = self.users.get_by_email(payload.email)
        if user is None or not user.password_hash:
            raise UnauthorizedError("Invalid email or password.")
        if not verify_password(payload.password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")
        if not user.is_active:
            raise UnauthorizedError("User account is deactivated.")

        token, expires_in, _ = create_access_token(subject=user.id, email=user.email)
        return AuthResponse(
            user=UserOut.model_validate(user),
            tokens=AuthTokens(access_token=token, token_type="bearer", expires_in=expires_in),
        )

    # --- Supabase Auth Implementation ---
    def _supabase_headers(self, bearer_token: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.settings.SUPABASE_ANON_KEY,
            "Content-Type": "application/json",
        }
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        return headers

    def _register_supabase(self, payload: RegisterRequest) -> AuthResponse:
        if not self.settings.supabase_auth_configured:
            raise ServiceUnavailableError("Supabase Auth is enabled but SUPABASE_URL/SUPABASE_ANON_KEY are missing.")

        url = f"{self.settings.SUPABASE_URL.rstrip('/')}/auth/v1/signup"
        try:
            resp = httpx.post(
                url,
                headers=self._supabase_headers(),
                json={
                    "email": payload.email,
                    "password": payload.password,
                    "data": {"full_name": payload.full_name},
                },
                timeout=15.0,
            )
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError(f"Unable to reach Supabase Auth: {exc}") from exc

        if resp.status_code >= 400:
            body = resp.json() if resp.content else {}
            msg = body.get("msg") or body.get("error_description") or "Supabase registration failed."
            if resp.status_code in (400, 422) and "already" in str(msg).lower():
                raise ConflictError(str(msg))
            raise UnauthorizedError(str(msg))

        data = resp.json()
        sb_user = data.get("user") or data
        sb_uid = sb_user.get("id")
        access_token = data.get("access_token")
        refresh_token = data.get("refresh_token")
        expires_in = data.get("expires_in")

        user = self.users.get_by_email(payload.email)
        if user is None:
            user = self.users.create(
                email=payload.email,
                full_name=payload.full_name,
                supabase_uid=sb_uid,
            )
            self.db.commit()

        # If email confirmation is required by Supabase, issue a local token only if not provided
        if not access_token:
            access_token, expires_in, _ = create_access_token(subject=user.id, email=user.email)

        return AuthResponse(
            user=UserOut.model_validate(user),
            tokens=AuthTokens(
                access_token=access_token,
                refresh_token=refresh_token,
                token_type="bearer",
                expires_in=expires_in,
            ),
        )

    def _login_supabase(self, payload: LoginRequest) -> AuthResponse:
        if not self.settings.supabase_auth_configured:
            raise ServiceUnavailableError("Supabase Auth is enabled but SUPABASE_URL/SUPABASE_ANON_KEY are missing.")

        url = f"{self.settings.SUPABASE_URL.rstrip('/')}/auth/v1/token?grant_type=password"
        try:
            resp = httpx.post(
                url,
                headers=self._supabase_headers(),
                json={"email": payload.email, "password": payload.password},
                timeout=15.0,
            )
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError(f"Unable to reach Supabase Auth: {exc}") from exc

        if resp.status_code >= 400:
            raise UnauthorizedError("Invalid email or password.")

        data = resp.json()
        sb_user = data.get("user") or {}
        sb_uid = sb_user.get("id")
        full_name = (sb_user.get("user_metadata") or {}).get("full_name") or payload.email.split("@")[0]

        user = (self.users.get_by_supabase_uid(sb_uid) if sb_uid else None) or self.users.get_by_email(
            payload.email
        )
        if user is None:
            user = self.users.create(
                email=payload.email,
                full_name=full_name,
                supabase_uid=sb_uid,
            )
            self.db.commit()

        return AuthResponse(
            user=UserOut.model_validate(user),
            tokens=AuthTokens(
                access_token=data["access_token"],
                refresh_token=data.get("refresh_token"),
                token_type="bearer",
                expires_in=data.get("expires_in"),
            ),
        )

    def _logout_supabase(self, token: str) -> None:
        if not self.settings.supabase_auth_configured:
            return
        url = f"{self.settings.SUPABASE_URL.rstrip('/')}/auth/v1/logout"
        try:
            httpx.post(url, headers=self._supabase_headers(bearer_token=token), timeout=10.0)
        except httpx.HTTPError:
            pass
