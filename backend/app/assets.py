from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.auth import (
    get_current_employee,
    get_current_technician_or_administrator,
)
from app.database import get_db
from app.enums import HardwareAssetStatus, UserRole
from app.models import HardwareAsset, HardwareAssetAssignment, User
from app.schemas import (
    EligibleEmployeeRead,
    HardwareAssetAssignmentCreate,
    HardwareAssetAssignmentRead,
    HardwareAssetCreate,
    HardwareAssetRead,
    HardwareAssetUpdate,
    MyHardwareAssetAssignmentRead,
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


def _lock_asset(db: Session, asset_id: int) -> HardwareAsset:
    asset = db.scalar(
        select(HardwareAsset)
        .where(HardwareAsset.id == asset_id)
        .with_for_update()
    )
    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found.",
        )
    return asset


def _active_assignment(
    db: Session,
    asset_id: int,
    *,
    lock: bool = False,
) -> HardwareAssetAssignment | None:
    query = select(HardwareAssetAssignment).where(
        HardwareAssetAssignment.asset_id == asset_id,
        HardwareAssetAssignment.returned_at.is_(None),
    )
    if lock:
        query = query.with_for_update()
    return db.scalar(query)


def _lock_eligible_employee(db: Session, employee_user_id: int) -> User:
    employee = db.scalar(
        select(User)
        .where(
            User.id == employee_user_id,
            User.role == UserRole.EMPLOYEE,
            User.is_active.is_(True),
        )
        .with_for_update()
    )
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The selected account must be an active employee.",
        )
    return employee


def _raise_assignment_conflict(detail: str) -> None:
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=detail,
    )


def _is_active_assignment_conflict(error: IntegrityError) -> bool:
    original_error = error.orig
    diagnostic = getattr(original_error, "diag", None)
    constraint_name = getattr(diagnostic, "constraint_name", None)
    error_message = str(original_error).lower()
    return (
        constraint_name == "uq_hardware_asset_assignments_active_asset"
        or "uq_hardware_asset_assignments_active_asset" in error_message
        or "hardware_asset_assignments.asset_id" in error_message
    )


def _get_assignment_for_asset(
    db: Session,
    asset: HardwareAsset,
    assignment_id: int,
) -> HardwareAssetAssignment:
    assignment = db.scalar(
        select(HardwareAssetAssignment)
        .where(HardwareAssetAssignment.id == assignment_id)
        .with_for_update()
    )
    if assignment is None:
        if (
            asset.status is HardwareAssetStatus.ASSIGNED
            and _active_assignment(db, asset.id) is None
        ):
            _raise_assignment_conflict(
                "This asset has no verified active assignment; staff "
                "reconciliation is required."
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found for this asset.",
        )
    if assignment.asset_id != asset.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assignment not found for this asset.",
        )
    if assignment.returned_at is not None:
        _raise_assignment_conflict("This assignment has already been returned.")
    if asset.status is not HardwareAssetStatus.ASSIGNED:
        _raise_assignment_conflict(
            "The asset status does not match its active assignment."
        )
    return assignment


@router.get(
    "/my",
    response_model=list[MyHardwareAssetAssignmentRead],
)
def list_my_assets(
    current_user: User = Depends(get_current_employee),
    db: Session = Depends(get_db),
) -> list[HardwareAssetAssignment]:
    return list(
        db.scalars(
            select(HardwareAssetAssignment)
            .options(selectinload(HardwareAssetAssignment.asset))
            .where(
                HardwareAssetAssignment.employee_user_id == current_user.id,
                HardwareAssetAssignment.returned_at.is_(None),
            )
            .order_by(
                HardwareAssetAssignment.assigned_at.desc(),
                HardwareAssetAssignment.id.desc(),
            )
        )
    )


@router.get(
    "/eligible-employees",
    response_model=list[EligibleEmployeeRead],
    dependencies=[Depends(get_current_technician_or_administrator)],
)
def list_eligible_employees(db: Session = Depends(get_db)) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(
                User.role == UserRole.EMPLOYEE,
                User.is_active.is_(True),
            )
            .order_by(User.full_name, User.email, User.id)
        )
    )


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


@router.post(
    "/{asset_id}/assignments",
    response_model=HardwareAssetAssignmentRead,
    status_code=status.HTTP_201_CREATED,
)
def assign_asset(
    asset_id: int,
    payload: HardwareAssetAssignmentCreate,
    current_user: User = Depends(get_current_technician_or_administrator),
    db: Session = Depends(get_db),
) -> HardwareAssetAssignment:
    try:
        asset = _lock_asset(db, asset_id)
        if asset.status is not HardwareAssetStatus.AVAILABLE:
            _raise_assignment_conflict(
                "Only Available assets without an active assignment can be assigned."
            )
        if _active_assignment(db, asset.id, lock=True) is not None:
            _raise_assignment_conflict(
                "This asset already has an active assignment."
            )

        employee = _lock_eligible_employee(db, payload.employee_user_id)
        assignment = HardwareAssetAssignment(
            asset=asset,
            employee=employee,
            assigned_by=current_user,
        )
        asset.status = HardwareAssetStatus.ASSIGNED
        db.add(assignment)
        db.commit()
        db.refresh(assignment)
    except IntegrityError as error:
        db.rollback()
        if _is_active_assignment_conflict(error):
            _raise_assignment_conflict(
                "This asset already has an active assignment."
            )
        raise
    except SQLAlchemyError:
        db.rollback()
        raise
    return assignment


@router.post(
    "/{asset_id}/assignments/{assignment_id}/reassign",
    response_model=HardwareAssetAssignmentRead,
)
def reassign_asset(
    asset_id: int,
    assignment_id: int,
    payload: HardwareAssetAssignmentCreate,
    current_user: User = Depends(get_current_technician_or_administrator),
    db: Session = Depends(get_db),
) -> HardwareAssetAssignment:
    try:
        asset = _lock_asset(db, asset_id)
        assignment = _get_assignment_for_asset(db, asset, assignment_id)
        if _active_assignment(db, asset.id, lock=True) is None:
            _raise_assignment_conflict(
                "This asset has no verified active assignment."
            )

        employee = _lock_eligible_employee(db, payload.employee_user_id)
        if employee.id == assignment.employee_user_id:
            _raise_assignment_conflict(
                "The asset is already assigned to this employee."
            )
        assignment.returned_by = current_user
        assignment.returned_at = datetime.now(timezone.utc)
        db.flush()

        replacement = HardwareAssetAssignment(
            asset=asset,
            employee=employee,
            assigned_by=current_user,
        )
        db.add(replacement)
        db.commit()
        db.refresh(replacement)
    except IntegrityError as error:
        db.rollback()
        if _is_active_assignment_conflict(error):
            _raise_assignment_conflict(
                "This asset already has an active assignment."
            )
        raise
    except SQLAlchemyError:
        db.rollback()
        raise
    return replacement


@router.post(
    "/{asset_id}/assignments/{assignment_id}/return",
    response_model=HardwareAssetAssignmentRead,
)
def return_asset(
    asset_id: int,
    assignment_id: int,
    current_user: User = Depends(get_current_technician_or_administrator),
    db: Session = Depends(get_db),
) -> HardwareAssetAssignment:
    try:
        asset = _lock_asset(db, asset_id)
        assignment = _get_assignment_for_asset(db, asset, assignment_id)
        assignment.returned_by = current_user
        assignment.returned_at = datetime.now(timezone.utc)
        asset.status = HardwareAssetStatus.AVAILABLE
        db.commit()
        db.refresh(assignment)
    except SQLAlchemyError:
        db.rollback()
        raise
    return assignment


@router.get(
    "/{asset_id}/assignments",
    response_model=list[HardwareAssetAssignmentRead],
    dependencies=[Depends(get_current_technician_or_administrator)],
)
def list_asset_assignments(
    asset_id: int,
    db: Session = Depends(get_db),
) -> list[HardwareAssetAssignment]:
    asset = db.get(HardwareAsset, asset_id)
    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found.",
        )
    return list(
        db.scalars(
            select(HardwareAssetAssignment)
            .options(
                selectinload(HardwareAssetAssignment.employee),
                selectinload(HardwareAssetAssignment.assigned_by),
                selectinload(HardwareAssetAssignment.returned_by),
            )
            .where(HardwareAssetAssignment.asset_id == asset_id)
            .order_by(
                HardwareAssetAssignment.assigned_at.desc(),
                HardwareAssetAssignment.id.desc(),
            )
        )
    )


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
    try:
        asset = _lock_asset(db, asset_id)
        updates = payload.model_dump(exclude_unset=True)
        requested_status = updates.get("status")
        if requested_status is not None:
            if requested_status is HardwareAssetStatus.ASSIGNED:
                _raise_assignment_conflict(
                    "Use the assignment operation to set an asset to Assigned."
                )
            if requested_status is HardwareAssetStatus.AVAILABLE:
                if asset.status is not HardwareAssetStatus.AVAILABLE:
                    _raise_assignment_conflict(
                        "Only assignment return operations can make an asset Available."
                    )
            elif requested_status is HardwareAssetStatus.RETIRED:
                if _active_assignment(db, asset.id, lock=True) is not None:
                    _raise_assignment_conflict(
                        "Return the active assignment before retiring this asset."
                    )
                if asset.status is HardwareAssetStatus.ASSIGNED:
                    _raise_assignment_conflict(
                        "This Assigned asset requires staff reconciliation before "
                        "its status can change."
                    )

        for field, value in updates.items():
            setattr(asset, field, value)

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
