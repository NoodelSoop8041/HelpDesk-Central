"""Add nullable ticket ownership for employee submissions."""

from alembic import op
import sqlalchemy as sa

revision = "20261212_02"
down_revision = "20261212_01"
branch_labels = None
depends_on = None

OWNER_COLUMN = "submitted_by_user_id"
OWNER_FOREIGN_KEY = "fk_tickets_submitted_by_user_id_users"
OWNER_INDEX = "ix_tickets_submitted_by_user_id"


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if not inspector.has_table("tickets"):
        raise RuntimeError(
            "The tickets table is missing; ticket ownership migration stopped."
        )

    columns = {column["name"] for column in inspector.get_columns("tickets")}
    foreign_keys = inspector.get_foreign_keys("tickets")
    owner_foreign_key_exists = any(
        foreign_key.get("name") == OWNER_FOREIGN_KEY
        or (
            foreign_key.get("constrained_columns") == [OWNER_COLUMN]
            and foreign_key.get("referred_table") == "users"
        )
        for foreign_key in foreign_keys
    )

    if OWNER_COLUMN not in columns or not owner_foreign_key_exists:
        with op.batch_alter_table("tickets") as batch_op:
            if OWNER_COLUMN not in columns:
                batch_op.add_column(
                    sa.Column(OWNER_COLUMN, sa.Integer(), nullable=True)
                )
            if not owner_foreign_key_exists:
                batch_op.create_foreign_key(
                    OWNER_FOREIGN_KEY,
                    "users",
                    [OWNER_COLUMN],
                    ["id"],
                    ondelete="RESTRICT",
                )

    index_names = {
        index["name"] for index in sa.inspect(connection).get_indexes("tickets")
    }
    if OWNER_INDEX not in index_names:
        op.create_index(OWNER_INDEX, "tickets", [OWNER_COLUMN])


def downgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if not inspector.has_table("tickets"):
        return

    columns = {column["name"] for column in inspector.get_columns("tickets")}
    if OWNER_COLUMN not in columns:
        return

    owned_ticket_count = connection.scalar(
        sa.text(
            "SELECT COUNT(*) FROM tickets WHERE submitted_by_user_id IS NOT NULL"
        )
    )
    if owned_ticket_count:
        raise RuntimeError(
            "Cannot remove ticket ownership while owned tickets exist."
        )

    index_names = {
        index["name"] for index in inspector.get_indexes("tickets")
    }
    if OWNER_INDEX in index_names:
        op.drop_index(OWNER_INDEX, table_name="tickets")

    foreign_key = next(
        (
            constraint
            for constraint in inspector.get_foreign_keys("tickets")
            if constraint.get("name") == OWNER_FOREIGN_KEY
            or (
                constraint.get("constrained_columns") == [OWNER_COLUMN]
                and constraint.get("referred_table") == "users"
            )
        ),
        None,
    )
    with op.batch_alter_table("tickets") as batch_op:
        if foreign_key is not None and foreign_key.get("name") is not None:
            batch_op.drop_constraint(
                foreign_key["name"],
                type_="foreignkey",
            )
        batch_op.drop_column(OWNER_COLUMN)
