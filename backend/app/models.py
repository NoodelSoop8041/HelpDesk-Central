from datetime import datetime, timezone
from enum import Enum as PythonEnum

from sqlalchemy import Boolean, CheckConstraint, DateTime, Enum as SQLAlchemyEnum
from sqlalchemy import (
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.enums import (
    AssetStatus,
    HardwareAssetStatus,
    TicketPriority,
    TicketStatus,
    UserRole,
)


def enum_values(enum_type: type[PythonEnum]) -> list[str]:
    return [member.value for member in enum_type]


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="ck_tickets_title_nonempty"),
        CheckConstraint(
            "length(trim(description)) > 0",
            name="ck_tickets_description_nonempty",
        ),
        CheckConstraint(
            "length(trim(requester)) > 0",
            name="ck_tickets_requester_nonempty",
        ),
        Index("ix_tickets_submitted_by_user_id", "submitted_by_user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    requester: Mapped[str] = mapped_column(String(200), nullable=False)
    submitted_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "users.id",
            name="fk_tickets_submitted_by_user_id_users",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )
    submitted_by: Mapped["User | None"] = relationship(
        back_populates="submitted_tickets",
    )
    priority: Mapped[TicketPriority] = mapped_column(
        SQLAlchemyEnum(
            TicketPriority,
            name="ticket_priority",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
        ),
        nullable=False,
        default=TicketPriority.MEDIUM,
        server_default=TicketPriority.MEDIUM.value,
    )
    status: Mapped[TicketStatus] = mapped_column(
        SQLAlchemyEnum(
            TicketStatus,
            name="ticket_status",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
        ),
        nullable=False,
        default=TicketStatus.OPEN,
        server_default=TicketStatus.OPEN.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        onupdate=func.now(),
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint(
            "length(trim(full_name)) > 0",
            name="ck_users_full_name_nonempty",
        ),
        CheckConstraint(
            "role IN ('employee', 'technician', 'administrator')",
            name="ck_users_role_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SQLAlchemyEnum(
            UserRole,
            name="user_role",
            native_enum=False,
            create_constraint=False,
            values_callable=enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=UserRole.EMPLOYEE,
        server_default=UserRole.EMPLOYEE.value,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    submitted_tickets: Mapped[list[Ticket]] = relationship(
        back_populates="submitted_by",
    )
    hardware_assignments: Mapped[list["HardwareAssetAssignment"]] = relationship(
        back_populates="employee",
        foreign_keys="HardwareAssetAssignment.employee_user_id",
    )
    hardware_assignments_created: Mapped[
        list["HardwareAssetAssignment"]
    ] = relationship(
        back_populates="assigned_by",
        foreign_keys="HardwareAssetAssignment.assigned_by_user_id",
    )
    hardware_assignments_returned: Mapped[
        list["HardwareAssetAssignment"]
    ] = relationship(
        back_populates="returned_by",
        foreign_keys="HardwareAssetAssignment.returned_by_user_id",
    )


class UserRoleAudit(Base):
    __tablename__ = "user_role_audits"
    __table_args__ = (
        CheckConstraint(
            "previous_role IS NULL OR previous_role IN "
            "('employee', 'technician', 'administrator')",
            name="ck_user_role_audits_previous_role_valid",
        ),
        CheckConstraint(
            "new_role IN ('employee', 'technician', 'administrator')",
            name="ck_user_role_audits_new_role_valid",
        ),
        CheckConstraint(
            "source IN ('admin_api', 'bootstrap_cli')",
            name="ck_user_role_audits_source_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    target_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
    )
    previous_role: Mapped[UserRole | None] = mapped_column(
        SQLAlchemyEnum(
            UserRole,
            name="user_role_audit_previous",
            native_enum=False,
            create_constraint=False,
            values_callable=enum_values,
            validate_strings=True,
        ),
    )
    new_role: Mapped[UserRole] = mapped_column(
        SQLAlchemyEnum(
            UserRole,
            name="user_role_audit_new",
            native_enum=False,
            create_constraint=False,
            values_callable=enum_values,
            validate_strings=True,
        ),
        nullable=False,
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("asset_tag", name="uq_assets_asset_tag"),
        CheckConstraint(
            "length(trim(asset_tag)) > 0",
            name="ck_assets_asset_tag_nonempty",
        ),
        CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_assets_name_nonempty",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_tag: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(String(100))
    manufacturer: Mapped[str | None] = mapped_column(String(200))
    model: Mapped[str | None] = mapped_column(String(200))
    serial_number: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[AssetStatus] = mapped_column(
        SQLAlchemyEnum(
            AssetStatus,
            name="asset_status",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
        ),
        nullable=False,
        default=AssetStatus.AVAILABLE,
        server_default=AssetStatus.AVAILABLE.value,
    )
    assigned_employee: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )


class HardwareAsset(Base):
    __tablename__ = "hardware_assets"
    __table_args__ = (
        UniqueConstraint("serial_number", name="uq_hardware_assets_serial_number"),
        CheckConstraint(
            "length(trim(device_type)) > 0",
            name="ck_hardware_assets_device_type_nonempty",
        ),
        CheckConstraint(
            "length(trim(manufacturer)) > 0",
            name="ck_hardware_assets_manufacturer_nonempty",
        ),
        CheckConstraint(
            "length(trim(model)) > 0",
            name="ck_hardware_assets_model_nonempty",
        ),
        CheckConstraint(
            "length(trim(serial_number)) > 0",
            name="ck_hardware_assets_serial_number_nonempty",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    device_type: Mapped[str] = mapped_column(String(100), nullable=False)
    manufacturer: Mapped[str] = mapped_column(String(200), nullable=False)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    serial_number: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[HardwareAssetStatus] = mapped_column(
        SQLAlchemyEnum(
            HardwareAssetStatus,
            name="hardware_asset_status",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
        ),
        nullable=False,
        default=HardwareAssetStatus.AVAILABLE,
        server_default=HardwareAssetStatus.AVAILABLE.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        onupdate=func.now(),
    )
    assignments: Mapped[list["HardwareAssetAssignment"]] = relationship(
        back_populates="asset",
    )


class HardwareAssetAssignment(Base):
    __tablename__ = "hardware_asset_assignments"
    __table_args__ = (
        CheckConstraint(
            "(returned_at IS NULL AND returned_by_user_id IS NULL) OR "
            "(returned_at IS NOT NULL AND returned_by_user_id IS NOT NULL)",
            name="ck_hardware_asset_assignments_return_consistent",
        ),
        Index("ix_hardware_asset_assignments_asset_id", "asset_id"),
        Index(
            "ix_hardware_asset_assignments_employee_user_id",
            "employee_user_id",
        ),
        Index(
            "uq_hardware_asset_assignments_active_asset",
            "asset_id",
            unique=True,
            postgresql_where=text("returned_at IS NULL"),
            sqlite_where=text("returned_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(
        ForeignKey(
            "hardware_assets.id",
            name="fk_hardware_asset_assignments_asset_id_hardware_assets",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    employee_user_id: Mapped[int] = mapped_column(
        ForeignKey(
            "users.id",
            name="fk_hardware_asset_assignments_employee_user_id_users",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    assigned_by_user_id: Mapped[int] = mapped_column(
        ForeignKey(
            "users.id",
            name="fk_hardware_asset_assignments_assigned_by_user_id_users",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    returned_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "users.id",
            name="fk_hardware_asset_assignments_returned_by_user_id_users",
            ondelete="RESTRICT",
        ),
    )
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    asset: Mapped[HardwareAsset] = relationship(back_populates="assignments")
    employee: Mapped[User] = relationship(
        back_populates="hardware_assignments",
        foreign_keys=[employee_user_id],
    )
    assigned_by: Mapped[User] = relationship(
        back_populates="hardware_assignments_created",
        foreign_keys=[assigned_by_user_id],
    )
    returned_by: Mapped[User | None] = relationship(
        back_populates="hardware_assignments_returned",
        foreign_keys=[returned_by_user_id],
    )
