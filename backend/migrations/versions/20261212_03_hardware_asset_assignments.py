"""Add auditable hardware asset assignment history."""

import re

from alembic import op
import sqlalchemy as sa

revision = "20261212_03"
down_revision = "20261212_02"
branch_labels = None
depends_on = None

TABLE = "hardware_asset_assignments"
ACTIVE_INDEX = "uq_hardware_asset_assignments_active_asset"


def _create_assignment_table() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("employee_user_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("returned_by_user_id", sa.Integer(), nullable=True),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(returned_at IS NULL AND returned_by_user_id IS NULL) OR "
            "(returned_at IS NOT NULL AND returned_by_user_id IS NOT NULL)",
            name="ck_hardware_asset_assignments_return_consistent",
        ),
        sa.ForeignKeyConstraint(
            ["asset_id"],
            ["hardware_assets.id"],
            name="fk_hardware_asset_assignments_asset_id_hardware_assets",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["employee_user_id"],
            ["users.id"],
            name="fk_hardware_asset_assignments_employee_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by_user_id"],
            ["users.id"],
            name="fk_hardware_asset_assignments_assigned_by_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["returned_by_user_id"],
            ["users.id"],
            name="fk_hardware_asset_assignments_returned_by_user_id_users",
            ondelete="RESTRICT",
        ),
    )


def _ensure_index(
    connection,
    name: str,
    columns: list[str],
    *,
    unique: bool = False,
    active_only: bool = False,
) -> None:
    indexes = {
        index["name"]: index
        for index in sa.inspect(connection).get_indexes(TABLE)
    }
    if name in indexes:
        index = indexes[name]
        if (
            index.get("column_names") != columns
            or bool(index.get("unique")) != unique
        ):
            raise RuntimeError(
                f"The existing index {name} has an unexpected definition; "
                "assignment migration stopped."
            )
        if active_only:
            if connection.dialect.name == "postgresql":
                definition = connection.scalar(
                    sa.text(
                        "SELECT indexdef FROM pg_indexes "
                        "WHERE schemaname = current_schema() "
                        "AND indexname = :name"
                    ),
                    {"name": name},
                )
            elif connection.dialect.name == "sqlite":
                definition = connection.scalar(
                    sa.text(
                        "SELECT sql FROM sqlite_master "
                        "WHERE type = 'index' AND name = :name"
                    ),
                    {"name": name},
                )
            else:
                raise RuntimeError(
                    "The active assignment index is supported only on "
                    "PostgreSQL and SQLite."
                )
            if definition is None or re.search(
                r"\bwhere\s*\(?\s*returned_at\s+is\s+null\s*\)?",
                definition,
                re.IGNORECASE,
            ) is None:
                raise RuntimeError(
                    f"The existing index {name} is not a partial active-row "
                    "index; assignment migration stopped."
                )
        return
    if active_only:
        predicate = sa.text("returned_at IS NULL")
        op.create_index(
            name,
            TABLE,
            columns,
            unique=unique,
            postgresql_where=predicate,
            sqlite_where=predicate,
        )
    else:
        op.create_index(name, TABLE, columns, unique=unique)


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if not inspector.has_table("hardware_assets"):
        raise RuntimeError(
            "The hardware_assets table is missing; assignment migration stopped."
        )
    if not inspector.has_table("users"):
        raise RuntimeError(
            "The users table is missing; assignment migration stopped."
        )

    if not inspector.has_table(TABLE):
        _create_assignment_table()
    else:
        table_columns = {
            column["name"]: column
            for column in sa.inspect(connection).get_columns(TABLE)
        }
        required_columns = {
            "id",
            "asset_id",
            "employee_user_id",
            "assigned_by_user_id",
            "assigned_at",
            "returned_by_user_id",
            "returned_at",
        }
        if not required_columns.issubset(table_columns):
            missing = ", ".join(sorted(required_columns - table_columns.keys()))
            raise RuntimeError(
                f"The existing {TABLE} table is incomplete (missing {missing}); "
                "assignment migration stopped."
            )
        required_nonnullable = {
            "id",
            "asset_id",
            "employee_user_id",
            "assigned_by_user_id",
            "assigned_at",
        }
        nullable_columns = [
            column
            for column in required_nonnullable
            if table_columns[column]["nullable"]
        ]
        if nullable_columns:
            raise RuntimeError(
                f"The existing {TABLE} table has nullable required columns "
                f"({', '.join(sorted(nullable_columns))}); assignment migration "
                "stopped."
            )

    foreign_keys = {
        foreign_key.get("name")
        for foreign_key in sa.inspect(connection).get_foreign_keys(TABLE)
    }
    expected_foreign_keys = {
        "fk_hardware_asset_assignments_asset_id_hardware_assets",
        "fk_hardware_asset_assignments_employee_user_id_users",
        "fk_hardware_asset_assignments_assigned_by_user_id_users",
        "fk_hardware_asset_assignments_returned_by_user_id_users",
    }
    if not expected_foreign_keys.issubset(foreign_keys):
        missing = ", ".join(sorted(expected_foreign_keys - foreign_keys))
        raise RuntimeError(
            f"The existing {TABLE} table is missing foreign keys ({missing}); "
            "assignment migration stopped."
        )
    check_constraints = {
        constraint.get("name")
        for constraint in sa.inspect(connection).get_check_constraints(TABLE)
    }
    if "ck_hardware_asset_assignments_return_consistent" not in check_constraints:
        raise RuntimeError(
            f"The existing {TABLE} table is missing its return consistency "
            "constraint; assignment migration stopped."
        )

    _ensure_index(
        connection,
        "ix_hardware_asset_assignments_asset_id",
        ["asset_id"],
    )
    _ensure_index(
        connection,
        "ix_hardware_asset_assignments_employee_user_id",
        ["employee_user_id"],
    )
    _ensure_index(
        connection,
        ACTIVE_INDEX,
        ["asset_id"],
        unique=True,
        active_only=True,
    )


def downgrade() -> None:
    connection = op.get_bind()
    if not sa.inspect(connection).has_table(TABLE):
        return
    assignment_count = connection.scalar(
        sa.text(f"SELECT COUNT(*) FROM {TABLE}")
    )
    if assignment_count:
        raise RuntimeError(
            "Cannot remove hardware assignment history while assignment records exist."
        )
    op.drop_table(TABLE)
