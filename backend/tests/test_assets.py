from typing import Any

from fastapi.testclient import TestClient


def create_asset(
    client: TestClient,
    **overrides: Any,
) -> dict[str, Any]:
    payload = {
        "device_type": "Laptop",
        "manufacturer": "Example Corp",
        "model": "ProBook 450",
        "serial_number": "SN-1001",
    }
    payload.update(overrides)
    response = client.post("/api/assets", json=payload)
    assert response.status_code == 201
    return response.json()


def test_create_asset_persists_hardware_details_and_defaults_status(
    client: TestClient,
) -> None:
    asset = create_asset(client)

    assert asset == client.get(f"/api/assets/{asset['id']}").json()
    assert asset["id"] > 0
    assert asset["device_type"] == "Laptop"
    assert asset["manufacturer"] == "Example Corp"
    assert asset["model"] == "ProBook 450"
    assert asset["serial_number"] == "SN-1001"
    assert asset["status"] == "Available"
    assert asset["created_at"]
    assert asset["updated_at"]
    assert set(asset) == {
        "id",
        "device_type",
        "manufacturer",
        "model",
        "serial_number",
        "status",
        "created_at",
        "updated_at",
    }


def test_list_assets_returns_assets_sorted_by_device_type(
    client: TestClient,
) -> None:
    first = create_asset(client, device_type="Workstation", serial_number="SN-2")
    second = create_asset(client, device_type="Desktop", serial_number="SN-1")

    response = client.get("/api/assets")

    assert response.status_code == 200
    assert [asset["id"] for asset in response.json()] == [
        second["id"],
        first["id"],
    ]


def test_get_asset_returns_404_when_asset_does_not_exist(
    client: TestClient,
) -> None:
    response = client.get("/api/assets/999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Asset not found."}


def test_patch_asset_updates_and_persists_fields(client: TestClient) -> None:
    asset = create_asset(client)

    response = client.patch(
        f"/api/assets/{asset['id']}",
        json={"model": "ProBook 460", "status": "Assigned"},
    )

    assert response.status_code == 200
    assert response.json()["model"] == "ProBook 460"
    assert response.json()["status"] == "Assigned"
    persisted_asset = client.get(f"/api/assets/{asset['id']}").json()
    assert persisted_asset["model"] == "ProBook 460"
    assert persisted_asset["status"] == "Assigned"
    assert persisted_asset["serial_number"] == "SN-1001"


def test_patch_asset_returns_404_when_asset_does_not_exist(
    client: TestClient,
) -> None:
    response = client.patch("/api/assets/999", json={"status": "Retired"})

    assert response.status_code == 404
    assert response.json() == {"detail": "Asset not found."}


def test_create_asset_rejects_duplicate_serial_number(
    client: TestClient,
) -> None:
    create_asset(client)

    response = client.post(
        "/api/assets",
        json={
            "device_type": "Desktop",
            "manufacturer": "Example Corp",
            "model": "Office Desktop",
            "serial_number": "SN-1001",
        },
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "An asset with this serial number already exists."
    }


def test_patch_asset_rejects_duplicate_serial_number(
    client: TestClient,
) -> None:
    first = create_asset(client)
    second = create_asset(client, serial_number="SN-1002")

    response = client.patch(
        f"/api/assets/{second['id']}",
        json={"serial_number": first["serial_number"]},
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "An asset with this serial number already exists."
    }


def test_create_asset_requires_hardware_fields(client: TestClient) -> None:
    payload = {
        "device_type": "Laptop",
        "manufacturer": "Example Corp",
        "model": "ProBook 450",
        "serial_number": "SN-1001",
    }

    for missing_field in payload:
        incomplete_payload = payload.copy()
        incomplete_payload.pop(missing_field)

        response = client.post("/api/assets", json=incomplete_payload)

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", missing_field]


def test_asset_endpoints_reject_blank_and_oversized_fields(
    client: TestClient,
) -> None:
    for field in ("device_type", "manufacturer", "model", "serial_number"):
        response = client.post(
            "/api/assets",
            json={
                "device_type": "Laptop",
                "manufacturer": "Example Corp",
                "model": "ProBook 450",
                "serial_number": "SN-1001",
                field: "   ",
            },
        )

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", field]

    response = client.post(
        "/api/assets",
        json={
            "device_type": "x" * 101,
            "manufacturer": "Example Corp",
            "model": "ProBook 450",
            "serial_number": "SN-1001",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "device_type"]


def test_asset_endpoints_reject_invalid_statuses(client: TestClient) -> None:
    invalid_create = client.post(
        "/api/assets",
        json={
            "device_type": "Laptop",
            "manufacturer": "Example Corp",
            "model": "ProBook 450",
            "serial_number": "SN-1001",
            "status": "In Repair",
        },
    )
    existing_asset = create_asset(client)
    invalid_update = client.patch(
        f"/api/assets/{existing_asset['id']}",
        json={"status": "In Repair"},
    )

    assert invalid_create.status_code == 422
    assert invalid_create.json()["detail"][0]["loc"] == ["body", "status"]
    assert invalid_update.status_code == 422
    assert invalid_update.json()["detail"][0]["loc"] == ["body", "status"]


def test_patch_asset_requires_at_least_one_non_null_field(
    client: TestClient,
) -> None:
    asset = create_asset(client)

    empty_update = client.patch(f"/api/assets/{asset['id']}", json={})
    null_update = client.patch(
        f"/api/assets/{asset['id']}",
        json={"manufacturer": None},
    )

    assert empty_update.status_code == 422
    assert null_update.status_code == 422


def test_asset_endpoints_are_public(client: TestClient) -> None:
    response = client.get("/api/assets")

    assert response.status_code == 200
