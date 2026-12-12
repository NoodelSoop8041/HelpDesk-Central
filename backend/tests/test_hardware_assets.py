from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.enums import HardwareAssetStatus
from app.models import HardwareAsset


@pytest.fixture
def db_session(client):
    with SessionLocal() as session:
        yield session


def new_hardware_asset(**overrides: Any) -> HardwareAsset:
    values = {
        "device_type": "Laptop",
        "manufacturer": "Example Corp",
        "model": "ProBook 450",
        "serial_number": "SN-1001",
    }
    values.update(overrides)
    return HardwareAsset(**values)


def test_hardware_asset_can_be_created(db_session) -> None:
    asset = new_hardware_asset()
    db_session.add(asset)
    db_session.commit()
    db_session.refresh(asset)

    assert asset.id > 0
    assert asset.device_type == "Laptop"
    assert asset.manufacturer == "Example Corp"
    assert asset.model == "ProBook 450"
    assert asset.serial_number == "SN-1001"
    assert asset.status is HardwareAssetStatus.AVAILABLE
    assert asset.created_at is not None
    assert asset.updated_at is not None


def test_hardware_asset_rejects_duplicate_serial_number(db_session) -> None:
    db_session.add(new_hardware_asset())
    db_session.commit()
    db_session.add(new_hardware_asset(model="Different model"))

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_hardware_asset_status_defaults_to_available(db_session) -> None:
    asset = new_hardware_asset()
    db_session.add(asset)
    db_session.commit()
    db_session.refresh(asset)

    assert asset.status is HardwareAssetStatus.AVAILABLE


def test_hardware_asset_rejects_unsupported_status(db_session) -> None:
    db_session.add(new_hardware_asset(status="In Repair"))

    with pytest.raises(IntegrityError):
        db_session.flush()


@pytest.mark.parametrize(
    "required_field",
    ("device_type", "manufacturer", "model", "serial_number"),
)
def test_hardware_asset_requires_all_hardware_fields(
    db_session,
    required_field: str,
) -> None:
    values = {
        "device_type": "Laptop",
        "manufacturer": "Example Corp",
        "model": "ProBook 450",
        "serial_number": "SN-1001",
    }
    values.pop(required_field)
    db_session.add(HardwareAsset(**values))

    with pytest.raises(IntegrityError):
        db_session.flush()


@pytest.mark.parametrize(
    "field",
    ("device_type", "manufacturer", "model", "serial_number"),
)
def test_hardware_asset_rejects_blank_hardware_fields(
    db_session,
    field: str,
) -> None:
    db_session.add(new_hardware_asset(**{field: "  "}))

    with pytest.raises(IntegrityError):
        db_session.flush()
