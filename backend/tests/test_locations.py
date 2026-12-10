"""Tests for hierarchical storage locations, full_path resolution, cycle checks, and safe deletion."""
from fastapi.testclient import TestClient

from tests.conftest import register_and_get_headers


def test_location_hierarchy_cycle_protection_and_safe_delete(client: TestClient) -> None:
    headers, _ = register_and_get_headers(client, "loc@example.com", "Loc Owner")
    hh_id = client.post("/api/v1/households", headers=headers, json={"name": "HomeBase"}).json()["id"]

    home = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"household_id": hh_id, "name": "Home", "location_type": "home"},
    ).json()
    bedroom = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"household_id": hh_id, "parent_id": home["id"], "name": "Bedroom", "location_type": "room"},
    ).json()
    table = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"household_id": hh_id, "parent_id": bedroom["id"], "name": "Study Table", "location_type": "furniture"},
    ).json()
    drawer = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"household_id": hh_id, "parent_id": table["id"], "name": "Drawer 1", "location_type": "drawer"},
    ).json()

    assert drawer["full_path"] == "Home > Bedroom > Study Table > Drawer 1"

    # Hierarchy endpoint returns nested tree
    tree = client.get("/api/v1/locations/hierarchy", headers=headers, params={"household_id": hh_id}).json()
    assert len(tree) == 1
    assert tree[0]["name"] == "Home"
    assert tree[0]["children"][0]["children"][0]["children"][0]["name"] == "Drawer 1"

    # Cycle protection: cannot move Home inside Drawer 1
    cycle = client.put(
        f"/api/v1/locations/{home['id']}",
        headers=headers,
        json={"parent_id": drawer["id"]},
    )
    assert cycle.status_code == 400

    # Register an object in Drawer 1 -> deleting Bedroom or Drawer 1 must fail with 409
    obj = client.post(
        "/api/v1/objects",
        headers=headers,
        json={
            "household_id": hh_id,
            "location_id": drawer["id"],
            "name": "Black Calculator",
            "category": "Electronics",
        },
    ).json()
    assert obj["location_path"] == "Home > Bedroom > Study Table > Drawer 1"

    blocked_delete = client.delete(f"/api/v1/locations/{bedroom['id']}", headers=headers)
    assert blocked_delete.status_code == 409

    # Delete object then delete drawer succeeds
    assert client.delete(f"/api/v1/objects/{obj['id']}", headers=headers).status_code == 204
    assert client.delete(f"/api/v1/locations/{drawer['id']}", headers=headers).status_code == 204
