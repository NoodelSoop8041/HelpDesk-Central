import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["CORS_ORIGINS"] = (
    "http://localhost:5173,http://127.0.0.1:5173"
)

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.database import SessionLocal
from app.enums import UserRole
from app.main import app
from app.models import User
from sqlalchemy import select


@pytest.fixture
def client():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as test_client:
        yield test_client
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def authenticated_client(client, monkeypatch):
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "test-only-secret-key-for-helpdesk-backend",
    )
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30")

    registration = client.post(
        "/api/auth/register",
        json={
            "full_name": "Test User",
            "email": "test.user@example.com",
            "password": "test-password-for-auth-fixture",
        },
    )
    assert registration.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={
            "email": "test.user@example.com",
            "password": "test-password-for-auth-fixture",
        },
    )
    assert login.status_code == 200
    client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
    return client


@pytest.fixture
def technician_client(authenticated_client):
    with SessionLocal() as session:
        user = session.scalar(
            select(User).where(User.email == "test.user@example.com")
        )
        assert user is not None
        user.role = UserRole.TECHNICIAN
        session.commit()
    return authenticated_client
