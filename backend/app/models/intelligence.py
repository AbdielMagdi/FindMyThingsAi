"""LocationObservation, SearchEvent, and ObjectAssociation ORM models."""
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, GUID, TimestampMixin, new_uuid, utcnow
from app.models.enums import AssociationType

if TYPE_CHECKING:
    from app.models.inventory import InventoryObject
    from app.models.location import Location
    from app.models.user import User


class LocationObservation(Base):
    """Append-only temporal record of when an object was registered, confirmed, moved, or scanned."""

    __tablename__ = "location_observations"
    __table_args__ = (
        CheckConstraint(
            "observation_type IN ('registered', 'confirmed', 'redetected', 'moved', 'missing_in_scan', 'manual_update')",
            name="ck_location_observation_type",
        ),
        Index("ix_location_observations_object_time", "object_id", "observed_at"),
        Index("ix_location_observations_location_time", "location_id", "observed_at"),
    )

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    object_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("objects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    location_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("locations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    observed_by_user_id: Mapped[str | None] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    observation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )

    inventory_object: Mapped["InventoryObject"] = relationship(
        "InventoryObject",
        back_populates="observations",
    )
    location: Mapped["Location"] = relationship("Location")
    observed_by: Mapped["User | None"] = relationship("User")


class SearchEvent(Base):
    """Logs text, image, voice, and OCR searches for analytics and co-search recommendations."""

    __tablename__ = "search_events"
    __table_args__ = (
        CheckConstraint(
            "query_type IN ('text', 'image', 'voice', 'ocr')",
            name="ck_search_event_query_type",
        ),
        Index("ix_search_events_household_time", "household_id", "created_at"),
        Index("ix_search_events_user_time", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[str | None] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    query_type: Mapped[str] = mapped_column(String(24), nullable=False)
    query_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    top_object_id: Mapped[str | None] = mapped_column(
        GUID(),
        ForeignKey("objects.id", ondelete="SET NULL"),
        nullable=True,
    )
    top_object_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )


class ObjectAssociation(Base, TimestampMixin):
    """Evidence-backed related object graph derived from real co-location & co-search records."""

    __tablename__ = "object_associations"
    __table_args__ = (
        UniqueConstraint(
            "household_id",
            "source_object_id",
            "related_object_id",
            name="uq_object_association_pair",
        ),
        CheckConstraint(
            "source_object_id <> related_object_id",
            name="ck_object_association_not_self",
        ),
        CheckConstraint(
            "association_type IN ('co_located', 'co_searched', 'both')",
            name="ck_object_association_type",
        ),
        Index("ix_object_associations_household_source", "household_id", "source_object_id"),
    )

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_object_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("objects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    related_object_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("objects.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    association_type: Mapped[str] = mapped_column(
        String(24),
        default=AssociationType.CO_LOCATED.value,
        nullable=False,
    )
    strength_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    co_location_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    co_search_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reason: Mapped[str] = mapped_column(String(512), nullable=False)

    source_object: Mapped["InventoryObject"] = relationship(
        "InventoryObject",
        foreign_keys=[source_object_id],
    )
    related_object: Mapped["InventoryObject"] = relationship(
        "InventoryObject",
        foreign_keys=[related_object_id],
    )
