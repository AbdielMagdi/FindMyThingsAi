"""Inventory Object CRUD, image metadata upload, verify, and report-moved service."""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.dependencies import ensure_household_access
from app.core.exceptions import BadRequestError, NotFoundError
from app.ml.service import _try_index_object_vectors, remove_object_from_vector_index
from app.models.enums import HouseholdRole, ImageSourceType, ObservationType
from app.models.intelligence import LocationObservation
from app.models.inventory import InventoryObject, ObjectImage
from app.models.user import User
from app.repositories.intelligence_repo import IntelligenceRepository
from app.repositories.location_repo import LocationRepository
from app.repositories.object_repo import ObjectRepository
from app.schemas.object import (
    BoundingBox,
    InventoryObjectOut,
    ObjectImageOut,
    RegisterObjectRequest,
    ReportObjectMovedRequest,
    UpdateObjectRequest,
    VerifyObjectLocationRequest,
)
from app.services.association_service import AssociationService
from app.services.freshness_service import FreshnessService
from app.services.location_service import LocationService
from app.services.storage_service import StorageService


class ObjectService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.objects = ObjectRepository(db)
        self.locations = LocationRepository(db)
        self.intel = IntelligenceRepository(db)
        self.location_service = LocationService(db)
        self.freshness_service = FreshnessService()
        self.association_service = AssociationService(db)
        self.storage = StorageService()

    def _serialize(self, obj: InventoryObject, path_map: dict[str, str] | None = None) -> InventoryObjectOut:
        paths = path_map or self.location_service.build_path_map(obj.household_id)
        return self.freshness_service.serialize_object(
            obj,
            paths.get(obj.location_id, "Unknown Location"),
        )

    def list_objects(
        self,
        *,
        user: User,
        household_id: str,
        location_id: str | None = None,
        category: str | None = None,
        freshness_status: str | None = None,
        include_archived: bool = False,
        documents_only: bool = False,
        search: str | None = None,
    ) -> list[InventoryObjectOut]:
        ensure_household_access(self.db, household_id, user, HouseholdRole.VIEWER)
        rows = self.objects.list_filtered(
            household_id=household_id,
            location_id=location_id,
            category=category,
            include_archived=include_archived,
            documents_only=documents_only,
            search=search,
        )
        paths = self.location_service.build_path_map(household_id)
        serialized = [self._serialize(obj, paths) for obj in rows]
        if freshness_status:
            serialized = [item for item in serialized if item.freshness.status.value == freshness_status]
        return serialized

    def get_object(self, user: User, object_id: str) -> InventoryObjectOut:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.VIEWER)
        return self._serialize(obj)

    def register_object(
        self,
        *,
        user: User,
        payload: RegisterObjectRequest,
        image_bytes: bytes | None = None,
        image_content_type: str | None = None,
        image_filename: str | None = None,
    ) -> InventoryObjectOut:
        ensure_household_access(self.db, payload.household_id, user, HouseholdRole.MEMBER)

        location = self.locations.get_in_household(payload.household_id, payload.location_id)
        if location is None:
            raise BadRequestError("Confirmed storage location does not exist in this household.")

        now = datetime.now(timezone.utc)
        ocr_text = (
            payload.ocr_extracted_text
            if (payload.store_ocr_text or payload.is_document) and payload.ocr_extracted_text
            else None
        )

        obj = InventoryObject(
            household_id=payload.household_id,
            location_id=payload.location_id,
            name=payload.name.strip(),
            category=payload.category.strip(),
            description=payload.description.strip() if payload.description else None,
            color=payload.color.strip() if payload.color else None,
            brand=payload.brand.strip() if payload.brand else None,
            tags=[t.strip() for t in payload.tags if t.strip()],
            quantity=payload.quantity,
            is_archived=False,
            is_document=payload.is_document,
            ocr_extracted_text=ocr_text,
            ocr_redacted=bool(ocr_text and "[REDACTED" in ocr_text),
            last_verified_at=now,
            created_by=user.id,
        )
        obj = self.objects.create(obj)

        reference_image_url: str | None = None
        source_type = (
            ImageSourceType.DOCUMENT.value
            if payload.is_document
            else (ImageSourceType.CROP.value if payload.bbox else ImageSourceType.CAMERA.value)
        )

        if image_bytes is not None:
            ct, ext = self.storage.validate_image(image_bytes, image_content_type, image_filename)
            storage_path = self.storage.build_object_image_path(
                household_id=payload.household_id,
                object_id=obj.id,
                ext=ext,
            )
            stored = self.storage.upload_image(
                data=image_bytes,
                storage_path=storage_path,
                content_type=ct,
            )
            self.objects.add_image(
                ObjectImage(
                    object_id=obj.id,
                    storage_path=stored.storage_path,
                    image_url=stored.image_url,
                    thumbnail_url=stored.thumbnail_url,
                    is_primary=True,
                    bbox=payload.bbox.model_dump() if payload.bbox else None,
                    source_type=source_type,
                    captured_at=now,
                )
            )
            reference_image_url = stored.image_url
        elif payload.image_url:
            self.objects.add_image(
                ObjectImage(
                    object_id=obj.id,
                    storage_path=f"external://{obj.id}",
                    image_url=payload.image_url,
                    thumbnail_url=payload.image_url,
                    is_primary=True,
                    bbox=payload.bbox.model_dump() if payload.bbox else None,
                    source_type=source_type,
                    captured_at=now,
                )
            )
            reference_image_url = payload.image_url

        self.intel.create_observation(
            LocationObservation(
                object_id=obj.id,
                location_id=obj.location_id,
                observed_by_user_id=user.id,
                observation_type=ObservationType.REGISTERED.value,
                confidence=payload.detection_confidence,
                note="Object registered and initial location confirmed.",
                reference_image_url=reference_image_url,
                observed_at=now,
            )
        )

        self.association_service.record_co_location(
            household_id=obj.household_id,
            object_id=obj.id,
            location_id=obj.location_id,
        )

        self.db.commit()
        refreshed = self.objects.get_by_id(obj.id)
        assert refreshed is not None
        path_map = self.location_service.build_path_map(refreshed.household_id)
        primary_img_id = refreshed.images[0].id if refreshed.images else None
        _try_index_object_vectors(
            obj=refreshed,
            location_path=path_map.get(refreshed.location_id, "Unknown Location"),
            image_bytes=image_bytes,
            image_id=primary_img_id,
        )
        return self._serialize(refreshed, path_map)

    def update_object(
        self,
        user: User,
        object_id: str,
        payload: UpdateObjectRequest,
    ) -> InventoryObjectOut:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.MEMBER)

        old_location_id = obj.location_id
        fields_set = payload.model_fields_set

        if payload.location_id is not None and payload.location_id != obj.location_id:
            target_loc = self.locations.get_in_household(obj.household_id, payload.location_id)
            if target_loc is None:
                raise BadRequestError("Target location does not exist in this household.")
            obj.location_id = payload.location_id

        if payload.name is not None:
            obj.name = payload.name.strip()
        if payload.category is not None:
            obj.category = payload.category.strip()
        if "description" in fields_set:
            obj.description = payload.description.strip() if payload.description else None
        if "color" in fields_set:
            obj.color = payload.color.strip() if payload.color else None
        if "brand" in fields_set:
            obj.brand = payload.brand.strip() if payload.brand else None
        if payload.tags is not None:
            obj.tags = [t.strip() for t in payload.tags if t.strip()]
        if payload.quantity is not None:
            obj.quantity = payload.quantity
        if payload.is_archived is not None:
            obj.is_archived = payload.is_archived

        now = datetime.now(timezone.utc)
        if obj.location_id != old_location_id:
            obj.last_verified_at = now
            self.intel.create_observation(
                LocationObservation(
                    object_id=obj.id,
                    location_id=obj.location_id,
                    observed_by_user_id=user.id,
                    observation_type=ObservationType.MANUAL_UPDATE.value,
                    note="Location updated via object edit.",
                    observed_at=now,
                )
            )
            self.association_service.record_co_location(
                household_id=obj.household_id,
                object_id=obj.id,
                location_id=obj.location_id,
            )

        updated = self.objects.save(obj)
        self.db.commit()
        path_map = self.location_service.build_path_map(updated.household_id)
        _try_index_object_vectors(
            obj=updated,
            location_path=path_map.get(updated.location_id, "Unknown Location"),
        )
        return self._serialize(updated, path_map)

    def archive_object(self, user: User, object_id: str) -> None:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.MEMBER)
        obj.is_archived = True
        self.objects.save(obj)
        self.db.commit()
        remove_object_from_vector_index(obj.id)

    def delete_object(self, user: User, object_id: str) -> None:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.ADMIN)
        storage_paths = [img.storage_path for img in obj.images]
        deleted_id = obj.id
        self.objects.delete(obj)
        self.db.commit()
        remove_object_from_vector_index(deleted_id)
        for path in storage_paths:
            self.storage.delete_image(path)

    def verify_location(
        self,
        user: User,
        object_id: str,
        payload: VerifyObjectLocationRequest,
    ) -> InventoryObjectOut:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.MEMBER)

        if payload.location_id:
            target_loc = self.locations.get_in_household(obj.household_id, payload.location_id)
            if target_loc is None:
                raise BadRequestError("Verification location does not exist in this household.")
            obj.location_id = payload.location_id

        now = datetime.now(timezone.utc)
        obj.last_verified_at = now
        self.intel.create_observation(
            LocationObservation(
                object_id=obj.id,
                location_id=obj.location_id,
                observed_by_user_id=user.id,
                observation_type=ObservationType.CONFIRMED.value,
                note=payload.note or "Location confirmed by household member.",
                reference_image_url=payload.reference_image_url,
                observed_at=now,
            )
        )
        self.association_service.record_co_location(
            household_id=obj.household_id,
            object_id=obj.id,
            location_id=obj.location_id,
        )
        updated = self.objects.save(obj)
        self.db.commit()
        path_map = self.location_service.build_path_map(updated.household_id)
        _try_index_object_vectors(
            obj=updated,
            location_path=path_map.get(updated.location_id, "Unknown Location"),
        )
        return self._serialize(updated, path_map)

    def report_moved(
        self,
        user: User,
        object_id: str,
        payload: ReportObjectMovedRequest,
    ) -> InventoryObjectOut:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.MEMBER)

        now = datetime.now(timezone.utc)
        if payload.new_location_id:
            target_loc = self.locations.get_in_household(obj.household_id, payload.new_location_id)
            if target_loc is None:
                raise BadRequestError("Destination location does not exist in this household.")
            obj.location_id = payload.new_location_id
            obj.last_verified_at = now
            self.intel.create_observation(
                LocationObservation(
                    object_id=obj.id,
                    location_id=obj.location_id,
                    observed_by_user_id=user.id,
                    observation_type=ObservationType.MOVED.value,
                    note=payload.note or "Moved to a new confirmed storage location.",
                    reference_image_url=payload.reference_image_url,
                    observed_at=now,
                )
            )
            # Also add a confirmation observation at the new location so freshness reflects verified move
            self.intel.create_observation(
                LocationObservation(
                    object_id=obj.id,
                    location_id=obj.location_id,
                    observed_by_user_id=user.id,
                    observation_type=ObservationType.CONFIRMED.value,
                    note="New location confirmed after move.",
                    observed_at=now,
                )
            )
            self.association_service.record_co_location(
                household_id=obj.household_id,
                object_id=obj.id,
                location_id=obj.location_id,
            )
        else:
            # No destination yet — record 'moved' at last known location so freshness marks possibly_moved
            self.intel.create_observation(
                LocationObservation(
                    object_id=obj.id,
                    location_id=obj.location_id,
                    observed_by_user_id=user.id,
                    observation_type=ObservationType.MOVED.value,
                    note=payload.note or "Reported as moved; new location not yet confirmed.",
                    reference_image_url=payload.reference_image_url,
                    observed_at=now,
                )
            )

        updated = self.objects.save(obj)
        self.db.commit()
        path_map = self.location_service.build_path_map(updated.household_id)
        _try_index_object_vectors(
            obj=updated,
            location_path=path_map.get(updated.location_id, "Unknown Location"),
        )
        return self._serialize(updated, path_map)

    def add_image(
        self,
        *,
        user: User,
        object_id: str,
        image_bytes: bytes,
        content_type: str | None,
        filename: str | None,
        is_primary: bool = False,
        source_type: ImageSourceType = ImageSourceType.CAMERA,
        bbox: BoundingBox | None = None,
    ) -> ObjectImageOut:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.MEMBER)

        ct, ext = self.storage.validate_image(image_bytes, content_type, filename)
        storage_path = self.storage.build_object_image_path(
            household_id=obj.household_id,
            object_id=obj.id,
            ext=ext,
        )
        stored = self.storage.upload_image(data=image_bytes, storage_path=storage_path, content_type=ct)
        img = self.objects.add_image(
            ObjectImage(
                object_id=obj.id,
                storage_path=stored.storage_path,
                image_url=stored.image_url,
                thumbnail_url=stored.thumbnail_url,
                is_primary=is_primary or (len(obj.images) == 0),
                bbox=bbox.model_dump() if bbox else None,
                source_type=source_type.value,
                captured_at=datetime.now(timezone.utc),
            )
        )
        self.db.commit()
        path_map = self.location_service.build_path_map(obj.household_id)
        _try_index_object_vectors(
            obj=obj,
            location_path=path_map.get(obj.location_id, "Unknown Location"),
            image_bytes=image_bytes,
            image_id=img.id,
        )
        return ObjectImageOut(
            id=img.id,
            object_id=img.object_id,
            storage_path=img.storage_path,
            image_url=img.image_url,
            thumbnail_url=img.thumbnail_url,
            is_primary=img.is_primary,
            bbox=BoundingBox(**img.bbox) if isinstance(img.bbox, dict) else None,
            source_type=ImageSourceType(img.source_type),
            captured_at=img.captured_at,
        )

    def delete_image(self, user: User, object_id: str, image_id: str) -> None:
        obj = self.objects.get_by_id(object_id)
        if obj is None:
            raise NotFoundError("Inventory object not found.")
        ensure_household_access(self.db, obj.household_id, user, HouseholdRole.MEMBER)

        img = self.objects.get_image(object_id, image_id)
        if img is None:
            raise NotFoundError("Object image not found.")

        storage_path = img.storage_path
        self.objects.delete_image(img)
        self.db.commit()
        self.storage.delete_image(storage_path)
