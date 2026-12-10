"""Household management and RBAC membership service."""
from sqlalchemy.orm import Session

from app.core.dependencies import ensure_household_access
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.security import generate_invite_code
from app.models.enums import HouseholdRole, ROLE_RANK
from app.models.household import Household, HouseholdMember
from app.models.user import User
from app.repositories.household_repo import HouseholdRepository
from app.repositories.user_repo import UserRepository
from app.schemas.auth import UserOut
from app.schemas.household import (
    CreateHouseholdRequest,
    HouseholdMemberOut,
    HouseholdOut,
    InviteMemberRequest,
    JoinHouseholdRequest,
    UpdateMemberRoleRequest,
)


class HouseholdService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.households = HouseholdRepository(db)
        self.users = UserRepository(db)

    def _to_household_out(self, household: Household) -> HouseholdOut:
        return HouseholdOut(
            id=household.id,
            name=household.name,
            description=household.description,
            invite_code=household.invite_code,
            created_by=household.created_by,
            member_count=self.households.count_members(household.id),
            object_count=self.households.count_active_objects(household.id),
            created_at=household.created_at,
        )

    def _to_member_out(self, member: HouseholdMember) -> HouseholdMemberOut:
        return HouseholdMemberOut(
            id=member.id,
            household_id=member.household_id,
            user_id=member.user_id,
            role=HouseholdRole(member.role),
            user=UserOut.model_validate(member.user),
            joined_at=member.joined_at,
        )

    def list_households(self, user: User) -> list[HouseholdOut]:
        items = self.households.list_for_user(user.id)
        return [self._to_household_out(h) for h in items]

    def get_household(self, user: User, household_id: str) -> HouseholdOut:
        ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)
        household = self.households.get_by_id(household_id)
        assert household is not None
        return self._to_household_out(household)

    def create_household(self, user: User, payload: CreateHouseholdRequest) -> HouseholdOut:
        invite_code = generate_invite_code()
        while self.households.get_by_invite_code(invite_code) is not None:
            invite_code = generate_invite_code()

        household = self.households.create(
            name=payload.name,
            description=payload.description,
            invite_code=invite_code,
            created_by=user.id,
        )
        self.households.add_member(household.id, user.id, HouseholdRole.OWNER)
        self.db.commit()
        return self._to_household_out(household)

    def list_members(self, user: User, household_id: str) -> list[HouseholdMemberOut]:
        ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)
        members = self.households.list_members(household_id)
        return [self._to_member_out(m) for m in members]

    def invite_member(
        self,
        user: User,
        household_id: str,
        payload: InviteMemberRequest,
    ) -> HouseholdMemberOut:
        actor = ensure_household_access(self.db, household_id, user, HouseholdRole.ADMIN)
        actor_role = HouseholdRole(actor.role)

        if payload.role in (HouseholdRole.OWNER, HouseholdRole.ADMIN) and actor_role != HouseholdRole.OWNER:
            raise ForbiddenError("Only a household owner can assign owner or admin roles.")

        target_user = self.users.get_by_email(payload.email)
        if target_user is None:
            raise NotFoundError(
                f"No registered user found for '{payload.email}'. Ask them to register first or share the invite code."
            )

        existing = self.households.get_membership(household_id, target_user.id)
        if existing is not None:
            raise ConflictError("User is already a member of this household.")

        member = self.households.add_member(household_id, target_user.id, payload.role)
        self.db.commit()
        return self._to_member_out(member)

    def update_member_role(
        self,
        user: User,
        household_id: str,
        member_id: str,
        payload: UpdateMemberRoleRequest,
    ) -> HouseholdMemberOut:
        actor = ensure_household_access(self.db, household_id, user, HouseholdRole.ADMIN)
        actor_role = HouseholdRole(actor.role)

        target = self.households.get_member_by_id(household_id, member_id)
        if target is None:
            raise NotFoundError("Household member not found.")

        target_role = HouseholdRole(target.role)
        if actor_role != HouseholdRole.OWNER:
            if target_role in (HouseholdRole.OWNER, HouseholdRole.ADMIN) or payload.role in (
                HouseholdRole.OWNER,
                HouseholdRole.ADMIN,
            ):
                raise ForbiddenError("Only a household owner can promote or modify owner/admin roles.")

        if target_role == HouseholdRole.OWNER and payload.role != HouseholdRole.OWNER:
            if self.households.count_owners(household_id) <= 1:
                raise BadRequestError("Cannot demote the last owner of a household.")

        updated = self.households.update_member_role(target, payload.role)
        self.db.commit()
        return self._to_member_out(updated)

    def remove_member(self, user: User, household_id: str, member_id: str) -> None:
        actor = ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)
        actor_role = HouseholdRole(actor.role)

        target = self.households.get_member_by_id(household_id, member_id)
        if target is None:
            raise NotFoundError("Household member not found.")

        target_role = HouseholdRole(target.role)
        is_self = target.user_id == user.id

        if not is_self:
            if ROLE_RANK[actor_role] < ROLE_RANK[HouseholdRole.ADMIN]:
                raise ForbiddenError("Only household admins or owners can remove other members.")
            if ROLE_RANK[target_role] >= ROLE_RANK[actor_role] and actor_role != HouseholdRole.OWNER:
                raise ForbiddenError("You cannot remove a member with an equal or higher role.")

        if target_role == HouseholdRole.OWNER and self.households.count_owners(household_id) <= 1:
            raise BadRequestError("Cannot remove the last owner of a household.")

        self.households.remove_member(target)
        self.db.commit()

    def join_by_code(self, user: User, payload: JoinHouseholdRequest) -> HouseholdOut:
        household = self.households.get_by_invite_code(payload.invite_code)
        if household is None:
            raise NotFoundError("Invalid household invite code.")

        existing = self.households.get_membership(household.id, user.id)
        if existing is not None:
            raise ConflictError("You are already a member of this household.")

        self.households.add_member(household.id, user.id, HouseholdRole.MEMBER)
        self.db.commit()
        return self._to_household_out(household)
