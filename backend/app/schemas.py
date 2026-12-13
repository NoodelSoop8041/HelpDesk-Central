from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

from app.enums import HardwareAssetStatus, TicketPriority, TicketStatus, UserRole


def normalize_email_address(value: object) -> object:
    if isinstance(value, str):
        return value.strip().lower()
    return value


def validate_password_length(value: SecretStr) -> SecretStr:
    password = value.get_secret_value()
    if not password.strip():
        raise ValueError("Password must not be blank.")
    if not 8 <= len(password) <= 128:
        raise ValueError("Password must be between 8 and 128 characters.")
    return value


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    requester: str = Field(min_length=1, max_length=200)
    priority: TicketPriority = TicketPriority.MEDIUM

    @field_validator("title", "description", "requester")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field must not be blank.")
        return value


class TicketStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: TicketStatus


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    requester: str
    priority: TicketPriority
    status: TicketStatus
    created_at: datetime
    updated_at: datetime


class TicketStats(BaseModel):
    total_tickets: int
    open_tickets: int
    in_progress_tickets: int
    resolved_tickets: int


class AdminDashboardStats(BaseModel):
    total_tickets: int
    open_tickets: int
    in_progress_tickets: int
    resolved_tickets: int
    total_hardware_assets: int
    available_assets: int
    assigned_assets: int
    retired_assets: int


class HardwareAssetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_type: str = Field(min_length=1, max_length=100)
    manufacturer: str = Field(min_length=1, max_length=200)
    model: str = Field(min_length=1, max_length=200)
    serial_number: str = Field(min_length=1, max_length=200)
    status: HardwareAssetStatus = HardwareAssetStatus.AVAILABLE

    @field_validator("device_type", "manufacturer", "model", "serial_number")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized_value = value.strip()
        if not normalized_value:
            raise ValueError("This field must not be blank.")
        return normalized_value

    @field_validator("status")
    @classmethod
    def reject_assigned_status(
        cls,
        value: HardwareAssetStatus,
    ) -> HardwareAssetStatus:
        if value is HardwareAssetStatus.ASSIGNED:
            raise ValueError(
                "Use the assignment operation to set an asset to Assigned."
            )
        return value


class HardwareAssetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_type: str | None = Field(default=None, min_length=1, max_length=100)
    manufacturer: str | None = Field(default=None, min_length=1, max_length=200)
    model: str | None = Field(default=None, min_length=1, max_length=200)
    serial_number: str | None = Field(default=None, min_length=1, max_length=200)
    status: HardwareAssetStatus | None = None

    @field_validator("device_type", "manufacturer", "model", "serial_number")
    @classmethod
    def normalize_required_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized_value = value.strip()
        if not normalized_value:
            raise ValueError("This field must not be blank.")
        return normalized_value

    @field_validator("status")
    @classmethod
    def reject_assigned_status(
        cls,
        value: HardwareAssetStatus | None,
    ) -> HardwareAssetStatus | None:
        if value is HardwareAssetStatus.ASSIGNED:
            raise ValueError(
                "Use the assignment operation to set an asset to Assigned."
            )
        return value

    @model_validator(mode="after")
    def validate_update(self) -> "HardwareAssetUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one asset field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Asset fields must not be null.")
        return self


class HardwareAssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_type: str
    manufacturer: str
    model: str
    serial_number: str
    status: HardwareAssetStatus
    created_at: datetime
    updated_at: datetime


class HardwareAssetAssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_user_id: int = Field(gt=0)


class AssignmentUserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr


class HardwareAssetAssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    employee: AssignmentUserRead
    assigned_by: AssignmentUserRead
    assigned_at: datetime
    returned_by: AssignmentUserRead | None
    returned_at: datetime | None


class MyHardwareAssetAssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    assigned_at: datetime
    asset: HardwareAssetRead


class EligibleEmployeeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr


class UserRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: SecretStr

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Full name must not be blank.")
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return normalize_email_address(value)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        return validate_password_length(value)


class UserLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return normalize_email_address(value)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        return validate_password_length(value)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr
    role: UserRole
    created_at: datetime


class AdminUserRead(UserRead):
    is_active: bool


class UserRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized_value = value.strip()
        if not normalized_value:
            raise ValueError("A role-change reason must not be blank.")
        return normalized_value


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
