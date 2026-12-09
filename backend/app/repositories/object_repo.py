"""Repository for InventoryObject and ObjectImage persistence with household isolation."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.inventory import InventoryObject, ObjectImage


class ObjectRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, object_id: str) -> InventoryObject | None:
        stmt = (
            select(InventoryObject)
            .options(
                selectinload(InventoryObject.images),
                selectinload(InventoryObject.observations),
                selectinload(InventoryObject.location),
            )
            .where(InventoryObject.id == object_id)
        )
        return self.db.scalar(stmt)

    def get_in_household(self, household_id: str, object_id: str) -> InventoryObject | None:
        stmt = (
            select(InventoryObject)
            .options(
                selectinload(InventoryObject.images),
                selectinload(InventoryObject.observations),
                selectinload(InventoryObject.location),
            )
            .where(
                InventoryObject.id == object_id,
                InventoryObject.household_id == household_id,
            )
        )
        return self.db.scalar(stmt)

    def list_filtered(
        self,
        *,
        household_id: str,
        location_id: str | None = None,
        category: str | None = None,
        include_archived: bool = False,
        documents_only: bool = False,
        search: str | None = None,
    ) -> list[InventoryObject]:
        stmt = (
            select(InventoryObject)
            .options(
                selectinload(InventoryObject.images),
                selectinload(InventoryObject.observations),
                selectinload(InventoryObject.location),
            )
            .where(InventoryObject.household_id == household_id)
        )
        if not include_archived:
            stmt = stmt.where(InventoryObject.is_archived.is_(False))
        if location_id:
            stmt = stmt.where(InventoryObject.location_id == location_id)
        if category:
            stmt = stmt.where(InventoryObject.category == category)
        if documents_only:
            stmt = stmt.where(InventoryObject.is_document.is_(True))
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    InventoryObject.name.ilike(pattern),
                    InventoryObject.category.ilike(pattern),
                    InventoryObject.description.ilike(pattern),
                    InventoryObject.brand.ilike(pattern),
                    InventoryObject.color.ilike(pattern),
                    InventoryObject.ocr_extracted_text.ilike(pattern),
                )
            )
        stmt = stmt.order_by(InventoryObject.updated_at.desc())
        return list(self.db.scalars(stmt).all())

    def list_by_location(
        self,
        household_id: str,
        location_id: str,
        *,
        exclude_object_id: str | None = None,
    ) -> list[InventoryObject]:
        stmt = (
            select(InventoryObject)
            .where(
                InventoryObject.household_id == household_id,
                InventoryObject.location_id == location_id,
                InventoryObject.is_archived.is_(False),
            )
        )
        if exclude_object_id:
            stmt = stmt.where(InventoryObject.id != exclude_object_id)
        return list(self.db.scalars(stmt).all())

    def create(self, obj: InventoryObject) -> InventoryObject:
        self.db.add(obj)
        self.db.flush()
        return self.get_by_id(obj.id)  # type: ignore[return-value]

    def save(self, obj: InventoryObject) -> InventoryObject:
        self.db.add(obj)
        self.db.flush()
        return self.get_by_id(obj.id)  # type: ignore[return-value]

    def delete(self, obj: InventoryObject) -> None:
        self.db.delete(obj)
        self.db.flush()

    def add_image(self, image: ObjectImage) -> ObjectImage:
        if image.is_primary:
            stmt = select(ObjectImage).where(
                ObjectImage.object_id == image.object_id,
                ObjectImage.is_primary.is_(True),
            )
            for existing in self.db.scalars(stmt).all():
                existing.is_primary = False
        self.db.add(image)
        self.db.flush()
        self.db.refresh(image)
        return image

    def get_image(self, object_id: str, image_id: str) -> ObjectImage | None:
        stmt = select(ObjectImage).where(
            ObjectImage.id == image_id,
            ObjectImage.object_id == object_id,
        )
        return self.db.scalar(stmt)

    def delete_image(self, image: ObjectImage) -> None:
        self.db.delete(image)
        self.db.flush()
