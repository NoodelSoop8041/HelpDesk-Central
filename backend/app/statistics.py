from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import HardwareAssetStatus, TicketStatus
from app.models import HardwareAsset, Ticket


def get_ticket_status_counts(db: Session) -> dict[TicketStatus, int]:
    return dict(
        db.execute(
            select(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)
        ).all()
    )


def get_hardware_asset_status_counts(
    db: Session,
) -> dict[HardwareAssetStatus, int]:
    return dict(
        db.execute(
            select(HardwareAsset.status, func.count(HardwareAsset.id)).group_by(
                HardwareAsset.status
            )
        ).all()
    )
