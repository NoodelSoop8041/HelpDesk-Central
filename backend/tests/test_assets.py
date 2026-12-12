from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import User
from app.security import create_access_token, get_jwt_settings


@pytest.fixture
def authenticated_client(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-hardware-assets-jwt-secret")
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30")

    with SessionLocal() as session:
        user = User(
            full_name="Inventory Employee",
            email="inventory.employee@example.com",
            hashed_password="test-hash",
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        access_token = create_access_token(user.id, get_jwt_settings())

    client.headers["Authorization"] = f"Bearer {access_token}"
    return client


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
    authenticated_client: TestClient,
) -> None:
    asset = create_asset(authenticated_client)

    assert asset == authenticated_client.get(
        f"/api/assets/{asset['id']}"
    ).json()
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
    authenticated_client: TestClient,
) -> None:
    first = create_asset(
        authenticated_client,
        device_type="Workstation",
        serial_number="SN-2",
    )
    second = create_asset(
        authenticated_client,
        device_type="Desktop",
        serial_number="SN-1",
    )

    response = authenticated_client.get("/api/assets")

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


def test_patch_asset_updates_and_persists_fields(
    authenticated_client: TestClient,
) -> None:
    asset = create_asset(authenticated_client)

    response = authenticated_client.patch(
        f"/api/assets/{asset['id']}",
        json={"model": "ProBook 460", "status": "Assigned"},
    )

    assert response.status_code == 200
    assert response.json()["model"] == "ProBook 460"
    assert response.json()["status"] == "Assigned"
    persisted_asset = authenticated_client.get(
        f"/api/assets/{asset['id']}"
    ).json()
    assert persisted_asset["model"] == "ProBook 460"
    assert persisted_asset["status"] == "Assigned"
    assert persisted_asset["serial_number"] == "SN-1001"


def test_patch_asset_returns_404_when_asset_does_not_exist(
    authenticated_client: TestClient,
) -> None:
    response = authenticated_client.patch(
        "/api/assets/999",
        json={"status": "Retired"},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Asset not found."}


def test_create_asset_rejects_duplicate_serial_number(
    authenticated_client: TestClient,
) -> None:
    create_asset(authenticated_client)

    response = authenticated_client.post(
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
    authenticated_client: TestClient,
) -> None:
    first = create_asset(authenticated_client)
    second = create_asset(authenticated_client, serial_number="SN-1002")

    response = authenticated_client.patch(
        f"/api/assets/{second['id']}",
        json={"serial_number": first["serial_number"]},
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "An asset with this serial number already exists."
    }


def test_create_asset_requires_hardware_fields(
    authenticated_client: TestClient,
) -> None:
    payload = {
        "device_type": "Laptop",
        "manufacturer": "Example Corp",
        "model": "ProBook 450",
        "serial_number": "SN-1001",
    }

    for missing_field in payload:
        incomplete_payload = payload.copy()
        incomplete_payload.pop(missing_field)

        response = authenticated_client.post(
            "/api/assets",
            json=incomplete_payload,
        )

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", missing_field]


def test_asset_endpoints_reject_blank_and_oversized_fields(
    authenticated_client: TestClient,
) -> None:
    for field in ("device_type", "manufacturer", "model", "serial_number"):
        response = authenticated_client.post(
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

    response = authenticated_client.post(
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


def test_asset_endpoints_reject_invalid_statuses(
    authenticated_client: TestClient,
) -> None:
    invalid_create = authenticated_client.post(
        "/api/assets",
        json={
            "device_type": "Laptop",
            "manufacturer": "Example Corp",
            "model": "ProBook 450",
            "serial_number": "SN-1001",
            "status": "In Repair",
        },
    )
    existing_asset = create_asset(authenticated_client)
    invalid_update = authenticated_client.patch(
        f"/api/assets/{existing_asset['id']}",
        json={"status": "In Repair"},
    )

    assert invalid_create.status_code == 422
    assert invalid_create.json()["detail"][0]["loc"] == ["body", "status"]
    assert invalid_update.status_code == 422
    assert invalid_update.json()["detail"][0]["loc"] == ["body", "status"]


def test_patch_asset_requires_at_least_one_non_null_field(
    authenticated_client: TestClient,
) -> None:
    asset = create_asset(authenticated_client)

    empty_update = authenticated_client.patch(
        f"/api/assets/{asset['id']}",
        json={},
    )
    null_update = authenticated_client.patch(
        f"/api/assets/{asset['id']}",
        json={"manufacturer": None},
    )

    assert empty_update.status_code == 422
    assert null_update.status_code == 422


def test_asset_read_endpoints_are_public(client: TestClient) -> None:
    response = client.get("/api/assets")

    assert response.status_code == 200


def test_asset_write_endpoints_require_authentication(
    client: TestClient,
) -> None:
    payload = {
        "device_type": "Laptop",
        "manufacturer": "Example Corp",
        "model": "ProBook 450",
        "serial_number": "SN-1001",
    }

    create_response = client.post("/api/assets", json=payload)
    update_response = client.patch("/api/assets/1", json={"status": "Retired"})

    assert create_response.status_code == 401
    assert update_response.status_code == 401
