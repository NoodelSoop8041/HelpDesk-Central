import argparse
from getpass import getpass

from pydantic import EmailStr, SecretStr, TypeAdapter
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.enums import UserRole
from app.migrate import upgrade_database
from app.models import User, UserRoleAudit
from app.security import hash_password
from app.schemas import validate_password_length

BOOTSTRAP_LOCK_ID = 48103212


def _normalize_email(email: str) -> str:
    return str(TypeAdapter(EmailStr).validate_python(email.strip())).lower()


def provision_initial_administrator(
    db: Session,
    *,
    email: str,
    full_name: str,
    verified_by: str,
    approval_reference: str,
    confirmation: str,
    password: str | None,
) -> User:
    email = _normalize_email(email)
    full_name = full_name.strip()
    verified_by = verified_by.strip()
    approval_reference = approval_reference.strip()
    expected_confirmation = f"BOOTSTRAP ADMIN {email}"

    if not full_name or len(full_name) > 200:
        raise ValueError("Full name must be between 1 and 200 characters.")
    if not verified_by or len(verified_by) > 200:
        raise ValueError("Verified-by identity must be between 1 and 200 characters.")
    if not approval_reference or len(approval_reference) > 200:
        raise ValueError("Approval reference must be between 1 and 200 characters.")
    if confirmation != expected_confirmation:
        raise ValueError(f'Type "{expected_confirmation}" to confirm provisioning.')
    reason = (
        f"Initial administrator bootstrap; verified by {verified_by}; "
        f"approval reference {approval_reference}"
    )
    if len(reason) > 500:
        raise ValueError("Verification details exceed the audit reason limit.")

    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": BOOTSTRAP_LOCK_ID},
        )

    existing_administrator = db.scalar(
        select(User.id)
        .where(User.role == UserRole.ADMINISTRATOR)
        .limit(1)
        .with_for_update()
    )
    if existing_administrator is not None:
        raise ValueError(
            "An administrator already exists; initial bootstrap is disabled."
        )

    target_user = db.scalar(
        select(User).where(User.email == email).with_for_update()
    )
    if target_user is not None:
        if target_user.role != UserRole.EMPLOYEE or not target_user.is_active:
            raise ValueError(
                "The email belongs to a non-employee or inactive account; "
                "no account was changed."
            )
        if password is not None:
            raise ValueError(
                "Do not replace an existing employee password during bootstrap."
            )
        previous_role = target_user.role
    else:
        if password is None:
            raise ValueError("A password is required for a new administrator.")
        password = validate_password_length(SecretStr(password)).get_secret_value()
        target_user = User(
            full_name=full_name,
            email=email,
            hashed_password=hash_password(password),
            role=UserRole.ADMINISTRATOR,
        )
        db.add(target_user)
        previous_role = None

    target_user.role = UserRole.ADMINISTRATOR
    try:
        db.flush()
        db.add(
            UserRoleAudit(
                target_user_id=target_user.id,
                actor_user_id=None,
                previous_role=previous_role,
                new_role=UserRole.ADMINISTRATOR,
                source="bootstrap_cli",
                reason=reason,
            )
        )
        db.commit()
        db.refresh(target_user)
    except SQLAlchemyError:
        db.rollback()
        raise
    return target_user


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Provision the initial HelpDesk Central administrator."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    bootstrap_parser = subparsers.add_parser("bootstrap-admin")
    bootstrap_parser.add_argument("--email", required=True)
    bootstrap_parser.add_argument("--full-name", required=True)
    bootstrap_parser.add_argument("--verified-by", required=True)
    bootstrap_parser.add_argument("--approval-reference", required=True)
    arguments = parser.parse_args()

    upgrade_database()
    email = _normalize_email(arguments.email)
    with SessionLocal() as db:
        existing_user = db.scalar(select(User).where(User.email == email))
        password = None
        if existing_user is None:
            password = getpass("New administrator password: ")
            password_confirmation = getpass("Confirm administrator password: ")
            if password != password_confirmation:
                raise ValueError("Passwords do not match.")

        confirmation = input(
            f'Type "BOOTSTRAP ADMIN {email}" to continue: '
        )
        user = provision_initial_administrator(
            db,
            email=email,
            full_name=arguments.full_name,
            verified_by=arguments.verified_by,
            approval_reference=arguments.approval_reference,
            confirmation=confirmation,
            password=password,
        )

    print(f"Administrator provisioned for {user.email} (user ID {user.id}).")


if __name__ == "__main__":
    main()
