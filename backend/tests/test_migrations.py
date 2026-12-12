from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    inspect,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from app.migrate import preflight_user_roles

MIGRATION_CONFIG = Path(__file__).resolve().parents[1] / "alembic.ini"


def create_legacy_users(engine: Engine, roles: tuple[str, ...]) -> None:
    metadata = MetaData()
    users = Table(
        "users",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("full_name", String(200), nullable=False),
        Column("email", String(320), nullable=False, unique=True),
        Column("hashed_password", String(255), nullable=False),
        Column("role", String(32), nullable=False, server_default="employee"),
        Column("created_at", DateTime(timezone=True), nullable=False),
        CheckConstraint(
            "length(trim(full_name)) > 0",
            name="ck_users_full_name_nonempty",
        ),
    )
    metadata.create_all(engine)

    with engine.begin() as connection:
        for index, role in enumerate(roles, start=1):
            connection.execute(
                users.insert().values(
                    id=index,
                    full_name=f"Existing User {index}",
                    email=f"existing{index}@example.com",
                    hashed_password="legacy-hash",
                    role=role,
                    created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                )
            )


def upgrade(engine: Engine) -> None:
    config = Config(str(MIGRATION_CONFIG))
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


def test_role_migration_preserves_valid_roles_and_adds_constraints(
    tmp_path: Path,
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'valid-roles.db'}")
    create_legacy_users(engine, ("employee", "technician", "administrator"))

    upgrade(engine)

    with engine.connect() as connection:
        users = connection.execute(
            text("SELECT role, is_active FROM users ORDER BY id")
        ).all()
        assert users == [
            ("employee", 1),
            ("technician", 1),
            ("administrator", 1),
        ]
        assert inspect(connection).has_table("user_role_audits")
        with pytest.raises(IntegrityError):
            connection.execute(
                text(
                    "INSERT INTO users "
                    "(full_name, email, hashed_password, role, is_active, "
                    "created_at) VALUES "
                    "('Invalid Role', 'invalid@example.com', 'hash', "
                    "'superuser', 1, CURRENT_TIMESTAMP)"
                )
            )

    engine.dispose()


def test_role_migration_aborts_without_changing_unknown_roles(
    tmp_path: Path,
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'unknown-role.db'}")
    create_legacy_users(engine, ("employee", "custom-admin"))

    with pytest.raises(RuntimeError, match="Unknown user role values"):
        upgrade(engine)

    with engine.connect() as connection:
        columns = {
            column["name"]
            for column in inspect(connection).get_columns("users")
        }
        roles = connection.execute(
            text("SELECT role FROM users ORDER BY id")
        ).scalars().all()
        assert "is_active" not in columns
        assert roles == ["employee", "custom-admin"]

    engine.dispose()


def test_role_preflight_stops_before_changing_existing_schema(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'preflight.db'}")
    create_legacy_users(engine, ("employee", "legacy-tech"))
    monkeypatch.setattr("app.migrate.engine", engine)

    with pytest.raises(RuntimeError, match="Unknown user role values"):
        preflight_user_roles()

    with engine.connect() as connection:
        columns = {
            column["name"]
            for column in inspect(connection).get_columns("users")
        }
        roles = connection.execute(
            text("SELECT role FROM users ORDER BY id")
        ).scalars().all()
        assert "is_active" not in columns
        assert roles == ["employee", "legacy-tech"]
        assert not inspect(connection).has_table("user_role_audits")

    engine.dispose()
