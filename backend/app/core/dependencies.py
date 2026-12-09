"""FastAPI dependencies for authentication and household-level RBAC isolation."""
from dataclasses import dataclass
from typing import Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.database.session import get_db
from app.models.enums import HouseholdRole, ROLE_RANK
from app.models.household import HouseholdMember
from app.models.user import User
from app.repositories.household_repo import HouseholdRepository
from app.services.auth_service import AuthService

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    token: str
    claims: dict[str, Any]


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise UnauthorizedError("Missing Bearer authentication token.")
    auth_service = AuthService(db)
    user, claims = auth_service.resolve_user_from_token(credentials.credentials)
    return AuthContext(user=user, token=credentials.credentials, claims=claims)


def get_current_user(auth: AuthContext = Depends(get_auth_context)) -> User:
    return auth.user


def ensure_household_access(
    db: Session,
    household_id: str,
    user: User,
    min_role: HouseholdRole = HouseholdRole.VIEWER,
) -> HouseholdMember:
    """Enforce household-level data isolation and RBAC minimum role checks."""
    repo = HouseholdRepository(db)
    household = repo.get_by_id(household_id)
    if household is None:
        raise NotFoundError("Household not found.")

    membership = repo.get_membership(household_id=household_id, user_id=user.id)
    if membership is None:
        raise ForbiddenError("You do not have access to this household.")

    actual_role = HouseholdRole(membership.role)
    if ROLE_RANK[actual_role] < ROLE_RANK[min_role]:
        raise ForbiddenError(
            f"Requires household role '{min_role.value}' or higher (your role: '{actual_role.value}')."
        )
    return membership
