"""Password hashing, JWT creation/verification, and invite code generation."""
from datetime import datetime, timedelta, timezone
import secrets
import string
import uuid
from typing import Any

import bcrypt
import jwt
from jwt import InvalidTokenError

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError


def hash_password(plain_password: str) -> str:
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    subject: str,
    email: str,
    expires_minutes: int | None = None,
) -> tuple[str, int, str]:
    """Create a signed HS256 JWT access token. Returns (token, expires_in_seconds, jti)."""
    settings = get_settings()
    ttl_minutes = expires_minutes or settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=ttl_minutes)
    jti = str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": subject,
        "email": email,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "iss": "findmythings-local",
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, ttl_minutes * 60, jti


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode a JWT issued either by local auth or by Supabase Auth."""
    settings = get_settings()
    errors: list[str] = []

    # 1. Try local JWT verification
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"verify_aud": False},
        )
    except InvalidTokenError as exc:
        errors.append(f"local: {exc}")

    # 2. Try Supabase JWT secret if configured
    if settings.SUPABASE_JWT_SECRET:
        try:
            return jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
        except InvalidTokenError as exc:
            errors.append(f"supabase: {exc}")

    raise UnauthorizedError("Invalid or expired authentication token.")


def generate_invite_code() -> str:
    """Generate a human-friendly unique household invite code like FMT-7K2P-9X4Q."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    part1 = "".join(secrets.choice(alphabet) for _ in range(4))
    part2 = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"FMT-{part1}-{part2}"
