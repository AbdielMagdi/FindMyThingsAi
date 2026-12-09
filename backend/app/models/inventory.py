"""InventoryObject and ObjectImage ORM models."""
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, GUID, JSONType, TimestampMixin, new_uuid, utcnow
from app.models.enums import ImageSourceType

if TYPE_CHECKING:
    from app.models.household import Household
    from app.models.intelligence import LocationObservation
    from app.models.location import Location


class InventoryObject(Base, TimestampMixin):
    __tablename__ = "objects"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_object_quantity_positive"),
        Index("ix_objects_household_archived", "household_id", "is_archived"),
        Index("ix_objects_household_location", "household_id", "location_id"),
        Index("ix_objects_household_category", "household_id", "category"),
        Index("ix_objects_household_name", "household_id", "name"),
    )

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    location_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("locations.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="Other", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    color: Mapped[str | None] = mapped_column(String(60), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_document: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ocr_extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr_redacted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )
    created_by: Mapped[str | None] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    household: Mapped["Household"] = relationship("Household", back_populates="objects")
    location: Mapped["Location"] = relationship("Location", back_populates="objects")
    images: Mapped[list["ObjectImage"]] = relationship(
        "ObjectImage",
        back_populates="inventory_object",
        cascade="all, delete-orphan",
        order_by="ObjectImage.captured_at.desc()",
    )
    observations: Mapped[list["LocationObservation"]] = relationship(
        "LocationObservation",
        back_populates="inventory_object",
        cascade="all, delete-orphan",
        order_by="LocationObservation.observed_at.desc()",
    )


class ObjectImage(Base):
    """Image metadata stored in PostgreSQL; binary files live in Supabase Storage."""

    __tablename__ = "object_images"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('camera', 'gallery', 'crop', 'document')",
            name="ck_object_image_source_type",
        ),
        Index("ix_object_images_object_primary", "object_id", "is_primary"),
    )

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    object_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("objects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    image_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    bbox: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(24),
        default=ImageSourceType.CAMERA.value,
        nullable=False,
    )
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )

    inventory_object: Mapped["InventoryObject"] = relationship(
        "InventoryObject",
        back_populates="images",
    )
