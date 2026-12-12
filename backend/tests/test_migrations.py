from datetime import datetime, timezone
import os
from pathlib import Path
from uuid import uuid4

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

from app.database import Base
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


def create_legacy_ticket(engine: Engine) -> None:
    metadata = MetaData()
    tickets = Table(
        "tickets",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("title", String(200), nullable=False),
        Column("description", String, nullable=False),
        Column("requester", String(200), nullable=False),
        Column("priority", String(20), nullable=False, server_default="Medium"),
        Column("status", String(20), nullable=False, server_default="Open"),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    )
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(
            tickets.insert().values(
                id=1,
                title="Existing ticket",
                description="Keep this legacy record.",
                requester="Ambiguous requester",
                priority="Medium",
                status="Open",
                created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            )
        )


def create_legacy_hardware_assets(engine: Engine) -> None:
    metadata = MetaData()
    assets = Table(
        "hardware_assets",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("device_type", String(100), nullable=False),
        Column("manufacturer", String(200), nullable=False),
        Column("model", String(200), nullable=False),
        Column("serial_number", String(200), nullable=False, unique=True),
        Column("status", String(20), nullable=False, server_default="Available"),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    )
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(
            assets.insert(),
            [
                {
                    "id": 1,
                    "device_type": "Laptop",
                    "manufacturer": "Example Corp",
                    "model": "Legacy Available",
                    "serial_number": "LEGACY-AVAILABLE",
                    "status": "Available",
                    "created_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
                    "updated_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
                },
                {
                    "id": 2,
                    "device_type": "Laptop",
                    "manufacturer": "Example Corp",
                    "model": "Legacy Assigned",
                    "serial_number": "LEGACY-ASSIGNED",
                    "status": "Assigned",
                    "created_at": datetime(2026, 1, 2, tzinfo=timezone.utc),
                    "updated_at": datetime(2026, 1, 2, tzinfo=timezone.utc),
                },
            ],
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
    create_legacy_ticket(engine)
    create_legacy_hardware_assets(engine)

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
        ticket = connection.execute(
            text(
                "SELECT id, title, requester, submitted_by_user_id "
                "FROM tickets"
            )
        ).one()
        assert ticket == (1, "Existing ticket", "Ambiguous requester", None)
        ticket_columns = {
            column["name"]
            for column in inspect(connection).get_columns("tickets")
        }
        assert "submitted_by_user_id" in ticket_columns
        owner_column = next(
            column
            for column in inspect(connection).get_columns("tickets")
            if column["name"] == "submitted_by_user_id"
        )
        assert owner_column["nullable"] is True
        assert any(
            foreign_key["constrained_columns"] == ["submitted_by_user_id"]
            and foreign_key["referred_table"] == "users"
            for foreign_key in inspect(connection).get_foreign_keys("tickets")
        )
        assert any(
            index["name"] == "ix_tickets_submitted_by_user_id"
            for index in inspect(connection).get_indexes("tickets")
        )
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


def test_assignment_migration_accepts_fresh_create_all_schema(
    tmp_path: Path,
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh-assignments.db'}")
    Base.metadata.create_all(engine)

    upgrade(engine)

    with engine.connect() as connection:
        inspector = inspect(connection)
        assert inspector.has_table("hardware_asset_assignments")
        indexes = {
            index["name"]: index
            for index in inspector.get_indexes("hardware_asset_assignments")
        }
        assert "ix_hardware_asset_assignments_asset_id" in indexes
        assert "ix_hardware_asset_assignments_employee_user_id" in indexes
        assert indexes["uq_hardware_asset_assignments_active_asset"]["unique"]
        index_sql = connection.scalar(
            text(
                "SELECT sql FROM sqlite_master WHERE type = 'index' "
                "AND name = 'uq_hardware_asset_assignments_active_asset'"
            )
        )
        assert index_sql is not None
        assert "WHERE returned_at IS NULL" in index_sql
        assert len(inspector.get_foreign_keys("hardware_asset_assignments")) == 4
        assert sum(
            index["name"] == "uq_hardware_asset_assignments_active_asset"
            for index in inspector.get_indexes("hardware_asset_assignments")
        ) == 1

    engine.dispose()


def test_assignment_migration_preserves_existing_asset_rows_and_statuses(
    tmp_path: Path,
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'existing-assignments.db'}")
    create_legacy_users(engine, ("employee",))
    create_legacy_ticket(engine)
    create_legacy_hardware_assets(engine)

    upgrade(engine)

    with engine.connect() as connection:
        assets = connection.execute(
            text(
                "SELECT id, serial_number, status "
                "FROM hardware_assets ORDER BY id"
            )
        ).all()
        assert assets == [
            (1, "LEGACY-AVAILABLE", "Available"),
            (2, "LEGACY-ASSIGNED", "Assigned"),
        ]
        assert connection.scalar(
            text("SELECT COUNT(*) FROM hardware_asset_assignments")
        ) == 0

    engine.dispose()


def _postgres_engine_with_schema(url: str) -> tuple[Engine, str]:
    schema = f"assignment_migration_{uuid4().hex}"
    admin_engine = create_engine(url)
    with admin_engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    admin_engine.dispose()
    engine = create_engine(
        url,
        connect_args={"options": f"-csearch_path={schema}"},
    )
    return engine, schema


@pytest.mark.parametrize("fresh_schema", [True, False])
@pytest.mark.skipif(
    not os.getenv("HELPDESK_TEST_POSTGRES_URL"),
    reason="Set HELPDESK_TEST_POSTGRES_URL to run PostgreSQL migration tests.",
)
def test_assignment_migration_on_postgresql(
    fresh_schema: bool,
) -> None:
    engine, schema = _postgres_engine_with_schema(
        os.environ["HELPDESK_TEST_POSTGRES_URL"]
    )
    try:
        if fresh_schema:
            Base.metadata.create_all(engine)
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO users "
                        "(full_name, email, hashed_password, role, is_active) "
                        "VALUES ('Postgres Employee', 'pg@example.com', "
                        "'hash', 'employee', true)"
                    )
                )
                connection.execute(
                    text(
                        "INSERT INTO hardware_assets "
                        "(device_type, manufacturer, model, serial_number, status) "
                        "VALUES ('Laptop', 'Example', 'Fresh', "
                        "'PG-FRESH', 'Available')"
                    )
                )
        else:
            create_legacy_users(engine, ("employee",))
            create_legacy_ticket(engine)
            create_legacy_hardware_assets(engine)

        upgrade(engine)

        with engine.connect() as connection:
            inspector = inspect(connection)
            indexes = {
                index["name"]: index
                for index in inspector.get_indexes("hardware_asset_assignments")
            }
            assert indexes["uq_hardware_asset_assignments_active_asset"]["unique"]
            index_definition = connection.scalar(
                text(
                    "SELECT indexdef FROM pg_indexes "
                    "WHERE schemaname = current_schema() "
                    "AND indexname = "
                    "'uq_hardware_asset_assignments_active_asset'"
                )
            )
            assert index_definition is not None
            assert "WHERE (returned_at IS NULL)" in index_definition
            assert inspector.has_table("hardware_asset_assignments")
            if not fresh_schema:
                rows = connection.execute(
                    text(
                        "SELECT id, serial_number, status "
                        "FROM hardware_assets ORDER BY id"
                    )
                ).all()
                assert rows == [
                    (1, "LEGACY-AVAILABLE", "Available"),
                    (2, "LEGACY-ASSIGNED", "Assigned"),
                ]
                assert connection.scalar(
                    text("SELECT COUNT(*) FROM hardware_asset_assignments")
                ) == 0
    finally:
        admin_engine = create_engine(os.environ["HELPDESK_TEST_POSTGRES_URL"])
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin_engine.dispose()
        engine.dispose()


def test_ticket_ownership_migration_accepts_fresh_create_all_schema(
    tmp_path: Path,
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh-schema.db'}")
    Base.metadata.create_all(engine)

    upgrade(engine)

    with engine.connect() as connection:
        ticket_columns = {
            column["name"]
            for column in inspect(connection).get_columns("tickets")
        }
        assert "submitted_by_user_id" in ticket_columns
        assert any(
            foreign_key["name"] == "fk_tickets_submitted_by_user_id_users"
            for foreign_key in inspect(connection).get_foreign_keys("tickets")
        )
        assert sum(
            index["name"] == "ix_tickets_submitted_by_user_id"
            for index in inspect(connection).get_indexes("tickets")
        ) == 1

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
