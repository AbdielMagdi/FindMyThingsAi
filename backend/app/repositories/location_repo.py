"""Repository for hierarchical Location persistence with household scoping."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.inventory import InventoryObject
from app.models.location import Location


class LocationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, location_id: str) -> Location | None:
        return self.db.get(Location, location_id)

    def get_in_household(self, household_id: str, location_id: str) -> Location | None:
        stmt = select(Location).where(
            Location.id == location_id,
            Location.household_id == household_id,
        )
        return self.db.scalar(stmt)

    def list_by_household(self, household_id: str) -> list[Location]:
        stmt = (
            select(Location)
            .where(Location.household_id == household_id)
            .order_by(Location.created_at.asc(), Location.name.asc())
        )
        return list(self.db.scalars(stmt).all())

    def count_by_household(self, household_id: str) -> int:
        stmt = select(func.count(Location.id)).where(Location.household_id == household_id)
        return int(self.db.scalar(stmt) or 0)

    def count_objects_by_location(self, household_id: str) -> dict[str, int]:
        stmt = (
            select(InventoryObject.location_id, func.count(InventoryObject.id))
            .where(
                InventoryObject.household_id == household_id,
                InventoryObject.is_archived.is_(False),
            )
            .group_by(InventoryObject.location_id)
        )
        return {loc_id: int(cnt) for loc_id, cnt in self.db.execute(stmt).all()}

    def count_objects_in_locations(self, location_ids: list[str]) -> int:
        if not location_ids:
            return 0
        stmt = select(func.count(InventoryObject.id)).where(
            InventoryObject.location_id.in_(location_ids)
        )
        return int(self.db.scalar(stmt) or 0)

    def create(
        self,
        *,
        household_id: str,
        parent_id: str | None,
        name: str,
        location_type: str,
        description: str | None,
    ) -> Location:
        loc = Location(
            household_id=household_id,
            parent_id=parent_id,
            name=name.strip(),
            location_type=location_type,
            description=description.strip() if description else None,
        )
        self.db.add(loc)
        self.db.flush()
        self.db.refresh(loc)
        return loc

    def save(self, location: Location) -> Location:
        self.db.add(location)
        self.db.flush()
        self.db.refresh(location)
        return location

    def delete(self, location: Location) -> None:
        self.db.delete(location)
        self.db.flush()
