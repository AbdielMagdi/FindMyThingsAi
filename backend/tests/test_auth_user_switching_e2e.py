"""End-to-End Authentication, User Switching, Household Isolation & Session Persistence Tests.

Directly verifies all 6 required critical bug-fix test cases against the FastAPI backend:
- TEST 1: Register User A -> Login -> Create Household A -> Add Objects.
- TEST 2: Logout User A -> Login User B -> Verify User A's inventory is not visible.
- TEST 3: Create Household B -> Upload an image -> Run AI detection -> Save detected objects.
- TEST 4: Logout User B -> Login User A again -> Verify User A's original inventory is intact.
- TEST 5: Restart application (simulated fresh client with persisted token) -> Verify session persistence & revocation.
- TEST 6: Attempt to access another household's inventory / AI detection without membership -> Verify 403 denied.
"""
from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image

from app.ml.detection.crop_utils import encode_pil_image, load_pil_image
from app.ml.loader import unload_ml_models
from app.ml.registry import ml_registry


def _make_test_jpeg(color: tuple[int, int, int] = (40, 120, 220)) -> bytes:
    return encode_pil_image(Image.new("RGB", (240, 180), color=color), image_format="JPEG")


class _StubYoloDetector:
    model_name = "test-yolov8n.pt"

    def detect(self, image_bytes: bytes, **_kwargs: Any) -> dict[str, Any]:
        img = load_pil_image(image_bytes)
        w, h = img.size
        return {
            "model_name": self.model_name,
            "image_width": w,
            "image_height": h,
            "inference_time_ms": 9.4,
            "detection_count": 2,
            "detections": [
                {
                    "detection_id": "det-b-1",
                    "label": "Desk Lamp",
                    "raw_label": "lamp",
                    "class_id": 1,
                    "category": "Home Decor",
                    "confidence": 0.91,
                    "bbox": {"x": 0.12, "y": 0.14, "width": 0.30, "height": 0.42},
                },
                {
                    "detection_id": "det-b-2",
                    "label": "Bluetooth Speaker",
                    "raw_label": "speaker",
                    "class_id": 2,
                    "category": "Electronics",
                    "confidence": 0.88,
                    "bbox": {"x": 0.56, "y": 0.35, "width": 0.28, "height": 0.30},
                },
            ],
        }


def test_six_required_auth_and_user_switching_workflows(client: TestClient) -> None:
    try:
        ml_registry.detector = _StubYoloDetector()

        # =====================================================================
        # TEST 1: Register User A -> Login -> Create Household A -> Add Objects
        # =====================================================================
        reg_a = client.post(
            "/api/v1/auth/register",
            json={
                "email": "user.a@findmythings.ai",
                "password": "PasswordA123!",
                "full_name": "User Alpha",
            },
        )
        assert reg_a.status_code == 201, reg_a.text
        user_a_id = reg_a.json()["user"]["id"]

        # Duplicate registration rejected (no duplicate users)
        dup_a = client.post(
            "/api/v1/auth/register",
            json={
                "email": "USER.A@findmythings.ai",
                "password": "PasswordA123!",
                "full_name": "Duplicate Alpha",
            },
        )
        assert dup_a.status_code == 409

        # Invalid password rejected cleanly
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "user.a@findmythings.ai", "password": "WrongPassword!"},
        )
        assert bad_login.status_code == 401

        # Valid Login as User A
        login_a = client.post(
            "/api/v1/auth/login",
            json={"email": "user.a@findmythings.ai", "password": "PasswordA123!"},
        )
        assert login_a.status_code == 200
        token_a = login_a.json()["tokens"]["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        prof_a = client.get("/api/v1/auth/profile", headers=headers_a)
        assert prof_a.status_code == 200
        assert prof_a.json()["id"] == user_a_id
        assert prof_a.json()["email"] == "user.a@findmythings.ai"

        # User A starts with 0 households
        assert client.get("/api/v1/households", headers=headers_a).json() == []

        # Create Household A -> User A is automatically owner
        hh_a = client.post(
            "/api/v1/households",
            headers=headers_a,
            json={"name": "Household Alpha", "description": "User A private home"},
        )
        assert hh_a.status_code == 201
        hh_a_id = hh_a.json()["id"]
        assert hh_a.json()["created_by"] == user_a_id

        loc_a = client.post(
            "/api/v1/locations",
            headers=headers_a,
            json={
                "household_id": hh_a_id,
                "name": "Alpha Study Drawer",
                "location_type": "drawer",
            },
        )
        assert loc_a.status_code == 201
        loc_a_id = loc_a.json()["id"]

        obj_a1 = client.post(
            "/api/v1/objects",
            headers=headers_a,
            json={
                "household_id": hh_a_id,
                "location_id": loc_a_id,
                "name": "Alpha MacBook Charger",
                "category": "Chargers & Cables",
                "tags": ["alpha", "charger"],
            },
        )
        assert obj_a1.status_code == 201
        obj_a1_id = obj_a1.json()["id"]

        # =====================================================================
        # TEST 2: Logout User A -> Login User B -> Verify User A's inventory is NOT visible
        # =====================================================================
        logout_a = client.post("/api/v1/auth/logout", headers=headers_a)
        assert logout_a.status_code == 200

        # Old token for User A is immediately revoked!
        assert client.get("/api/v1/auth/profile", headers=headers_a).status_code == 401
        assert client.get("/api/v1/households", headers=headers_a).status_code == 401

        # Register & Login User B
        reg_b = client.post(
            "/api/v1/auth/register",
            json={
                "email": "user.b@findmythings.ai",
                "password": "PasswordB123!",
                "full_name": "User Beta",
            },
        )
        assert reg_b.status_code == 201
        user_b_id = reg_b.json()["user"]["id"]
        assert user_b_id != user_a_id

        login_b = client.post(
            "/api/v1/auth/login",
            json={"email": "user.b@findmythings.ai", "password": "PasswordB123!"},
        )
        assert login_b.status_code == 200
        token_b = login_b.json()["tokens"]["access_token"]
        headers_b = {"Authorization": f"Bearer {token_b}"}

        # User B profile is strictly User B and has ZERO households (does NOT see Household A!)
        prof_b = client.get("/api/v1/auth/profile", headers=headers_b)
        assert prof_b.status_code == 200
        assert prof_b.json()["id"] == user_b_id
        assert client.get("/api/v1/households", headers=headers_b).json() == []

        # =====================================================================
        # TEST 3: Create Household B -> Upload image -> Run AI detection -> Save detected objects
        # =====================================================================
        hh_b = client.post(
            "/api/v1/households",
            headers=headers_b,
            json={"name": "Household Beta", "description": "User B studio"},
        )
        assert hh_b.status_code == 201
        hh_b_id = hh_b.json()["id"]
        assert hh_b_id != hh_a_id
        assert hh_b.json()["created_by"] == user_b_id

        loc_b = client.post(
            "/api/v1/locations",
            headers=headers_b,
            json={
                "household_id": hh_b_id,
                "name": "Beta Shelf",
                "location_type": "shelf",
            },
        )
        assert loc_b.status_code == 201
        loc_b_id = loc_b.json()["id"]

        shelf_jpg = _make_test_jpeg((30, 180, 90))
        det_b = client.post(
            "/api/v1/ai/detect",
            headers=headers_b,
            data={"household_id": hh_b_id, "run_ocr": "false"},
            files={"file": ("beta_shelf.jpg", shelf_jpg, "image/jpeg")},
        )
        assert det_b.status_code == 200, det_b.text
        detections = det_b.json()["detections"]
        assert len(detections) == 2

        saved_b_ids: list[str] = []
        for det in detections:
            save_resp = client.post(
                "/api/v1/objects",
                headers=headers_b,
                data={
                    "metadata": json.dumps(
                        {
                            "household_id": hh_b_id,
                            "location_id": loc_b_id,
                            "name": det["label"],
                            "category": det["category"],
                            "bbox": det["bbox"],
                            "detection_confidence": det["confidence"],
                        }
                    )
                },
                files={"image": ("beta_shelf.jpg", shelf_jpg, "image/jpeg")},
            )
            assert save_resp.status_code == 201, save_resp.text
            saved_b_ids.append(save_resp.json()["id"])

        b_objects = client.get(
            "/api/v1/objects",
            headers=headers_b,
            params={"household_id": hh_b_id},
        ).json()
        assert len(b_objects) == 2
        assert {o["name"] for o in b_objects} == {"Desk Lamp", "Bluetooth Speaker"}

        # =====================================================================
        # TEST 6 (while User B is active): Access Household A without membership -> 403 DENIED
        # =====================================================================
        assert client.get(f"/api/v1/households/{hh_a_id}", headers=headers_b).status_code == 403
        assert (
            client.get(
                "/api/v1/objects",
                headers=headers_b,
                params={"household_id": hh_a_id},
            ).status_code
            == 403
        )
        assert client.get(f"/api/v1/objects/{obj_a1_id}", headers=headers_b).status_code == 403
        assert (
            client.post(
                "/api/v1/ai/detect",
                headers=headers_b,
                data={"household_id": hh_a_id},
                files={"file": ("sneak.jpg", shelf_jpg, "image/jpeg")},
            ).status_code
            == 403
        )
        # Empty household_id on AI detect rejected cleanly with 400
        assert (
            client.post(
                "/api/v1/ai/detect",
                headers=headers_b,
                data={"household_id": "   "},
                files={"file": ("empty.jpg", shelf_jpg, "image/jpeg")},
            ).status_code
            == 400
        )

        # =====================================================================
        # TEST 4: Logout User B -> Login User A again -> Verify User A's inventory is intact
        # =====================================================================
        assert client.post("/api/v1/auth/logout", headers=headers_b).status_code == 200
        assert client.get("/api/v1/auth/profile", headers=headers_b).status_code == 401

        login_a2 = client.post(
            "/api/v1/auth/login",
            json={"email": "user.a@findmythings.ai", "password": "PasswordA123!"},
        )
        assert login_a2.status_code == 200
        token_a2 = login_a2.json()["tokens"]["access_token"]
        headers_a2 = {"Authorization": f"Bearer {token_a2}"}

        # User A sees ONLY Household Alpha and ONLY their original Alpha MacBook Charger
        a_households = client.get("/api/v1/households", headers=headers_a2).json()
        assert len(a_households) == 1
        assert a_households[0]["id"] == hh_a_id

        a_objects = client.get(
            "/api/v1/objects",
            headers=headers_a2,
            params={"household_id": hh_a_id},
        ).json()
        assert len(a_objects) == 1
        assert a_objects[0]["id"] == obj_a1_id
        assert a_objects[0]["name"] == "Alpha MacBook Charger"

        # User A CANNOT access Household B or User B's objects
        assert client.get(f"/api/v1/households/{hh_b_id}", headers=headers_a2).status_code == 403
        assert client.get(f"/api/v1/objects/{saved_b_ids[0]}", headers=headers_a2).status_code == 403

        # =====================================================================
        # TEST 5: Restart application -> Valid persisted token restores profile & households
        # =====================================================================
        # Simulates frontend restart reading `token_a2` from AsyncStorage and calling /auth/profile + /households
        restored_profile = client.get("/api/v1/auth/profile", headers=headers_a2)
        assert restored_profile.status_code == 200
        assert restored_profile.json()["id"] == user_a_id

        restored_households = client.get("/api/v1/households", headers=headers_a2)
        assert restored_households.status_code == 200
        assert restored_households.json()[0]["id"] == hh_a_id
    finally:
        unload_ml_models()
