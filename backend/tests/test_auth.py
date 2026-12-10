"""Tests for authentication, JWT revocation on logout, and user profile endpoints."""
from fastapi.testclient import TestClient

from tests.conftest import register_and_get_headers


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["auth_mode"] == "local"
    assert body["storage_mode"] == "local"
    assert body["models_loaded"]["yolo"] is False


def test_register_login_profile_and_logout(client: TestClient) -> None:
    headers, user = register_and_get_headers(client, "alex@example.com", "Alex Rivera")
    assert user["email"] == "alex@example.com"

    # Duplicate registration fails with 409
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "alex@example.com", "password": "StrongPass123!", "full_name": "Alex"},
    )
    assert dup.status_code == 409

    # Wrong password fails with 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alex@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # Valid login returns Bearer token
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "alex@example.com", "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    login_token = login.json()["tokens"]["access_token"]
    login_headers = {"Authorization": f"Bearer {login_token}"}

    # Profile GET & PATCH
    prof = client.get("/api/v1/auth/profile", headers=login_headers)
    assert prof.status_code == 200
    assert prof.json()["full_name"] == "Alex Rivera"

    patched = client.patch(
        "/api/v1/auth/profile",
        headers=login_headers,
        json={"full_name": "Alex M. Rivera"},
    )
    assert patched.status_code == 200
    assert patched.json()["full_name"] == "Alex M. Rivera"

    # Logout revokes the token immediately
    logout = client.post("/api/v1/auth/logout", headers=login_headers)
    assert logout.status_code == 200

    after_logout = client.get("/api/v1/auth/profile", headers=login_headers)
    assert after_logout.status_code == 401

    # Original registration token (different jti) still valid until logged out
    still_ok = client.get("/api/v1/auth/profile", headers=headers)
    assert still_ok.status_code == 200
