from concurrent.futures import ThreadPoolExecutor
from os import getenv
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.assets import assign_asset
from app.database import Base
from app.enums import HardwareAssetStatus, UserRole
from app.models import HardwareAsset, HardwareAssetAssignment, User
from app.schemas import HardwareAssetAssignmentCreate


POSTGRES_URL = getenv("HELPDESK_TEST_POSTGRES_URL")


@pytest.mark.skipif(
    not POSTGRES_URL,
    reason="Set HELPDESK_TEST_POSTGRES_URL to run PostgreSQL concurrency tests.",
)
def test_concurrent_assignment_requests_serialize_on_the_asset_row() -> None:
    postgres_url = POSTGRES_URL
    if postgres_url is None:
        pytest.skip(
            "Set HELPDESK_TEST_POSTGRES_URL to run PostgreSQL concurrency tests."
        )
    schema = f"assignment_race_{uuid4().hex}"
    admin_engine = create_engine(postgres_url)
    with admin_engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    admin_engine.dispose()
    engine = create_engine(
        postgres_url,
        connect_args={"options": f"-csearch_path={schema}"},
    )

    try:
        Base.metadata.create_all(engine)
        test_session = sessionmaker(
            bind=engine,
            autoflush=False,
            expire_on_commit=False,
        )
        with test_session() as session:
            actor = User(
                full_name="Assignment Technician",
                email="assignment-technician@example.com",
                hashed_password="test-hash",
                role=UserRole.TECHNICIAN,
            )
            employee = User(
                full_name="Assignment Employee",
                email="assignment-employee@example.com",
                hashed_password="test-hash",
                role=UserRole.EMPLOYEE,
            )
            asset = HardwareAsset(
                device_type="Laptop",
                manufacturer="Example Corp",
                model="Concurrent Assignment",
                serial_number="CONCURRENT-1",
                status=HardwareAssetStatus.AVAILABLE,
            )
            session.add_all((actor, employee, asset))
            session.commit()
            actor_id = actor.id
            employee_id = employee.id
            asset_id = asset.id

        barrier = Barrier(2)

        def attempt_assignment() -> int:
            with test_session() as session:
                actor = session.get(User, actor_id)
                assert actor is not None
                barrier.wait(timeout=10)
                try:
                    assign_asset(
                        asset_id,
                        HardwareAssetAssignmentCreate(
                            employee_user_id=employee_id
                        ),
                        actor,
                        session,
                    )
                    return 201
                except HTTPException as error:
                    assert error.status_code is not None
                    return error.status_code

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(
                executor.map(lambda _: attempt_assignment(), range(2))
            )

        assert sorted(outcomes) == [201, 409]
        with test_session() as session:
            asset = session.get(HardwareAsset, asset_id)
            assert asset is not None
            assert asset.status is HardwareAssetStatus.ASSIGNED
            assert session.scalar(
                select(HardwareAssetAssignment.id).where(
                    HardwareAssetAssignment.asset_id == asset_id,
                    HardwareAssetAssignment.returned_at.is_(None),
                )
            ) is not None
            assignment_count = len(
                list(
                    session.scalars(
                        select(HardwareAssetAssignment).where(
                            HardwareAssetAssignment.asset_id == asset_id
                        )
                    )
                )
            )
            assert assignment_count == 1
    finally:
        admin_engine = create_engine(postgres_url)
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin_engine.dispose()
        engine.dispose()
