"""Constrain user roles and add role management state and audit."""

from alembic import op
import sqlalchemy as sa

revision = "20261212_01"
down_revision = None
branch_labels = None
depends_on = None

ALLOWED_ROLES = ("employee", "technician", "administrator")
ROLE_CHECK = "role IN ('employee', 'technician', 'administrator')"


def _role_counts(connection) -> list[tuple[str | None, int]]:
    return list(
        connection.execute(
            sa.text("SELECT role, COUNT(*) FROM users GROUP BY role ORDER BY role")
        )
    )


def _validate_existing_roles(connection) -> None:
    inspector = sa.inspect(connection)
    if not inspector.has_table("users"):
        raise RuntimeError(
            "The users table is missing. Run the application migration bootstrap "
            "command before applying the role-management migration."
        )
    columns = {column["name"] for column in inspector.get_columns("users")}
    if "role" not in columns:
        raise RuntimeError("The users table has no role column; migration stopped.")

    counts = _role_counts(connection)
    invalid = [
        f"{role!r} ({count})"
        for role, count in counts
        if role not in ALLOWED_ROLES
    ]
    summary = ", ".join(f"{role}={count}" for role, count in counts) or "no users"
    print(f"Existing user role counts: {summary}")
    if invalid:
        raise RuntimeError(
            "Unknown user role values were found: "
            + ", ".join(invalid)
            + ". Review and explicitly resolve these accounts before migrating; "
            "no user roles were changed."
        )


def _create_audit_table() -> None:
    op.create_table(
        "user_role_audits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("target_user_id", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("previous_role", sa.String(length=32), nullable=True),
        sa.Column("new_role", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "previous_role IS NULL OR previous_role IN "
            "('employee', 'technician', 'administrator')",
            name="ck_user_role_audits_previous_role_valid",
        ),
        sa.CheckConstraint(
            "new_role IN ('employee', 'technician', 'administrator')",
            name="ck_user_role_audits_new_role_valid",
        ),
        sa.CheckConstraint(
            "source IN ('admin_api', 'bootstrap_cli')",
            name="ck_user_role_audits_source_valid",
        ),
        sa.ForeignKeyConstraint(
            ["target_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
    )


def upgrade() -> None:
    connection = op.get_bind()
    _validate_existing_roles(connection)

    inspector = sa.inspect(connection)
    columns = {column["name"] for column in inspector.get_columns("users")}
    check_names = {
        constraint.get("name")
        for constraint in inspector.get_check_constraints("users")
    }

    if "is_active" not in columns or "ck_users_role_valid" not in check_names:
        with op.batch_alter_table("users") as batch_op:
            if "is_active" not in columns:
                batch_op.add_column(
                    sa.Column(
                        "is_active",
                        sa.Boolean(),
                        server_default=sa.true(),
                        nullable=False,
                    )
                )
            if "ck_users_role_valid" not in check_names:
                batch_op.create_check_constraint(
                    "ck_users_role_valid",
                    ROLE_CHECK,
                )

    if not sa.inspect(connection).has_table("user_role_audits"):
        _create_audit_table()


def downgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    if inspector.has_table("user_role_audits"):
        audit_count = connection.scalar(
            sa.text("SELECT COUNT(*) FROM user_role_audits")
        )
        if audit_count:
            raise RuntimeError(
                "Cannot downgrade while user-role audit records exist."
            )
        op.drop_table("user_role_audits")

    columns = {column["name"] for column in inspector.get_columns("users")}
    check_names = {
        constraint.get("name")
        for constraint in inspector.get_check_constraints("users")
    }
    if "is_active" in columns:
        inactive_count = connection.scalar(
            sa.text("SELECT COUNT(*) FROM users WHERE NOT is_active")
        )
        if inactive_count:
            raise RuntimeError("Cannot downgrade while inactive users exist.")

    if "is_active" in columns or "ck_users_role_valid" in check_names:
        with op.batch_alter_table("users") as batch_op:
            if "ck_users_role_valid" in check_names:
                batch_op.drop_constraint("ck_users_role_valid", type_="check")
            if "is_active" in columns:
                batch_op.drop_column("is_active")
