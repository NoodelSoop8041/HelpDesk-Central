from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.admin_cli import provision_initial_administrator
from app.database import SessionLocal
from app.enums import UserRole
from app.models import User, UserRoleAudit

PASSWORD = "role-management-test-password"


def register_user(client: TestClient, email: str) -> dict[str, Any]:
    response = client.post(
        "/api/auth/register",
        json={
            "full_name": "Role Test User",
            "email": email,
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201
    return response.json()


def set_user_role(user_id: int, role: UserRole) -> None:
    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user is not None
        user.role = role
        db.commit()


def get_user_id(email: str) -> int:
    with SessionLocal() as db:
        user_id = db.scalar(select(User.id).where(User.email == email))
        assert user_id is not None
        return user_id


def provision(
    db: Session,
    *,
    email: str = "first.admin@example.com",
    password: str | None = PASSWORD,
    confirmation: str | None = None,
) -> User:
    return provision_initial_administrator(
        db,
        email=email,
        full_name="First Administrator",
        verified_by="approved.operator@example.com",
        approval_reference="SECURITY-APPROVAL-123",
        confirmation=confirmation or f"BOOTSTRAP ADMIN {email}",
        password=password,
    )


def test_admin_user_endpoints_require_authentication(client: TestClient) -> None:
    list_response = client.get("/api/admin/users")
    update_response = client.patch(
        "/api/admin/users/1/role",
        json={"role": "technician", "reason": "Approved change"},
    )

    assert list_response.status_code == 401
    assert update_response.status_code == 401


def test_employee_cannot_list_or_change_roles(
    authenticated_client: TestClient,
) -> None:
    user_id = get_user_id("test.user@example.com")
    list_response = authenticated_client.get("/api/admin/users")
    update_response = authenticated_client.patch(
        f"/api/admin/users/{user_id}/role",
        json={"role": "administrator", "reason": "Self-promotion attempt"},
    )

    assert list_response.status_code == 403
    assert update_response.status_code == 403


def test_administrator_lists_safe_user_data_and_changes_role_immediately(
    authenticated_client: TestClient,
) -> None:
    admin_id = get_user_id("test.user@example.com")
    set_user_role(admin_id, UserRole.ADMINISTRATOR)
    target = register_user(authenticated_client, "technician@example.com")
    login = authenticated_client.post(
        "/api/auth/login",
        json={"email": "technician@example.com", "password": PASSWORD},
    )
    assert login.status_code == 200
    target_token = login.json()["access_token"]

    users_response = authenticated_client.get("/api/admin/users")
    assert users_response.status_code == 200
    listed_user = next(
        user for user in users_response.json() if user["id"] == target["id"]
    )
    assert listed_user["role"] == "employee"
    assert listed_user["is_active"] is True
    assert "hashed_password" not in listed_user

    update_response = authenticated_client.patch(
        f"/api/admin/users/{target['id']}/role",
        json={"role": "technician", "reason": "Approved on-call assignment"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["role"] == "technician"

    with SessionLocal() as db:
        user = db.get(User, target["id"])
        audit = db.scalar(
            select(UserRoleAudit).where(
                UserRoleAudit.target_user_id == target["id"]
            )
        )
        assert user is not None
        assert user.role == UserRole.TECHNICIAN
        assert audit is not None
        assert audit.actor_user_id == admin_id
        assert audit.previous_role == UserRole.EMPLOYEE
        assert audit.new_role == UserRole.TECHNICIAN
        assert audit.reason == "Approved on-call assignment"

    stale_role_response = authenticated_client.get(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {target_token}"},
    )
    assert stale_role_response.status_code == 403


def test_role_update_rejects_invalid_role_and_missing_user(
    authenticated_client: TestClient,
) -> None:
    admin_id = get_user_id("test.user@example.com")
    set_user_role(admin_id, UserRole.ADMINISTRATOR)

    invalid_role = authenticated_client.patch(
        f"/api/admin/users/{admin_id}/role",
        json={"role": "superuser", "reason": "Invalid role"},
    )
    missing_user = authenticated_client.patch(
        "/api/admin/users/999/role",
        json={"role": "technician", "reason": "Approved change"},
    )

    assert invalid_role.status_code == 422
    assert missing_user.status_code == 404


def test_last_active_administrator_cannot_be_demoted(
    authenticated_client: TestClient,
) -> None:
    admin_id = get_user_id("test.user@example.com")
    set_user_role(admin_id, UserRole.ADMINISTRATOR)

    response = authenticated_client.patch(
        f"/api/admin/users/{admin_id}/role",
        json={"role": "technician", "reason": "Attempt to remove last admin"},
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "The last active administrator cannot be demoted."
    }

    with SessionLocal() as db:
        user = db.get(User, admin_id)
        assert user is not None
        assert user.role == UserRole.ADMINISTRATOR
        assert db.scalar(select(func.count(UserRoleAudit.id))) == 0


def test_administrator_can_demote_self_when_another_active_admin_remains(
    authenticated_client: TestClient,
) -> None:
    admin_id = get_user_id("test.user@example.com")
    set_user_role(admin_id, UserRole.ADMINISTRATOR)
    second_admin = register_user(authenticated_client, "second.admin@example.com")
    set_user_role(second_admin["id"], UserRole.ADMINISTRATOR)

    response = authenticated_client.patch(
        f"/api/admin/users/{admin_id}/role",
        json={"role": "employee", "reason": "Role transition approved"},
    )

    assert response.status_code == 200
    assert response.json()["role"] == "employee"
    assert authenticated_client.get("/api/admin/users").status_code == 403


def test_bootstrap_creates_verified_initial_administrator(client: TestClient) -> None:
    with SessionLocal() as db:
        administrator = provision(db)

    assert administrator.role == UserRole.ADMINISTRATOR
    assert administrator.email == "first.admin@example.com"
    assert administrator.hashed_password != PASSWORD

    with SessionLocal() as db:
        audit = db.scalar(select(UserRoleAudit))
        assert audit is not None
        assert audit.actor_user_id is None
        assert audit.previous_role is None
        assert audit.new_role == UserRole.ADMINISTRATOR
        assert audit.source == "bootstrap_cli"
        assert "SECURITY-APPROVAL-123" in audit.reason


def test_bootstrap_refuses_when_an_administrator_already_exists(
    client: TestClient,
) -> None:
    with SessionLocal() as db:
        provision(db)

    with SessionLocal() as db:
        with pytest.raises(ValueError, match="administrator already exists"):
            provision(
                db,
                email="another.admin@example.com",
                confirmation="BOOTSTRAP ADMIN another.admin@example.com",
            )
        assert db.scalar(select(func.count(User.id))) == 1


def test_bootstrap_can_promote_an_existing_employee_only_with_confirmation(
    client: TestClient,
) -> None:
    employee = register_user(client, "employee@example.com")
    with SessionLocal() as db:
        with pytest.raises(ValueError, match="Type .* to confirm"):
            provision(
                db,
                email=employee["email"],
                password=None,
                confirmation="not-confirmed",
            )
        db.rollback()

    with SessionLocal() as db:
        promoted = provision(
            db,
            email=employee["email"],
            password=None,
        )

    assert promoted.id == employee["id"]
    assert promoted.role == UserRole.ADMINISTRATOR
    with SessionLocal() as db:
        audit = db.scalar(select(UserRoleAudit))
        assert audit is not None
        assert audit.previous_role == UserRole.EMPLOYEE


def test_inactive_users_cannot_use_existing_bearer_tokens(
    authenticated_client: TestClient,
) -> None:
    user_id = get_user_id("test.user@example.com")
    set_user_role(user_id, UserRole.ADMINISTRATOR)
    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user is not None
        user.is_active = False
        db.commit()

    assert authenticated_client.get("/api/admin/users").status_code == 401
