import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import SessionLocal
from app.enums import HardwareAssetStatus, TicketPriority, TicketStatus, UserRole
from app.models import HardwareAsset, Ticket, User


def set_current_user_role(role: UserRole) -> None:
    with SessionLocal() as session:
        user = session.scalar(
            select(User).where(User.email == "test.user@example.com")
        )
        assert user is not None
        user.role = role
        session.commit()


def add_dashboard_records() -> None:
    with SessionLocal() as session:
        session.add_all(
            [
                Ticket(
                    title="Open request",
                    description="An open request.",
                    requester="Test User",
                    priority=TicketPriority.MEDIUM,
                    status=TicketStatus.OPEN,
                ),
                Ticket(
                    title="Active request",
                    description="A request in progress.",
                    requester="Test User",
                    priority=TicketPriority.MEDIUM,
                    status=TicketStatus.IN_PROGRESS,
                ),
                Ticket(
                    title="Resolved request",
                    description="A resolved request.",
                    requester="Test User",
                    priority=TicketPriority.MEDIUM,
                    status=TicketStatus.RESOLVED,
                ),
                HardwareAsset(
                    device_type="Laptop",
                    manufacturer="Example",
                    model="Model A",
                    serial_number="DASH-AVAILABLE",
                    status=HardwareAssetStatus.AVAILABLE,
                ),
                HardwareAsset(
                    device_type="Laptop",
                    manufacturer="Example",
                    model="Model B",
                    serial_number="DASH-ASSIGNED",
                    status=HardwareAssetStatus.ASSIGNED,
                ),
                HardwareAsset(
                    device_type="Monitor",
                    manufacturer="Example",
                    model="Model C",
                    serial_number="DASH-RETIRED",
                    status=HardwareAssetStatus.RETIRED,
                ),
            ]
        )
        session.commit()


def test_admin_dashboard_returns_zero_counts_when_database_is_empty(
    authenticated_client: TestClient,
) -> None:
    set_current_user_role(UserRole.ADMINISTRATOR)

    response = authenticated_client.get("/api/admin/dashboard/stats")

    assert response.status_code == 200
    assert response.json() == {
        "total_tickets": 0,
        "open_tickets": 0,
        "in_progress_tickets": 0,
        "resolved_tickets": 0,
        "total_hardware_assets": 0,
        "available_assets": 0,
        "assigned_assets": 0,
        "retired_assets": 0,
    }


def test_admin_dashboard_aggregates_ticket_and_hardware_asset_statuses(
    authenticated_client: TestClient,
) -> None:
    add_dashboard_records()
    set_current_user_role(UserRole.ADMINISTRATOR)

    response = authenticated_client.get("/api/admin/dashboard/stats")

    assert response.status_code == 200
    assert response.json() == {
        "total_tickets": 3,
        "open_tickets": 1,
        "in_progress_tickets": 1,
        "resolved_tickets": 1,
        "total_hardware_assets": 3,
        "available_assets": 1,
        "assigned_assets": 1,
        "retired_assets": 1,
    }


def test_admin_dashboard_reflects_status_changes_on_subsequent_requests(
    authenticated_client: TestClient,
) -> None:
    add_dashboard_records()
    set_current_user_role(UserRole.ADMINISTRATOR)
    with SessionLocal() as session:
        ticket_id = session.scalar(
            select(Ticket.id).where(Ticket.title == "Open request")
        )
        asset_id = session.scalar(
            select(HardwareAsset.id).where(
                HardwareAsset.serial_number == "DASH-AVAILABLE"
            )
        )
    assert ticket_id is not None
    assert asset_id is not None

    initial_response = authenticated_client.get("/api/admin/dashboard/stats")

    assert initial_response.status_code == 200
    assert initial_response.json() == {
        "total_tickets": 3,
        "open_tickets": 1,
        "in_progress_tickets": 1,
        "resolved_tickets": 1,
        "total_hardware_assets": 3,
        "available_assets": 1,
        "assigned_assets": 1,
        "retired_assets": 1,
    }

    ticket_update = authenticated_client.patch(
        f"/api/tickets/{ticket_id}/status",
        json={"status": "Resolved"},
    )
    asset_update = authenticated_client.patch(
        f"/api/assets/{asset_id}",
        json={"status": "Retired"},
    )

    assert ticket_update.status_code == 200
    assert asset_update.status_code == 200

    updated_response = authenticated_client.get("/api/admin/dashboard/stats")

    assert updated_response.status_code == 200
    assert updated_response.json() == {
        "total_tickets": 3,
        "open_tickets": 0,
        "in_progress_tickets": 1,
        "resolved_tickets": 2,
        "total_hardware_assets": 3,
        "available_assets": 0,
        "assigned_assets": 1,
        "retired_assets": 2,
    }


@pytest.mark.parametrize(
    "role",
    [UserRole.EMPLOYEE, UserRole.TECHNICIAN],
)
def test_non_administrator_roles_cannot_read_dashboard(
    authenticated_client: TestClient,
    role: UserRole,
) -> None:
    set_current_user_role(role)

    response = authenticated_client.get("/api/admin/dashboard/stats")

    assert response.status_code == 403
