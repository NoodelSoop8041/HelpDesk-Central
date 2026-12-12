from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.enums import HardwareAssetStatus, UserRole
from app.models import HardwareAsset, HardwareAssetAssignment, User


ASSET_PAYLOAD = {
    "device_type": "Laptop",
    "manufacturer": "Example Corp",
    "model": "Assignment Test",
    "serial_number": "ASSIGN-1001",
}


def _set_user(
    email: str,
    *,
    role: UserRole | None = None,
    is_active: bool | None = None,
) -> int:
    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None
        if role is not None:
            user.role = role
        if is_active is not None:
            user.is_active = is_active
        session.commit()
        return user.id


def _register_user(
    client: TestClient,
    email: str,
    *,
    full_name: str,
    role: UserRole = UserRole.EMPLOYEE,
    is_active: bool = True,
) -> tuple[int, dict[str, str]]:
    password = "test-password-for-assignment"
    response = client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
        },
    )
    assert response.status_code == 201
    user_id = _set_user(email, role=role, is_active=is_active)
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    if is_active:
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    else:
        assert login.status_code == 401
        headers = {}
    return user_id, headers


def _make_staff(authenticated_client: TestClient, role: UserRole) -> None:
    assert authenticated_client.headers.get("Authorization")
    _set_user("test.user@example.com", role=role)


def _create_asset(
    client: TestClient,
    *,
    serial_number: str = "ASSIGN-1001",
) -> dict[str, Any]:
    response = client.post(
        "/api/assets",
        json={**ASSET_PAYLOAD, "serial_number": serial_number},
    )
    assert response.status_code == 201
    return response.json()


def _create_assigned_asset_without_history() -> int:
    with SessionLocal() as session:
        asset = HardwareAsset(
            **ASSET_PAYLOAD,
            status=HardwareAssetStatus.ASSIGNED,
        )
        session.add(asset)
        session.commit()
        return asset.id


def _assignment_payload(employee_user_id: int) -> dict[str, int]:
    return {"employee_user_id": employee_user_id}


def test_assignment_creation_records_actor_and_updates_asset_atomically(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, _ = _register_user(
        authenticated_client,
        "equipment.owner@example.com",
        full_name="Equipment Owner",
    )
    asset = _create_asset(authenticated_client)

    response = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments",
        json=_assignment_payload(employee_id),
    )

    assert response.status_code == 201
    assignment = response.json()
    assert assignment["asset_id"] == asset["id"]
    assert assignment["employee"] == {
        "id": employee_id,
        "full_name": "Equipment Owner",
        "email": "equipment.owner@example.com",
    }
    assert assignment["assigned_by"]["email"] == "test.user@example.com"
    assert assignment["assigned_at"]
    assert assignment["returned_by"] is None
    assert assignment["returned_at"] is None
    assert authenticated_client.get(
        f"/api/assets/{asset['id']}"
    ).json()["status"] == "Assigned"
    assert authenticated_client.get(
        f"/api/assets/{asset['id']}/assignments"
    ).json() == [assignment]


@pytest.mark.parametrize(
    ("role", "expected_status"),
    [
        (UserRole.EMPLOYEE, 403),
        (UserRole.TECHNICIAN, 201),
        (UserRole.ADMINISTRATOR, 201),
    ],
)
def test_only_technicians_and_administrators_can_assign(
    authenticated_client: TestClient,
    role: UserRole,
    expected_status: int,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, _ = _register_user(
        authenticated_client,
        f"recipient-{role.value}@example.com",
        full_name=f"Recipient {role.value}",
    )
    asset = _create_asset(authenticated_client)
    _make_staff(authenticated_client, role)

    response = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments",
        json=_assignment_payload(employee_id),
    )

    assert response.status_code == expected_status


def test_assignment_requires_active_employee_recipient(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, _ = _register_user(
        authenticated_client,
        "inactive.recipient@example.com",
        full_name="Inactive Recipient",
    )
    technician_id, _ = _register_user(
        authenticated_client,
        "technician.recipient@example.com",
        full_name="Technician Recipient",
        role=UserRole.TECHNICIAN,
    )
    _set_user("inactive.recipient@example.com", is_active=False)
    asset = _create_asset(authenticated_client)

    for recipient_id in (employee_id, technician_id, 99999):
        response = authenticated_client.post(
            f"/api/assets/{asset['id']}/assignments",
            json=_assignment_payload(recipient_id),
        )
        assert response.status_code == 422
        assert response.json() == {
            "detail": "The selected account must be an active employee."
        }

    with SessionLocal() as session:
        persisted_asset = session.get(HardwareAsset, asset["id"])
        assert persisted_asset is not None
        assert persisted_asset.status is HardwareAssetStatus.AVAILABLE
        assert session.scalar(
            select(HardwareAssetAssignment.id).where(
                HardwareAssetAssignment.asset_id == asset["id"]
            )
        ) is None


def test_failed_reassignment_keeps_the_existing_assignment_active(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, _ = _register_user(
        authenticated_client,
        "unchanged.owner@example.com",
        full_name="Original Owner",
    )
    non_employee_id, _ = _register_user(
        authenticated_client,
        "invalid.replacement@example.com",
        full_name="Invalid Replacement",
        role=UserRole.TECHNICIAN,
    )
    asset = _create_asset(authenticated_client)
    assignment = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments",
        json=_assignment_payload(employee_id),
    ).json()

    response = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments/{assignment['id']}/reassign",
        json=_assignment_payload(non_employee_id),
    )

    assert response.status_code == 422
    history = authenticated_client.get(
        f"/api/assets/{asset['id']}/assignments"
    ).json()
    assert len(history) == 1
    assert history[0]["employee"]["id"] == employee_id
    assert history[0]["returned_at"] is None
    assert authenticated_client.get(
        f"/api/assets/{asset['id']}"
    ).json()["status"] == "Assigned"


def test_eligible_employee_list_is_minimal_active_and_role_filtered(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, _ = _register_user(
        authenticated_client,
        "eligible@example.com",
        full_name="Eligible Employee",
    )
    _register_user(
        authenticated_client,
        "not-eligible-technician@example.com",
        full_name="Technician",
        role=UserRole.TECHNICIAN,
    )
    _register_user(
        authenticated_client,
        "not-eligible-inactive@example.com",
        full_name="Inactive Employee",
    )
    _set_user("not-eligible-inactive@example.com", is_active=False)

    response = authenticated_client.get("/api/assets/eligible-employees")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": employee_id,
            "full_name": "Eligible Employee",
            "email": "eligible@example.com",
        },
    ]
    assert all("hashed_password" not in user for user in response.json())


def test_employee_sees_only_current_assignments_for_authenticated_account(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_a_id, employee_a_headers = _register_user(
        authenticated_client,
        "employee.a@example.com",
        full_name="Employee A",
    )
    employee_b_id, employee_b_headers = _register_user(
        authenticated_client,
        "employee.b@example.com",
        full_name="Employee B",
    )
    asset_a = _create_asset(authenticated_client, serial_number="ASSIGN-A")
    asset_b = _create_asset(authenticated_client, serial_number="ASSIGN-B")
    assignment_a = authenticated_client.post(
        f"/api/assets/{asset_a['id']}/assignments",
        json=_assignment_payload(employee_a_id),
    )
    assignment_b = authenticated_client.post(
        f"/api/assets/{asset_b['id']}/assignments",
        json=_assignment_payload(employee_b_id),
    )
    assert assignment_a.status_code == 201
    assert assignment_b.status_code == 201

    employee_a_assets = authenticated_client.get(
        "/api/assets/my?employee_user_id=99999",
        headers=employee_a_headers,
    )
    employee_b_assets = authenticated_client.get(
        "/api/assets/my",
        headers=employee_b_headers,
    )

    assert employee_a_assets.status_code == 200
    assert [item["asset"]["id"] for item in employee_a_assets.json()] == [
        asset_a["id"]
    ]
    assert employee_b_assets.status_code == 200
    assert [item["asset"]["id"] for item in employee_b_assets.json()] == [
        asset_b["id"]
    ]
    assert set(employee_a_assets.json()[0]) == {"id", "assigned_at", "asset"}


def test_reassignment_preserves_history_and_changes_current_employee(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    first_employee_id, first_headers = _register_user(
        authenticated_client,
        "first.owner@example.com",
        full_name="First Owner",
    )
    second_employee_id, second_headers = _register_user(
        authenticated_client,
        "second.owner@example.com",
        full_name="Second Owner",
    )
    asset = _create_asset(authenticated_client)
    initial = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments",
        json=_assignment_payload(first_employee_id),
    ).json()

    same_employee = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments/{initial['id']}/reassign",
        json=_assignment_payload(first_employee_id),
    )
    assert same_employee.status_code == 409

    response = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments/{initial['id']}/reassign",
        json=_assignment_payload(second_employee_id),
    )

    assert response.status_code == 200
    replacement = response.json()
    assert replacement["employee"]["id"] == second_employee_id
    history = authenticated_client.get(
        f"/api/assets/{asset['id']}/assignments"
    ).json()
    assert len(history) == 2
    closed = next(item for item in history if item["id"] == initial["id"])
    assert closed["employee"]["id"] == first_employee_id
    assert closed["returned_by"]["email"] == "test.user@example.com"
    assert closed["returned_at"]
    assert next(item for item in history if item["id"] == replacement["id"])[
        "returned_at"
    ] is None
    assert authenticated_client.get(
        "/api/assets/my",
        headers=first_headers,
    ).json() == []
    assert [
        item["asset"]["id"]
        for item in authenticated_client.get(
            "/api/assets/my",
            headers=second_headers,
        ).json()
    ] == [asset["id"]]
    assert authenticated_client.get(
        f"/api/assets/{asset['id']}"
    ).json()["status"] == "Assigned"


def test_return_closes_assignment_and_makes_asset_available(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.ADMINISTRATOR)
    employee_id, employee_headers = _register_user(
        authenticated_client,
        "return.owner@example.com",
        full_name="Return Owner",
    )
    asset = _create_asset(authenticated_client)
    assignment = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments",
        json=_assignment_payload(employee_id),
    ).json()

    response = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments/{assignment['id']}/return"
    )

    assert response.status_code == 200
    assert response.json()["returned_by"]["email"] == "test.user@example.com"
    assert response.json()["returned_at"]
    assert authenticated_client.get(
        f"/api/assets/{asset['id']}"
    ).json()["status"] == "Available"
    assert authenticated_client.get(
        "/api/assets/my",
        headers=employee_headers,
    ).json() == []
    duplicate_return = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments/{assignment['id']}/return"
    )
    assert duplicate_return.status_code == 409


def test_duplicate_assignment_and_wrong_asset_assignment_are_rejected(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, _ = _register_user(
        authenticated_client,
        "duplicate.owner@example.com",
        full_name="Duplicate Owner",
    )
    asset = _create_asset(authenticated_client)
    other_asset = _create_asset(
        authenticated_client,
        serial_number="ASSIGN-1002",
    )
    assignment = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments",
        json=_assignment_payload(employee_id),
    ).json()

    duplicate = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments",
        json=_assignment_payload(employee_id),
    )
    wrong_asset = authenticated_client.post(
        f"/api/assets/{other_asset['id']}/assignments/"
        f"{assignment['id']}/reassign",
        json=_assignment_payload(employee_id),
    )

    assert duplicate.status_code == 409
    assert wrong_asset.status_code == 404


def test_legacy_assigned_asset_requires_manual_reconciliation(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, _ = _register_user(
        authenticated_client,
        "legacy.owner@example.com",
        full_name="Legacy Owner",
    )
    legacy_asset_id = _create_assigned_asset_without_history()

    history = authenticated_client.get(
        f"/api/assets/{legacy_asset_id}/assignments"
    )
    reassign = authenticated_client.post(
        f"/api/assets/{legacy_asset_id}/assignments/99999/reassign",
        json=_assignment_payload(employee_id),
    )
    returned = authenticated_client.post(
        f"/api/assets/{legacy_asset_id}/assignments/99999/return"
    )
    retire = authenticated_client.patch(
        f"/api/assets/{legacy_asset_id}",
        json={"status": "Retired"},
    )

    assert history.status_code == 200
    assert history.json() == []
    for response in (reassign, returned, retire):
        assert response.status_code == 409
        assert "reconciliation" in response.json()["detail"].lower()
    assert authenticated_client.get(
        f"/api/assets/{legacy_asset_id}"
    ).json()["status"] == "Assigned"


def test_assignment_status_cannot_be_set_directly_and_retirement_is_blocked(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, _ = _register_user(
        authenticated_client,
        "status.owner@example.com",
        full_name="Status Owner",
    )
    create_assigned = authenticated_client.post(
        "/api/assets",
        json={**ASSET_PAYLOAD, "serial_number": "ASSIGN-DIRECT", "status": "Assigned"},
    )
    asset = _create_asset(authenticated_client)
    patch_assigned = authenticated_client.patch(
        f"/api/assets/{asset['id']}",
        json={"status": "Assigned"},
    )
    assignment = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments",
        json=_assignment_payload(employee_id),
    ).json()
    retire_assigned = authenticated_client.patch(
        f"/api/assets/{asset['id']}",
        json={"status": "Retired"},
    )
    available_assigned = authenticated_client.patch(
        f"/api/assets/{asset['id']}",
        json={"status": "Available"},
    )

    assert create_assigned.status_code == 422
    assert patch_assigned.status_code == 422
    assert retire_assigned.status_code == 409
    assert available_assigned.status_code == 409
    assert assignment["returned_at"] is None
    assert authenticated_client.get(
        f"/api/assets/{asset['id']}"
    ).json()["status"] == "Assigned"


def test_active_assignment_partial_unique_index_rejects_duplicate_rows(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, _ = _register_user(
        authenticated_client,
        "unique.owner@example.com",
        full_name="Unique Owner",
    )
    asset = _create_asset(authenticated_client)
    with SessionLocal() as session:
        first = HardwareAssetAssignment(
            asset_id=asset["id"],
            employee_user_id=employee_id,
            assigned_by_user_id=_set_user(
                "test.user@example.com",
                role=UserRole.TECHNICIAN,
            ),
        )
        session.add(first)
        session.commit()
        duplicate = HardwareAssetAssignment(
            asset_id=asset["id"],
            employee_user_id=employee_id,
            assigned_by_user_id=first.assigned_by_user_id,
        )
        session.add(duplicate)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_assignment_endpoint_requires_authentication_and_rejects_inactive_actor(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, _ = _register_user(
        authenticated_client,
        "actor-check.owner@example.com",
        full_name="Actor Check Owner",
    )
    asset = _create_asset(authenticated_client)
    assignment_url = f"/api/assets/{asset['id']}/assignments"
    payload = _assignment_payload(employee_id)

    saved_authorization = authenticated_client.headers.pop("Authorization")
    missing_auth = authenticated_client.post(assignment_url, json=payload)
    authenticated_client.headers["Authorization"] = saved_authorization
    _set_user("test.user@example.com", is_active=False)
    inactive_actor = authenticated_client.post(assignment_url, json=payload)

    assert missing_auth.status_code == 401
    assert inactive_actor.status_code == 401


def test_assignment_history_and_employee_list_have_distinct_role_access(
    authenticated_client: TestClient,
) -> None:
    _make_staff(authenticated_client, UserRole.TECHNICIAN)
    employee_id, employee_headers = _register_user(
        authenticated_client,
        "history.employee@example.com",
        full_name="History Employee",
    )
    asset = _create_asset(authenticated_client)
    assignment = authenticated_client.post(
        f"/api/assets/{asset['id']}/assignments",
        json=_assignment_payload(employee_id),
    )
    assert assignment.status_code == 201

    _set_user("test.user@example.com", role=UserRole.EMPLOYEE)
    employee_history = authenticated_client.get(
        f"/api/assets/{asset['id']}/assignments"
    )
    employee_eligible_list = authenticated_client.get(
        "/api/assets/eligible-employees"
    )
    own_equipment = authenticated_client.get(
        "/api/assets/my",
        headers=employee_headers,
    )

    assert employee_history.status_code == 403
    assert employee_eligible_list.status_code == 403
    assert own_equipment.status_code == 200
    assert [item["asset"]["id"] for item in own_equipment.json()] == [
        asset["id"]
    ]
