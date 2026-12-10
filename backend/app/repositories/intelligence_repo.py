"""Repository for LocationObservation, SearchEvent, and ObjectAssociation."""
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.intelligence import LocationObservation, ObjectAssociation, SearchEvent
from app.models.inventory import InventoryObject


class IntelligenceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # --- Location Observations ---
    def create_observation(self, obs: LocationObservation) -> LocationObservation:
        self.db.add(obs)
        self.db.flush()
        self.db.refresh(obs)
        return obs

    def list_observations_for_object(self, object_id: str) -> list[LocationObservation]:
        stmt = (
            select(LocationObservation)
            .options(
                joinedload(LocationObservation.observed_by),
                joinedload(LocationObservation.location),
            )
            .where(LocationObservation.object_id == object_id)
            .order_by(LocationObservation.observed_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    # --- Search Events ---
    def create_search_event(self, event: SearchEvent) -> SearchEvent:
        self.db.add(event)
        self.db.flush()
        self.db.refresh(event)
        return event

    def list_search_events(self, household_id: str, limit: int = 20) -> list[SearchEvent]:
        stmt = (
            select(SearchEvent)
            .where(SearchEvent.household_id == household_id)
            .order_by(SearchEvent.created_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    def get_recent_user_search_events(
        self, household_id: str, user_id: str, limit: int = 5
    ) -> list[SearchEvent]:
        stmt = (
            select(SearchEvent)
            .where(
                SearchEvent.household_id == household_id,
                SearchEvent.user_id == user_id,
                SearchEvent.top_object_id.is_not(None),
            )
            .order_by(SearchEvent.created_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    # --- Object Associations ---
    def get_association(
        self, household_id: str, source_object_id: str, related_object_id: str
    ) -> ObjectAssociation | None:
        stmt = select(ObjectAssociation).where(
            ObjectAssociation.household_id == household_id,
            ObjectAssociation.source_object_id == source_object_id,
            ObjectAssociation.related_object_id == related_object_id,
        )
        return self.db.scalar(stmt)

    def save_association(self, assoc: ObjectAssociation) -> ObjectAssociation:
        self.db.add(assoc)
        self.db.flush()
        self.db.refresh(assoc)
        return assoc

    def list_associations_for_object(
        self, household_id: str, source_object_id: str, limit: int = 10
    ) -> list[ObjectAssociation]:
        stmt = (
            select(ObjectAssociation)
            .options(
                joinedload(ObjectAssociation.source_object),
                joinedload(ObjectAssociation.related_object).selectinload(InventoryObject.images),
                joinedload(ObjectAssociation.related_object).selectinload(InventoryObject.observations),
                joinedload(ObjectAssociation.related_object).selectinload(InventoryObject.location),
            )
            .where(
                ObjectAssociation.household_id == household_id,
                ObjectAssociation.source_object_id == source_object_id,
            )
            .order_by(ObjectAssociation.strength_score.desc(), ObjectAssociation.updated_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    def list_associations_for_household(
        self, household_id: str, limit: int = 20
    ) -> list[ObjectAssociation]:
        stmt = (
            select(ObjectAssociation)
            .options(
                joinedload(ObjectAssociation.source_object),
                joinedload(ObjectAssociation.related_object).selectinload(InventoryObject.images),
                joinedload(ObjectAssociation.related_object).selectinload(InventoryObject.observations),
                joinedload(ObjectAssociation.related_object).selectinload(InventoryObject.location),
            )
            .where(ObjectAssociation.household_id == household_id)
            .order_by(ObjectAssociation.strength_score.desc(), ObjectAssociation.updated_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())
