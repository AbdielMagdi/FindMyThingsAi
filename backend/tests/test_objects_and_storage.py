"""Tests for InventoryObject CRUD, multipart image upload, storage cleanup, verify, and move."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import register_and_get_headers

TINY_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


def test_object_multipart_upload_verify_move_and_cleanup(client: TestClient) -> None:
    headers, _ = register_and_get_headers(client, "inv@example.com", "Inventory Owner")
    hh_id = client.post("/api/v1/households", headers=headers, json={"name": "Studio"}).json()["id"]
    desk_id = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"household_id": hh_id, "name": "Desk Drawer", "location_type": "drawer"},
    ).json()["id"]
    shelf_id = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"household_id": hh_id, "name": "Top Shelf", "location_type": "shelf"},
    ).json()["id"]

    # Register via multipart/form-data (exact format used by mobile/src/services/api/realApi.ts)
    metadata = {
        "household_id": hh_id,
        "location_id": desk_id,
        "name": "USB-C Charger",
        "category": "Chargers & Cables",
        "color": "Black",
        "brand": "Anker",
        "tags": ["usb-c", "charger"],
        "bbox": {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.4},
    }
    reg = client.post(
        "/api/v1/objects",
        headers=headers,
        data={"metadata": json.dumps(metadata)},
        files={"image": ("charger.jpg", TINY_JPEG, "image/jpeg")},
    )
    assert reg.status_code == 201, reg.text
    obj = reg.json()
    assert obj["name"] == "USB-C Charger"
    assert len(obj["images"]) == 1
    assert obj["primary_image_url"] is not None
    assert obj["freshness"]["status"] == "recently_verified"

    storage_path = obj["images"][0]["storage_path"]
    stored_file = Path(get_settings().LOCAL_STORAGE_DIR) / storage_path
    assert stored_file.exists()

    # Upload an extra image via /{object_id}/images
    extra = client.post(
        f"/api/v1/objects/{obj['id']}/images",
        headers=headers,
        data={"is_primary": "false", "source_type": "gallery"},
        files={"file": ("angle2.jpg", TINY_JPEG, "image/jpeg")},
    )
    assert extra.status_code == 201
    extra_id = extra.json()["id"]

    # Reject non-image upload
    bad_upload = client.post(
        f"/api/v1/objects/{obj['id']}/images",
        headers=headers,
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_upload.status_code == 400

    # Delete extra image
    assert client.delete(f"/api/v1/objects/{obj['id']}/images/{extra_id}", headers=headers).status_code == 204

    # Report moved WITHOUT destination -> freshness becomes possibly_moved
    moved_unknown = client.post(
        f"/api/v1/objects/{obj['id']}/report-moved",
        headers=headers,
        json={"note": "Not in desk drawer anymore"},
    )
    assert moved_unknown.status_code == 200
    assert moved_unknown.json()["freshness"]["status"] == "possibly_moved"

    # Verify at new location -> freshness restored to recently_verified
    verified = client.post(
        f"/api/v1/objects/{obj['id']}/verify",
        headers=headers,
        json={"location_id": shelf_id, "note": "Found on top shelf"},
    )
    assert verified.status_code == 200
    assert verified.json()["location_id"] == shelf_id
    assert verified.json()["freshness"]["status"] == "recently_verified"

    # Archive & verify hidden from default list, visible with include_archived=true
    assert client.post(f"/api/v1/objects/{obj['id']}/archive", headers=headers).status_code == 204
    active_list = client.get("/api/v1/objects", headers=headers, params={"household_id": hh_id}).json()
    assert len(active_list) == 0
    all_list = client.get(
        "/api/v1/objects",
        headers=headers,
        params={"household_id": hh_id, "include_archived": "true"},
    ).json()
    assert len(all_list) == 1

    # Hard delete cleans up stored file on disk
    assert client.delete(f"/api/v1/objects/{obj['id']}", headers=headers).status_code == 204
    assert not stored_file.exists()
