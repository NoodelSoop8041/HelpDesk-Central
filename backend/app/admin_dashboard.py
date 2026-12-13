from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import get_current_administrator
from app.database import get_db
from app.enums import HardwareAssetStatus, TicketStatus
from app.schemas import AdminDashboardStats
from app.statistics import (
    get_hardware_asset_status_counts,
    get_ticket_status_counts,
)

router = APIRouter(prefix="/api/admin/dashboard", tags=["admin dashboard"])


@router.get(
    "/stats",
    response_model=AdminDashboardStats,
    dependencies=[Depends(get_current_administrator)],
)
def get_admin_dashboard_stats(db: Session = Depends(get_db)) -> AdminDashboardStats:
    ticket_counts = get_ticket_status_counts(db)
    asset_counts = get_hardware_asset_status_counts(db)

    return AdminDashboardStats(
        total_tickets=sum(ticket_counts.values()),
        open_tickets=ticket_counts.get(TicketStatus.OPEN, 0),
        in_progress_tickets=ticket_counts.get(TicketStatus.IN_PROGRESS, 0),
        resolved_tickets=ticket_counts.get(TicketStatus.RESOLVED, 0),
        total_hardware_assets=sum(asset_counts.values()),
        available_assets=asset_counts.get(HardwareAssetStatus.AVAILABLE, 0),
        assigned_assets=asset_counts.get(HardwareAssetStatus.ASSIGNED, 0),
        retired_assets=asset_counts.get(HardwareAssetStatus.RETIRED, 0),
    )
