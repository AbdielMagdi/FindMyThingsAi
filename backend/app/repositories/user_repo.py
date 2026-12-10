"""Repository for User and RevokedToken persistence."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import RevokedToken, User


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: str) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.strip().lower())
        return self.db.scalar(stmt)

    def get_by_supabase_uid(self, supabase_uid: str) -> User | None:
        stmt = select(User).where(User.supabase_uid == supabase_uid)
        return self.db.scalar(stmt)

    def create(
        self,
        *,
        email: str,
        full_name: str,
        password_hash: str | None = None,
        supabase_uid: str | None = None,
        avatar_url: str | None = None,
    ) -> User:
        user = User(
            email=email.strip().lower(),
            full_name=full_name.strip(),
            password_hash=password_hash,
            supabase_uid=supabase_uid,
            avatar_url=avatar_url,
        )
        self.db.add(user)
        self.db.flush()
        self.db.refresh(user)
        return user

    def update(self, user: User, *, full_name: str | None = None, avatar_url: str | None = None) -> User:
        if full_name is not None:
            user.full_name = full_name.strip()
        if avatar_url is not None:
            user.avatar_url = avatar_url
        self.db.add(user)
        self.db.flush()
        self.db.refresh(user)
        return user

    def revoke_token(self, jti: str, user_id: str | None, expires_at: datetime | None = None) -> None:
        existing = self.db.get(RevokedToken, jti)
        if existing is None:
            self.db.add(RevokedToken(jti=jti, user_id=user_id, expires_at=expires_at))
            self.db.flush()

    def is_token_revoked(self, jti: str) -> bool:
        return self.db.get(RevokedToken, jti) is not None
