"""Hierarchical storage Location ORM model."""
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, GUID, TimestampMixin, new_uuid
from app.models.enums import LocationType

if TYPE_CHECKING:
    from app.models.household import Household
    from app.models.inventory import InventoryObject


class Location(Base, TimestampMixin):
    __tablename__ = "locations"
    __table_args__ = (
        CheckConstraint(
            "location_type IN ('home', 'room', 'furniture', 'shelf', 'drawer', 'box', 'other')",
            name="ck_location_type",
        ),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_location_not_self_parent"),
        Index("ix_locations_household_parent", "household_id", "parent_id"),
        Index("ix_locations_household_name", "household_id", "name"),
    )

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    household_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("households.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    parent_id: Mapped[str | None] = mapped_column(
        GUID(),
        ForeignKey("locations.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    location_type: Mapped[str] = mapped_column(
        String(32),
        default=LocationType.OTHER.value,
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    last_scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    household: Mapped["Household"] = relationship("Household", back_populates="locations")
    parent: Mapped["Location | None"] = relationship(
        "Location",
        remote_side="Location.id",
        back_populates="children",
    )
    children: Mapped[list["Location"]] = relationship(
        "Location",
        back_populates="parent",
        cascade="all, delete-orphan",
    )
    objects: Mapped[list["InventoryObject"]] = relationship(
        "InventoryObject",
        back_populates="location",
    )
