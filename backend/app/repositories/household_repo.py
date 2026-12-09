"""Repository for Household and HouseholdMember persistence."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.enums import HouseholdRole
from app.models.household import Household, HouseholdMember
from app.models.inventory import InventoryObject


class HouseholdRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, household_id: str) -> Household | None:
        return self.db.get(Household, household_id)

    def get_by_invite_code(self, invite_code: str) -> Household | None:
        stmt = select(Household).where(Household.invite_code == invite_code.strip().upper())
        return self.db.scalar(stmt)

    def list_for_user(self, user_id: str) -> list[Household]:
        stmt = (
            select(Household)
            .join(HouseholdMember, HouseholdMember.household_id == Household.id)
            .where(HouseholdMember.user_id == user_id)
            .order_by(Household.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def create(
        self,
        *,
        name: str,
        description: str | None,
        invite_code: str,
        created_by: str,
    ) -> Household:
        household = Household(
            name=name.strip(),
            description=description.strip() if description else None,
            invite_code=invite_code,
            created_by=created_by,
        )
        self.db.add(household)
        self.db.flush()
        self.db.refresh(household)
        return household

    def get_membership(self, household_id: str, user_id: str) -> HouseholdMember | None:
        stmt = (
            select(HouseholdMember)
            .options(joinedload(HouseholdMember.user))
            .where(
                HouseholdMember.household_id == household_id,
                HouseholdMember.user_id == user_id,
            )
        )
        return self.db.scalar(stmt)

    def get_member_by_id(self, household_id: str, member_id: str) -> HouseholdMember | None:
        stmt = (
            select(HouseholdMember)
            .options(joinedload(HouseholdMember.user))
            .where(
                HouseholdMember.id == member_id,
                HouseholdMember.household_id == household_id,
            )
        )
        return self.db.scalar(stmt)

    def list_members(self, household_id: str) -> list[HouseholdMember]:
        stmt = (
            select(HouseholdMember)
            .options(joinedload(HouseholdMember.user))
            .where(HouseholdMember.household_id == household_id)
            .order_by(HouseholdMember.joined_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def add_member(self, household_id: str, user_id: str, role: HouseholdRole) -> HouseholdMember:
        member = HouseholdMember(household_id=household_id, user_id=user_id, role=role.value)
        self.db.add(member)
        self.db.flush()
        return self.get_member_by_id(household_id, member.id)  # type: ignore[return-value]

    def update_member_role(self, member: HouseholdMember, role: HouseholdRole) -> HouseholdMember:
        member.role = role.value
        self.db.add(member)
        self.db.flush()
        self.db.refresh(member)
        return member

    def remove_member(self, member: HouseholdMember) -> None:
        self.db.delete(member)
        self.db.flush()

    def count_members(self, household_id: str) -> int:
        stmt = select(func.count(HouseholdMember.id)).where(
            HouseholdMember.household_id == household_id
        )
        return int(self.db.scalar(stmt) or 0)

    def count_owners(self, household_id: str) -> int:
        stmt = select(func.count(HouseholdMember.id)).where(
            HouseholdMember.household_id == household_id,
            HouseholdMember.role == HouseholdRole.OWNER.value,
        )
        return int(self.db.scalar(stmt) or 0)

    def count_active_objects(self, household_id: str) -> int:
        stmt = select(func.count(InventoryObject.id)).where(
            InventoryObject.household_id == household_id,
            InventoryObject.is_archived.is_(False),
        )
        return int(self.db.scalar(stmt) or 0)
