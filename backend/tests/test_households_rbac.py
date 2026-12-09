"""Tests for household creation, invite codes, member invitations, and RBAC enforcement."""
from fastapi.testclient import TestClient

from tests.conftest import register_and_get_headers


def test_household_lifecycle_and_rbac(client: TestClient) -> None:
    owner_h, owner = register_and_get_headers(client, "owner@example.com", "Owner User")
    member_h, member_user = register_and_get_headers(client, "member@example.com", "Member User")
    viewer_h, _viewer = register_and_get_headers(client, "viewer@example.com", "Viewer User")

    # Owner creates household
    hh_resp = client.post(
        "/api/v1/households",
        headers=owner_h,
        json={"name": "Smart Home", "description": "Family residence"},
    )
    assert hh_resp.status_code == 201
    hh = hh_resp.json()
    hh_id = hh["id"]
    assert hh["member_count"] == 1
    assert hh["invite_code"].startswith("FMT-")

    # Member joins via invite code
    join_resp = client.post(
        "/api/v1/households/join",
        headers=member_h,
        json={"invite_code": hh["invite_code"]},
    )
    assert join_resp.status_code == 200
    assert join_resp.json()["member_count"] == 2

    # Owner invites viewer explicitly with viewer role
    inv_resp = client.post(
        f"/api/v1/households/{hh_id}/members",
        headers=owner_h,
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    assert inv_resp.status_code == 201
    viewer_member_id = inv_resp.json()["id"]
    assert inv_resp.json()["role"] == "viewer"

    # Viewer cannot create locations (requires member+)
    forbidden_loc = client.post(
        "/api/v1/locations",
        headers=viewer_h,
        json={"household_id": hh_id, "name": "Kitchen", "location_type": "room"},
    )
    assert forbidden_loc.status_code == 403

    # Member cannot invite new members (requires admin+)
    forbidden_inv = client.post(
        f"/api/v1/households/{hh_id}/members",
        headers=member_h,
        json={"email": "someone@example.com", "role": "member"},
    )
    assert forbidden_inv.status_code == 403

    # Owner promotes member to admin
    members = client.get(f"/api/v1/households/{hh_id}/members", headers=owner_h).json()
    member_rec = next(m for m in members if m["user_id"] == member_user["id"])
    owner_rec = next(m for m in members if m["user_id"] == owner["id"])

    promote = client.patch(
        f"/api/v1/households/{hh_id}/members/{member_rec['id']}",
        headers=owner_h,
        json={"role": "admin"},
    )
    assert promote.status_code == 200
    assert promote.json()["role"] == "admin"

    # Admin cannot promote viewer to owner
    blocked_promote = client.patch(
        f"/api/v1/households/{hh_id}/members/{viewer_member_id}",
        headers=member_h,
        json={"role": "owner"},
    )
    assert blocked_promote.status_code == 403

    # Last owner cannot be demoted or removed
    last_owner_demote = client.patch(
        f"/api/v1/households/{hh_id}/members/{owner_rec['id']}",
        headers=owner_h,
        json={"role": "member"},
    )
    assert last_owner_demote.status_code == 400

    last_owner_remove = client.delete(
        f"/api/v1/households/{hh_id}/members/{owner_rec['id']}",
        headers=owner_h,
    )
    assert last_owner_remove.status_code == 400

    # Admin removes viewer successfully
    rem = client.delete(
        f"/api/v1/households/{hh_id}/members/{viewer_member_id}",
        headers=member_h,
    )
    assert rem.status_code == 204
