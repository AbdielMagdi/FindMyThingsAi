"""Hierarchical storage location service with cycle validation and path resolution."""
from sqlalchemy.orm import Session

from app.core.dependencies import ensure_household_access
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.enums import HouseholdRole, LocationType
from app.models.location import Location
from app.models.user import User
from app.repositories.location_repo import LocationRepository
from app.schemas.location import CreateLocationRequest, LocationOut, UpdateLocationRequest


class LocationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.locations = LocationRepository(db)

    def build_path_map(self, household_id: str) -> dict[str, str]:
        """Compute full hierarchical paths (e.g. 'Home > Bedroom > Wardrobe > Top Shelf')."""
        all_locs = self.locations.list_by_household(household_id)
        by_id = {loc.id: loc for loc in all_locs}
        cache: dict[str, str] = {}

        def resolve(loc_id: str, seen: set[str]) -> str:
            if loc_id in cache:
                return cache[loc_id]
            loc = by_id.get(loc_id)
            if loc is None:
                return "Unknown Location"
            if loc.parent_id and loc.parent_id in by_id and loc.parent_id not in seen:
                parent_path = resolve(loc.parent_id, seen | {loc_id})
                path = f"{parent_path} > {loc.name}"
            else:
                path = loc.name
            cache[loc_id] = path
            return path

        for loc in all_locs:
            resolve(loc.id, set())
        return cache

    def get_full_path(self, household_id: str, location_id: str) -> str:
        return self.build_path_map(household_id).get(location_id, "Unknown Location")

    def get_hierarchy(self, user: User, household_id: str) -> list[LocationOut]:
        ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)
        all_locs = self.locations.list_by_household(household_id)
        counts = self.locations.count_objects_by_location(household_id)
        path_map = self.build_path_map(household_id)

        nodes: dict[str, LocationOut] = {}
        for loc in all_locs:
            nodes[loc.id] = LocationOut(
                id=loc.id,
                household_id=loc.household_id,
                parent_id=loc.parent_id,
                name=loc.name,
                location_type=LocationType(loc.location_type),
                description=loc.description,
                image_url=loc.image_url,
                object_count=counts.get(loc.id, 0),
                full_path=path_map.get(loc.id, loc.name),
                children=[],
                created_at=loc.created_at,
                updated_at=loc.updated_at,
            )

        roots: list[LocationOut] = []
        for loc in all_locs:
            node = nodes[loc.id]
            if loc.parent_id and loc.parent_id in nodes:
                nodes[loc.parent_id].children.append(node)
            else:
                roots.append(node)
        return roots

    def list_flat(self, user: User, household_id: str) -> list[LocationOut]:
        ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)
        all_locs = self.locations.list_by_household(household_id)
        counts = self.locations.count_objects_by_location(household_id)
        path_map = self.build_path_map(household_id)
        return [
            LocationOut(
                id=loc.id,
                household_id=loc.household_id,
                parent_id=loc.parent_id,
                name=loc.name,
                location_type=LocationType(loc.location_type),
                description=loc.description,
                image_url=loc.image_url,
                object_count=counts.get(loc.id, 0),
                full_path=path_map.get(loc.id, loc.name),
                children=[],
                created_at=loc.created_at,
                updated_at=loc.updated_at,
            )
            for loc in all_locs
        ]

    def get_location(self, user: User, location_id: str) -> LocationOut:
        loc = self.locations.get_by_id(location_id)
        if loc is None:
            raise NotFoundError("Location not found.")
        ensure_household_access(self.db, loc.household_id, user, HouseholdRole.VIEWER)
        counts = self.locations.count_objects_by_location(loc.household_id)
        path_map = self.build_path_map(loc.household_id)
        return LocationOut(
            id=loc.id,
            household_id=loc.household_id,
            parent_id=loc.parent_id,
            name=loc.name,
            location_type=LocationType(loc.location_type),
            description=loc.description,
            image_url=loc.image_url,
            object_count=counts.get(loc.id, 0),
            full_path=path_map.get(loc.id, loc.name),
            children=[],
            created_at=loc.created_at,
            updated_at=loc.updated_at,
        )

    def create_location(self, user: User, payload: CreateLocationRequest) -> LocationOut:
        ensure_household_access(self.db, payload.household_id, user, HouseholdRole.MEMBER)

        if payload.parent_id:
            parent = self.locations.get_in_household(payload.household_id, payload.parent_id)
            if parent is None:
                raise BadRequestError("Parent location does not exist in this household.")

        loc = self.locations.create(
            household_id=payload.household_id,
            parent_id=payload.parent_id,
            name=payload.name,
            location_type=payload.location_type.value,
            description=payload.description,
        )
        self.db.commit()
        return self.get_location(user, loc.id)

    def update_location(
        self,
        user: User,
        location_id: str,
        payload: UpdateLocationRequest,
    ) -> LocationOut:
        loc = self.locations.get_by_id(location_id)
        if loc is None:
            raise NotFoundError("Location not found.")
        ensure_household_access(self.db, loc.household_id, user, HouseholdRole.MEMBER)

        fields_set = payload.model_fields_set
        if "parent_id" in fields_set:
            new_parent_id = payload.parent_id
            if new_parent_id == loc.id:
                raise BadRequestError("A location cannot be its own parent.")
            if new_parent_id is not None:
                parent = self.locations.get_in_household(loc.household_id, new_parent_id)
                if parent is None:
                    raise BadRequestError("Parent location does not exist in this household.")
                self._assert_no_cycle(loc.household_id, loc.id, new_parent_id)
            loc.parent_id = new_parent_id

        if payload.name is not None:
            loc.name = payload.name.strip()
        if payload.location_type is not None:
            loc.location_type = payload.location_type.value
        if "description" in fields_set:
            loc.description = payload.description.strip() if payload.description else None
        if "image_url" in fields_set:
            loc.image_url = payload.image_url

        self.locations.save(loc)
        self.db.commit()
        return self.get_location(user, loc.id)

    def delete_location(self, user: User, location_id: str) -> None:
        loc = self.locations.get_by_id(location_id)
        if loc is None:
            raise NotFoundError("Location not found.")
        ensure_household_access(self.db, loc.household_id, user, HouseholdRole.ADMIN)

        subtree_ids = self._collect_subtree_ids(loc.household_id, loc.id)
        object_count = self.locations.count_objects_in_locations(subtree_ids)
        if object_count > 0:
            raise ConflictError(
                f"Cannot delete '{loc.name}' because {object_count} object(s) are still assigned to it or its sub-locations. Move or delete those objects first."
            )

        self.locations.delete(loc)
        self.db.commit()

    def _assert_no_cycle(self, household_id: str, location_id: str, candidate_parent_id: str) -> None:
        all_locs = {l.id: l for l in self.locations.list_by_household(household_id)}
        cursor: str | None = candidate_parent_id
        visited: set[str] = set()
        while cursor is not None:
            if cursor == location_id:
                raise BadRequestError("Cannot move a location inside one of its own descendants.")
            if cursor in visited:
                break
            visited.add(cursor)
            node = all_locs.get(cursor)
            cursor = node.parent_id if node else None

    def _collect_subtree_ids(self, household_id: str, root_id: str) -> list[str]:
        all_locs = self.locations.list_by_household(household_id)
        children_map: dict[str | None, list[str]] = {}
        for loc in all_locs:
            children_map.setdefault(loc.parent_id, []).append(loc.id)

        result: list[str] = []
        stack = [root_id]
        while stack:
            current = stack.pop()
            result.append(current)
            stack.extend(children_map.get(current, []))
        return result
