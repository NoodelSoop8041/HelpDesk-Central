from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import HardwareAsset
from app.schemas import (
    HardwareAssetCreate,
    HardwareAssetRead,
    HardwareAssetUpdate,
)

router = APIRouter(prefix="/api/assets", tags=["assets"])


def commit_asset(db: Session, asset: HardwareAsset) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        original_error = error.orig
        diagnostic = getattr(original_error, "diag", None)
        constraint_name = getattr(diagnostic, "constraint_name", None)
        error_message = str(original_error).lower()
        if (
            constraint_name == "uq_hardware_assets_serial_number"
            or "uq_hardware_assets_serial_number" in error_message
            or "hardware_assets.serial_number" in error_message
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An asset with this serial number already exists.",
            ) from error
        raise


@router.get("", response_model=list[HardwareAssetRead])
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
    dependencies=[Depends(get_current_user)],
)
def create_asset(
    payload: HardwareAssetCreate,
    db: Session = Depends(get_db),
) -> HardwareAsset:
    asset = HardwareAsset(**payload.model_dump())
    db.add(asset)
    commit_asset(db, asset)
    db.refresh(asset)
    return asset


@router.get("/{asset_id}", response_model=HardwareAssetRead)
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
    dependencies=[Depends(get_current_user)],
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

    commit_asset(db, asset)
    db.refresh(asset)
    return asset
