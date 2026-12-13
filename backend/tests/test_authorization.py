from typing import Any

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth import get_current_technician
from app.database import SessionLocal
from app.enums import UserRole
from app.models import HardwareAsset, Ticket, User

TICKET_PAYLOAD = {
    "title": "Authorization test ticket",
    "description": "A ticket used to verify role permissions.",
    "requester": "Role Test User",
}
ASSET_PAYLOAD = {
    "device_type": "Laptop",
    "manufacturer": "Example Corp",
    "model": "Authorization Test",
    "serial_number": "AUTHZ-1001",
}


def set_current_user_role(role: UserRole) -> None:
    with SessionLocal() as session:
        user = session.scalar(
            select(User).where(User.email == "test.user@example.com")
        )
        assert user is not None
        user.role = role
        session.commit()


def get_current_user_id() -> int:
    with SessionLocal() as session:
        user_id = session.scalar(
            select(User.id).where(User.email == "test.user@example.com")
        )
        assert user_id is not None
        return user_id


def create_database_asset() -> int:
    with SessionLocal() as session:
        asset = HardwareAsset(**ASSET_PAYLOAD)
        session.add(asset)
        session.commit()
        return asset.id


def create_legacy_ticket() -> int:
    with SessionLocal() as session:
        ticket = Ticket(
            title="Unowned legacy ticket",
            description="This record predates verified ownership.",
            requester="Legacy requester",
        )
        session.add(ticket)
        session.commit()
        return ticket.id


@pytest.mark.parametrize(
    "role",
    [UserRole.TECHNICIAN, UserRole.ADMINISTRATOR],
)
def test_technician_api_returns_all_tickets_including_legacy_records(
    authenticated_client: TestClient,
    role: UserRole,
) -> None:
    first_ticket = authenticated_client.post(
        "/api/tickets",
        json=TICKET_PAYLOAD,
    )
    registration = authenticated_client.post(
        "/api/auth/register",
        json={
            "full_name": "Second Employee",
            "email": "second.employee@example.com",
            "password": "second-employee-password",
        },
    )
    assert first_ticket.status_code == 201
    assert registration.status_code == 201
    login = authenticated_client.post(
        "/api/auth/login",
        json={
            "email": "second.employee@example.com",
            "password": "second-employee-password",
        },
    )
    assert login.status_code == 200
    second_ticket = authenticated_client.post(
        "/api/tickets",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        json={**TICKET_PAYLOAD, "title": "Second employee ticket"},
    )
    assert second_ticket.status_code == 201
    legacy_ticket_id = create_legacy_ticket()
    set_current_user_role(role)

    list_response = authenticated_client.get("/api/technician/tickets")
    second_detail_response = authenticated_client.get(
        f"/api/technician/tickets/{second_ticket.json()['id']}"
    )
    legacy_detail_response = authenticated_client.get(
        f"/api/technician/tickets/{legacy_ticket_id}"
    )

    assert list_response.status_code == 200
    tickets = list_response.json()
    assert {ticket["id"] for ticket in tickets} == {
        first_ticket.json()["id"],
        second_ticket.json()["id"],
        legacy_ticket_id,
    }
    assert second_detail_response.status_code == 200
    assert second_detail_response.json()["requester"] == TICKET_PAYLOAD["requester"]
    assert legacy_detail_response.status_code == 200
    assert legacy_detail_response.json()["title"] == "Unowned legacy ticket"
    assert {
        "id",
        "requester",
        "title",
        "description",
        "priority",
        "status",
        "created_at",
    }.issubset(legacy_detail_response.json())


def test_employee_cannot_access_technician_ticket_routes(
    authenticated_client: TestClient,
) -> None:
    created = authenticated_client.post(
        "/api/tickets",
        json=TICKET_PAYLOAD,
    )
    assert created.status_code == 201

    list_response = authenticated_client.get("/api/technician/tickets")
    detail_response = authenticated_client.get(
        f"/api/technician/tickets/{created.json()['id']}"
    )
    own_tickets_response = authenticated_client.get("/api/tickets")
    own_detail_response = authenticated_client.get(
        f"/api/tickets/{created.json()['id']}"
    )

    assert list_response.status_code == 403
    assert detail_response.status_code == 403
    assert own_tickets_response.status_code == 200
    assert own_detail_response.status_code == 200


@pytest.mark.parametrize(
    (
        "role",
        "list_status",
        "detail_status",
        "stats_status",
        "write_status",
    ),
    [
        (UserRole.EMPLOYEE, 200, 200, 403, 403),
        (UserRole.TECHNICIAN, 200, 200, 200, 200),
        (UserRole.ADMINISTRATOR, 200, 200, 200, 200),
    ],
)
def test_ticket_permissions_by_role(
    authenticated_client: TestClient,
    role: UserRole,
    list_status: int,
    detail_status: int,
    stats_status: int,
    write_status: int,
) -> None:
    created = authenticated_client.post(
        "/api/tickets",
        json=TICKET_PAYLOAD,
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]
    set_current_user_role(role)

    list_response = authenticated_client.get("/api/tickets")
    detail_response = authenticated_client.get(f"/api/tickets/{ticket_id}")
    stats_response = authenticated_client.get("/api/tickets/stats")
    status_response = authenticated_client.patch(
        f"/api/tickets/{ticket_id}/status",
        json={"status": "In Progress"},
    )

    assert list_response.status_code == list_status
    assert detail_response.status_code == detail_status
    assert stats_response.status_code == stats_status
    assert status_response.status_code == write_status

    if role is UserRole.EMPLOYEE:
        assert [ticket["id"] for ticket in list_response.json()] == [ticket_id]
        assert detail_response.json()["id"] == ticket_id
        assert stats_response.json() == {
            "detail": "Insufficient permissions."
        }
        assert status_response.json() == {
            "detail": "Insufficient permissions."
        }
    else:
        assert detail_response.json()["id"] == ticket_id
        assert status_response.json()["status"] == "In Progress"

    new_ticket_response = authenticated_client.post(
        "/api/tickets",
        json=TICKET_PAYLOAD,
    )
    expected_create_status = (
        201 if role is UserRole.EMPLOYEE else 403
    )
    assert new_ticket_response.status_code == expected_create_status


def test_employee_cannot_set_ticket_priority(
    authenticated_client: TestClient,
) -> None:
    response = authenticated_client.post(
        "/api/tickets",
        json={**TICKET_PAYLOAD, "priority": "High"},
    )

    assert response.status_code == 403
    assert response.json() == {
        "detail": "Employees cannot set ticket priority."
    }


def test_employee_cannot_read_another_employees_ticket(
    authenticated_client: TestClient,
) -> None:
    first_ticket = authenticated_client.post(
        "/api/tickets",
        json=TICKET_PAYLOAD,
    )
    registration = authenticated_client.post(
        "/api/auth/register",
        json={
            "full_name": "Second Employee",
            "email": "second.employee@example.com",
            "password": "second-employee-password",
        },
    )
    assert registration.status_code == 201
    login = authenticated_client.post(
        "/api/auth/login",
        json={
            "email": "second.employee@example.com",
            "password": "second-employee-password",
        },
    )
    assert login.status_code == 200
    second_ticket = authenticated_client.post(
        "/api/tickets",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        json={**TICKET_PAYLOAD, "title": "Second employee's ticket"},
    )
    assert first_ticket.status_code == 201
    assert second_ticket.status_code == 201

    own_ticket_response = authenticated_client.get(
        f"/api/tickets/{first_ticket.json()['id']}"
    )
    other_ticket_response = authenticated_client.get(
        f"/api/tickets/{second_ticket.json()['id']}"
    )

    assert own_ticket_response.status_code == 200
    assert own_ticket_response.json()["id"] == first_ticket.json()["id"]
    assert other_ticket_response.status_code == 404
    assert other_ticket_response.json() == {"detail": "Ticket not found."}

    list_response = authenticated_client.get("/api/tickets")
    assert list_response.status_code == 200
    assert [ticket["id"] for ticket in list_response.json()] == [
        first_ticket.json()["id"]
    ]


@pytest.mark.parametrize(
    ("role", "expected_status"),
    [
        (UserRole.EMPLOYEE, 403),
        (UserRole.TECHNICIAN, 200),
        (UserRole.ADMINISTRATOR, 200),
    ],
)
def test_asset_permissions_by_role(
    authenticated_client: TestClient,
    role: UserRole,
    expected_status: int,
) -> None:
    asset_id = create_database_asset()
    set_current_user_role(role)

    list_response = authenticated_client.get("/api/assets")
    detail_response = authenticated_client.get(f"/api/assets/{asset_id}")
    my_assets_response = authenticated_client.get("/api/assets/my")
    create_response = authenticated_client.post(
        "/api/assets",
        json={**ASSET_PAYLOAD, "serial_number": f"NEW-{role.value}"},
    )
    update_response = authenticated_client.patch(
        f"/api/assets/{asset_id}",
        json={"status": "Retired"},
    )

    assert list_response.status_code == expected_status
    assert detail_response.status_code == expected_status
    expected_my_assets_status = 200 if role is UserRole.EMPLOYEE else 403
    assert my_assets_response.status_code == expected_my_assets_status
    expected_create_status = 403 if role is UserRole.EMPLOYEE else 201
    assert create_response.status_code == expected_create_status
    assert update_response.status_code == expected_status

    if role is UserRole.EMPLOYEE:
        assert list_response.json() == {"detail": "Insufficient permissions."}
        assert my_assets_response.json() == []
    else:
        assert detail_response.json()["id"] == asset_id
        assert my_assets_response.json() == {
            "detail": "Insufficient permissions."
        }
        assert update_response.json()["status"] == "Retired"


@pytest.mark.parametrize(
    ("role", "expected_status"),
    [
        (UserRole.EMPLOYEE, 403),
        (UserRole.TECHNICIAN, 403),
        (UserRole.ADMINISTRATOR, 200),
    ],
)
def test_role_management_is_administrator_only(
    authenticated_client: TestClient,
    role: UserRole,
    expected_status: int,
) -> None:
    target_response = authenticated_client.post(
        "/api/auth/register",
        json={
            "full_name": "Role Change Target",
            "email": "role.target@example.com",
            "password": "role-target-password",
        },
    )
    assert target_response.status_code == 201
    set_current_user_role(role)

    list_response = authenticated_client.get("/api/admin/users")
    update_response = authenticated_client.patch(
        f"/api/admin/users/{target_response.json()['id']}/role",
        json={"role": "technician", "reason": "Authorization test"},
    )

    assert list_response.status_code == expected_status
    assert update_response.status_code == expected_status


def protected_requests() -> list[tuple[str, str, dict[str, Any] | None]]:
    return [
        ("GET", "/api/auth/me", None),
        ("GET", "/api/tickets", None),
        ("GET", "/api/technician/tickets", None),
        ("GET", "/api/technician/tickets/1", None),
        ("GET", "/api/tickets/stats", None),
        ("GET", "/api/tickets/1", None),
        ("POST", "/api/tickets", TICKET_PAYLOAD),
        ("PATCH", "/api/tickets/1/status", {"status": "Resolved"}),
        ("GET", "/api/assets", None),
        ("GET", "/api/assets/1", None),
        ("GET", "/api/assets/my", None),
        ("GET", "/api/assets/eligible-employees", None),
        ("POST", "/api/assets", ASSET_PAYLOAD),
        ("PATCH", "/api/assets/1", {"status": "Retired"}),
        ("POST", "/api/assets/1/assignments", {"employee_user_id": 1}),
        (
            "POST",
            "/api/assets/1/assignments/1/reassign",
            {"employee_user_id": 1},
        ),
        ("POST", "/api/assets/1/assignments/1/return", None),
        ("GET", "/api/assets/1/assignments", None),
        ("GET", "/api/admin/users", None),
        ("GET", "/api/admin/dashboard/stats", None),
        (
            "PATCH",
            "/api/admin/users/1/role",
            {"role": "administrator", "reason": "Authorization test"},
        ),
    ]


def test_protected_endpoints_reject_missing_and_invalid_authentication(
    authenticated_client: TestClient,
) -> None:
    requests = protected_requests()
    authenticated_client.headers.pop("Authorization", None)

    for method, path, payload in requests:
        missing = authenticated_client.request(method, path, json=payload)
        invalid = authenticated_client.request(
            method,
            path,
            json=payload,
            headers={"Authorization": "Bearer invalid-token"},
        )

        assert missing.status_code == 401, (method, path, "missing")
        assert invalid.status_code == 401, (method, path, "invalid")


def test_inactive_user_cannot_use_protected_endpoints(
    authenticated_client: TestClient,
) -> None:
    set_current_user_role(UserRole.ADMINISTRATOR)
    user_id = get_current_user_id()
    with SessionLocal() as session:
        user = session.get(User, user_id)
        assert user is not None
        user.is_active = False
        session.commit()

    for method, path, payload in protected_requests():
        response = authenticated_client.request(
            method,
            path,
            json=payload,
        )
        assert response.status_code == 401, (method, path)


def test_technician_role_change_takes_effect_for_existing_token(
    authenticated_client: TestClient,
) -> None:
    set_current_user_role(UserRole.TECHNICIAN)

    response = authenticated_client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json()["role"] == "technician"


@pytest.mark.parametrize(
    ("role", "expected_status"),
    [
        (UserRole.EMPLOYEE, 403),
        (UserRole.TECHNICIAN, 200),
        (UserRole.ADMINISTRATOR, 403),
    ],
)
def test_technician_only_dependency_checks_each_role(
    authenticated_client: TestClient,
    role: UserRole,
    expected_status: int,
) -> None:
    set_current_user_role(role)
    technician_app = FastAPI()

    @technician_app.get(
        "/technician-only",
        dependencies=[Depends(get_current_technician)],
    )
    def technician_only() -> dict[str, str]:
        return {"access": "granted"}

    response = TestClient(technician_app).get(
        "/technician-only",
        headers=authenticated_client.headers,
    )

    assert response.status_code == expected_status
