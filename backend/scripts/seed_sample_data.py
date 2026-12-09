"""Seed reproducible sample household, hierarchical locations, objects, and history.

Usage:
    cd backend
    python -m scripts.seed_sample_data
"""
from datetime import datetime, timedelta, timezone

from app.core.security import generate_invite_code, hash_password
from app.database.init_db import init_db
from app.database.session import SessionLocal
from app.models import (
    Household,
    HouseholdMember,
    HouseholdRole,
    InventoryObject,
    Location,
    LocationObservation,
    LocationType,
    ObservationType,
    User,
)
from app.services.association_service import AssociationService


def seed() -> None:
    init_db()
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == "demo@findmythings.ai").first()
        if existing is not None:
            print("Sample dataset already seeded for demo@findmythings.ai.")
            return

        owner = User(
            email="demo@findmythings.ai",
            full_name="Aarav Sharma",
            password_hash=hash_password("DemoPass123!"),
        )
        member = User(
            email="maya@findmythings.ai",
            full_name="Maya Sharma",
            password_hash=hash_password("DemoPass123!"),
        )
        db.add_all([owner, member])
        db.flush()

        household = Household(
            name="Sharma Residence",
            description="Shared apartment inventory",
            invite_code=generate_invite_code(),
            created_by=owner.id,
        )
        db.add(household)
        db.flush()

        db.add_all(
            [
                HouseholdMember(household_id=household.id, user_id=owner.id, role=HouseholdRole.OWNER.value),
                HouseholdMember(household_id=household.id, user_id=member.id, role=HouseholdRole.MEMBER.value),
            ]
        )

        # Hierarchical storage tree
        home = Location(household_id=household.id, name="Home", location_type=LocationType.HOME.value)
        db.add(home)
        db.flush()

        bedroom = Location(household_id=household.id, parent_id=home.id, name="Bedroom", location_type=LocationType.ROOM.value)
        kitchen = Location(household_id=household.id, parent_id=home.id, name="Kitchen", location_type=LocationType.ROOM.value)
        db.add_all([bedroom, kitchen])
        db.flush()

        study_table = Location(household_id=household.id, parent_id=bedroom.id, name="Study Table", location_type=LocationType.FURNITURE.value)
        wardrobe = Location(household_id=household.id, parent_id=bedroom.id, name="Wardrobe", location_type=LocationType.FURNITURE.value)
        cabinet = Location(household_id=household.id, parent_id=kitchen.id, name="Storage Cabinet", location_type=LocationType.FURNITURE.value)
        db.add_all([study_table, wardrobe, cabinet])
        db.flush()

        drawer1 = Location(household_id=household.id, parent_id=study_table.id, name="Drawer 1", location_type=LocationType.DRAWER.value)
        top_shelf = Location(household_id=household.id, parent_id=wardrobe.id, name="Top Shelf", location_type=LocationType.SHELF.value)
        db.add_all([drawer1, top_shelf])
        db.flush()

        now = datetime.now(timezone.utc)
        items = [
            InventoryObject(
                household_id=household.id,
                location_id=drawer1.id,
                name="USB-C Laptop Charger",
                category="Chargers & Cables",
                color="Black",
                brand="Anker",
                tags=["charger", "usb-c", "laptop"],
                last_verified_at=now - timedelta(days=1),
                created_by=owner.id,
            ),
            InventoryObject(
                household_id=household.id,
                location_id=drawer1.id,
                name="Scientific Calculator",
                category="Electronics",
                color="Black",
                brand="Casio",
                tags=["calculator", "exam"],
                last_verified_at=now - timedelta(days=15),
                created_by=owner.id,
            ),
            InventoryObject(
                household_id=household.id,
                location_id=top_shelf.id,
                name="Noise Cancelling Headphones",
                category="Audio & Media",
                color="Silver",
                brand="Sony",
                tags=["headphones", "audio"],
                last_verified_at=now - timedelta(days=35),
                created_by=member.id,
            ),
            InventoryObject(
                household_id=household.id,
                location_id=drawer1.id,
                name="Laptop Warranty Bill",
                category="Documents & Bills",
                is_document=True,
                ocr_extracted_text="Extended Warranty Valid Until Dec 2028 - Invoice #INV-2026-441",
                ocr_redacted=True,
                tags=["warranty", "laptop", "bill"],
                last_verified_at=now - timedelta(days=2),
                created_by=owner.id,
            ),
        ]
        db.add_all(items)
        db.flush()

        assoc_svc = AssociationService(db)
        for obj in items:
            db.add(
                LocationObservation(
                    object_id=obj.id,
                    location_id=obj.location_id,
                    observed_by_user_id=obj.created_by,
                    observation_type=ObservationType.REGISTERED.value,
                    note="Seeded initial registration",
                    observed_at=obj.last_verified_at,
                )
            )
            assoc_svc.record_co_location(household.id, obj.id, obj.location_id)

        db.commit()
        print("Seeded sample data successfully!")
        print("  Owner login : demo@findmythings.ai / DemoPass123!")
        print("  Member login: maya@findmythings.ai / DemoPass123!")
        print(f"  Household   : {household.name} (invite_code={household.invite_code})")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
