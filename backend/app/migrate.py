from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from app import models
from app.database import Base, engine
from app.enums import UserRole

ALLOWED_ROLES = {role.value for role in UserRole}


def preflight_user_roles() -> dict[str, int]:
    inspector = inspect(engine)
    if not inspector.has_table("users"):
        print("Existing user role counts: no users table")
        return {}

    columns = {column["name"] for column in inspector.get_columns("users")}
    if "role" not in columns:
        raise RuntimeError("The users table has no role column; migration stopped.")

    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT role, COUNT(*) FROM users "
                "GROUP BY role ORDER BY role"
            )
        ).all()

    counts = {role: count for role, count in rows if role is not None}
    invalid = [(role, count) for role, count in rows if role not in ALLOWED_ROLES]
    summary = ", ".join(f"{role}={count}" for role, count in rows) or "no users"
    print(f"Existing user role counts: {summary}")
    if invalid:
        values = ", ".join(f"{role!r} ({count})" for role, count in invalid)
        raise RuntimeError(
            f"Unknown user role values found: {values}. Resolve them explicitly; "
            "migration stopped without changing any roles."
        )
    return counts


def upgrade_database() -> None:
    preflight_user_roles()
    Base.metadata.create_all(bind=engine)

    config_path = Path(__file__).resolve().parent.parent / "alembic.ini"
    config = Config(str(config_path))
    database_url = engine.url.render_as_string(hide_password=False)
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    command.upgrade(config, "head")


if __name__ == "__main__":
    upgrade_database()
    print("Database migrations are up to date.")
