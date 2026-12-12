from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import get_current_technician_or_administrator
from app.database import get_db
from app.models import HardwareAsset
from app.schemas import (
    HardwareAssetCreate,
    HardwareAssetRead,
    HardwareAssetUpdate,
)

router = APIRouter(prefix="/api/assets", tags=["assets"])


def _is_duplicate_serial_number(error: IntegrityError) -> bool:
    original_error = error.orig
    diagnostic = getattr(original_error, "diag", None)
    constraint_name = getattr(diagnostic, "constraint_name", None)
    error_message = str(original_error).lower()
    return (
        constraint_name == "uq_hardware_assets_serial_number"
        or "uq_hardware_assets_serial_number" in error_message
        or "hardware_assets.serial_number" in error_message
    )


def _persist_asset(db: Session, asset: HardwareAsset) -> HardwareAsset:
    try:
        db.add(asset)
        db.commit()
        db.refresh(asset)
    except IntegrityError as error:
        db.rollback()
        if _is_duplicate_serial_number(error):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An asset with this serial number already exists.",
            ) from error
        raise
    except SQLAlchemyError:
        db.rollback()
        raise
    return asset


@router.get(
    "",
    response_model=list[HardwareAssetRead],
    dependencies=[Depends(get_current_technician_or_administrator)],
)
def list_assets(db: Session = Depends(get_db)) -> list[HardwareAsset]:
    return list(
        db.scalars(
            select(HardwareAsset).order_by(
                HardwareAsset.device_type,
                HardwareAsset.manufacturer,
                HardwareAsset.model,
                HardwareAsset.id,
            )
        )
    )


@router.post(
    "",
    response_model=HardwareAssetRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_technician_or_administrator)],
)
def create_asset(
    payload: HardwareAssetCreate,
    db: Session = Depends(get_db),
) -> HardwareAsset:
    asset = HardwareAsset(**payload.model_dump())
    return _persist_asset(db, asset)


@router.get(
    "/{asset_id}",
    response_model=HardwareAssetRead,
    dependencies=[Depends(get_current_technician_or_administrator)],
)
def get_asset(asset_id: int, db: Session = Depends(get_db)) -> HardwareAsset:
    asset = db.get(HardwareAsset, asset_id)
    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found.",
        )
    return asset


@router.patch(
    "/{asset_id}",
    response_model=HardwareAssetRead,
    dependencies=[Depends(get_current_technician_or_administrator)],
)
def update_asset(
    asset_id: int,
    payload: HardwareAssetUpdate,
    db: Session = Depends(get_db),
) -> HardwareAsset:
    asset = db.get(HardwareAsset, asset_id)
    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found.",
        )

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(asset, field, value)

    return _persist_asset(db, asset)
