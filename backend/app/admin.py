from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.enums import UserRole
from app.models import User, UserRoleAudit
from app.schemas import AdminUserRead, UserRoleUpdate

router = APIRouter(prefix="/api/admin/users", tags=["user administration"])


def get_current_administrator(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role != UserRole.ADMINISTRATOR:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )
    return current_user


@router.get("", response_model=list[AdminUserRead])
def list_users(
    db: Session = Depends(get_db),
    _administrator: User = Depends(get_current_administrator),
) -> list[User]:
    return list(db.scalars(select(User).order_by(User.id)))


@router.patch("/{user_id}/role", response_model=AdminUserRead)
def update_user_role(
    user_id: int,
    payload: UserRoleUpdate,
    db: Session = Depends(get_db),
    administrator: User = Depends(get_current_administrator),
) -> User:
    active_administrators = list(
        db.scalars(
            select(User)
            .where(
                User.role == UserRole.ADMINISTRATOR,
                User.is_active.is_(True),
            )
            .order_by(User.id)
            .with_for_update()
        )
    )
    db.refresh(administrator)
    if (
        not administrator.is_active
        or administrator.role != UserRole.ADMINISTRATOR
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required.",
        )

    target_user = db.scalar(
        select(User).where(User.id == user_id).with_for_update()
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    previous_role = target_user.role
    if previous_role == payload.role:
        return target_user

    if (
        target_user.is_active
        and previous_role == UserRole.ADMINISTRATOR
        and payload.role != UserRole.ADMINISTRATOR
        and len(active_administrators) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The last active administrator cannot be demoted.",
        )

    target_user.role = payload.role
    db.add(
        UserRoleAudit(
            target_user_id=target_user.id,
            actor_user_id=administrator.id,
            previous_role=previous_role,
            new_role=payload.role,
            source="admin_api",
            reason=payload.reason,
        )
    )
    try:
        db.commit()
        db.refresh(target_user)
    except SQLAlchemyError:
        db.rollback()
        raise
    return target_user
