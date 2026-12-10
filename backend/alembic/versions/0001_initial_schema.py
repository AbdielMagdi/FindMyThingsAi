"""Initial FindMyThings AI schema (9 core entities + revoked_tokens).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-07 22:15:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.database.base import GUID, JSONType

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("supabase_uid", sa.String(length=64), nullable=True),
        sa.Column("avatar_url", sa.String(length=1024), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_supabase_uid", "users", ["supabase_uid"], unique=True)

    op.create_table(
        "revoked_tokens",
        sa.Column("jti", sa.String(length=64), primary_key=True, nullable=False),
        sa.Column("user_id", GUID(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_revoked_tokens_user_id", "revoked_tokens", ["user_id"])

    op.create_table(
        "households",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("invite_code", sa.String(length=32), nullable=False),
        sa.Column("created_by", GUID(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_households_invite_code", "households", ["invite_code"], unique=True)

    op.create_table(
        "household_members",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("household_id", GUID(), sa.ForeignKey("households.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", GUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="member"),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("household_id", "user_id", name="uq_household_member_pair"),
        sa.CheckConstraint(
            "role IN ('owner', 'admin', 'member', 'viewer')",
            name="ck_household_member_role",
        ),
    )
    op.create_index("ix_household_members_household_id", "household_members", ["household_id"])
    op.create_index("ix_household_members_user_id", "household_members", ["user_id"])
    op.create_index(
        "ix_household_members_user_household",
        "household_members",
        ["user_id", "household_id"],
    )

    op.create_table(
        "locations",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("household_id", GUID(), sa.ForeignKey("households.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_id", GUID(), sa.ForeignKey("locations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("location_type", sa.String(length=32), nullable=False, server_default="other"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("image_url", sa.String(length=1024), nullable=True),
        sa.Column("last_scanned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "location_type IN ('home', 'room', 'furniture', 'shelf', 'drawer', 'box', 'other')",
            name="ck_location_type",
        ),
        sa.CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_location_not_self_parent"),
    )
    op.create_index("ix_locations_household_id", "locations", ["household_id"])
    op.create_index("ix_locations_parent_id", "locations", ["parent_id"])
    op.create_index("ix_locations_household_parent", "locations", ["household_id", "parent_id"])
    op.create_index("ix_locations_household_name", "locations", ["household_id", "name"])

    op.create_table(
        "objects",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("household_id", GUID(), sa.ForeignKey("households.id", ondelete="CASCADE"), nullable=False),
        sa.Column("location_id", GUID(), sa.ForeignKey("locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False, server_default="Other"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("color", sa.String(length=60), nullable=True),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column("tags", JSONType, nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_document", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("ocr_extracted_text", sa.Text(), nullable=True),
        sa.Column("ocr_redacted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", GUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity >= 1", name="ck_object_quantity_positive"),
    )
    op.create_index("ix_objects_household_id", "objects", ["household_id"])
    op.create_index("ix_objects_location_id", "objects", ["location_id"])
    op.create_index("ix_objects_household_archived", "objects", ["household_id", "is_archived"])
    op.create_index("ix_objects_household_location", "objects", ["household_id", "location_id"])
    op.create_index("ix_objects_household_category", "objects", ["household_id", "category"])
    op.create_index("ix_objects_household_name", "objects", ["household_id", "name"])

    op.create_table(
        "object_images",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("object_id", GUID(), sa.ForeignKey("objects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("storage_path", sa.String(length=512), nullable=False),
        sa.Column("image_url", sa.String(length=1024), nullable=False),
        sa.Column("thumbnail_url", sa.String(length=1024), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("bbox", JSONType, nullable=True),
        sa.Column("source_type", sa.String(length=24), nullable=False, server_default="camera"),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source_type IN ('camera', 'gallery', 'crop', 'document')",
            name="ck_object_image_source_type",
        ),
    )
    op.create_index("ix_object_images_object_id", "object_images", ["object_id"])
    op.create_index("ix_object_images_object_primary", "object_images", ["object_id", "is_primary"])

    op.create_table(
        "location_observations",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("object_id", GUID(), sa.ForeignKey("objects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("location_id", GUID(), sa.ForeignKey("locations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("observed_by_user_id", GUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("observation_type", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("reference_image_url", sa.String(length=1024), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "observation_type IN ('registered', 'confirmed', 'redetected', 'moved', 'missing_in_scan', 'manual_update')",
            name="ck_location_observation_type",
        ),
    )
    op.create_index("ix_location_observations_object_id", "location_observations", ["object_id"])
    op.create_index("ix_location_observations_location_id", "location_observations", ["location_id"])
    op.create_index("ix_location_observations_observed_by", "location_observations", ["observed_by_user_id"])
    op.create_index("ix_location_observations_object_time", "location_observations", ["object_id", "observed_at"])
    op.create_index("ix_location_observations_location_time", "location_observations", ["location_id", "observed_at"])

    op.create_table(
        "search_events",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("household_id", GUID(), sa.ForeignKey("households.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", GUID(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("query_type", sa.String(length=24), nullable=False),
        sa.Column("query_text", sa.Text(), nullable=True),
        sa.Column("result_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("top_object_id", GUID(), sa.ForeignKey("objects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("top_object_name", sa.String(length=160), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "query_type IN ('text', 'image', 'voice', 'ocr')",
            name="ck_search_event_query_type",
        ),
    )
    op.create_index("ix_search_events_household_id", "search_events", ["household_id"])
    op.create_index("ix_search_events_user_id", "search_events", ["user_id"])
    op.create_index("ix_search_events_household_time", "search_events", ["household_id", "created_at"])
    op.create_index("ix_search_events_user_time", "search_events", ["user_id", "created_at"])

    op.create_table(
        "object_associations",
        sa.Column("id", GUID(), primary_key=True, nullable=False),
        sa.Column("household_id", GUID(), sa.ForeignKey("households.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_object_id", GUID(), sa.ForeignKey("objects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("related_object_id", GUID(), sa.ForeignKey("objects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("association_type", sa.String(length=24), nullable=False, server_default="co_located"),
        sa.Column("strength_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("co_location_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("co_search_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reason", sa.String(length=512), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("household_id", "source_object_id", "related_object_id", name="uq_object_association_pair"),
        sa.CheckConstraint("source_object_id <> related_object_id", name="ck_object_association_not_self"),
        sa.CheckConstraint(
            "association_type IN ('co_located', 'co_searched', 'both')",
            name="ck_object_association_type",
        ),
    )
    op.create_index("ix_object_associations_household_id", "object_associations", ["household_id"])
    op.create_index("ix_object_associations_source_object_id", "object_associations", ["source_object_id"])
    op.create_index("ix_object_associations_related_object_id", "object_associations", ["related_object_id"])
    op.create_index(
        "ix_object_associations_household_source",
        "object_associations",
        ["household_id", "source_object_id"],
    )


def downgrade() -> None:
    op.drop_table("object_associations")
    op.drop_table("search_events")
    op.drop_table("location_observations")
    op.drop_table("object_images")
    op.drop_table("objects")
    op.drop_table("locations")
    op.drop_table("household_members")
    op.drop_table("households")
    op.drop_table("revoked_tokens")
    op.drop_table("users")
