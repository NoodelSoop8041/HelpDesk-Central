from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import (
    get_current_employee,
    get_current_user,
    get_current_technician_or_administrator,
)
from app.database import get_db
from app.enums import TicketPriority, TicketStatus, UserRole
from app.models import Ticket, User
from app.schemas import TicketCreate, TicketRead, TicketStats, TicketStatusUpdate

router = APIRouter(prefix="/api/tickets", tags=["tickets"])
technician_router = APIRouter(
    prefix="/api/technician/tickets",
    tags=["technician-tickets"],
)


def _list_ticket_records(
    db: Session,
    owner_user_id: int | None = None,
) -> list[Ticket]:
    statement = select(Ticket)
    if owner_user_id is not None:
        statement = statement.where(Ticket.submitted_by_user_id == owner_user_id)
    return list(
        db.scalars(
            statement.order_by(
                Ticket.created_at.desc(),
                Ticket.id.desc(),
            )
        )
    )


def _get_ticket_record(
    db: Session,
    ticket_id: int,
    owner_user_id: int | None = None,
) -> Ticket:
    statement = select(Ticket).where(Ticket.id == ticket_id)
    if owner_user_id is not None:
        statement = statement.where(
            Ticket.submitted_by_user_id == owner_user_id
        )
    ticket = db.scalar(statement)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        )
    return ticket


@router.get(
    "/stats",
    response_model=TicketStats,
    dependencies=[Depends(get_current_technician_or_administrator)],
)
def get_ticket_stats(db: Session = Depends(get_db)) -> TicketStats:
    grouped_counts = db.execute(
        select(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)
    ).all()
    counts = {ticket_status: count for ticket_status, count in grouped_counts}

    return TicketStats(
        total_tickets=sum(counts.values()),
        open_tickets=counts.get(TicketStatus.OPEN, 0),
        in_progress_tickets=counts.get(TicketStatus.IN_PROGRESS, 0),
        resolved_tickets=counts.get(TicketStatus.RESOLVED, 0),
    )


@router.get(
    "",
    response_model=list[TicketRead],
)
def list_tickets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Ticket]:
    owner_user_id = (
        current_user.id if current_user.role is UserRole.EMPLOYEE else None
    )
    return _list_ticket_records(db, owner_user_id)


@technician_router.get(
    "",
    response_model=list[TicketRead],
    dependencies=[Depends(get_current_technician_or_administrator)],
)
def list_technician_tickets(db: Session = Depends(get_db)) -> list[Ticket]:
    return _list_ticket_records(db)


@router.post(
    "",
    response_model=TicketRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_employee)],
)
def create_ticket(
    payload: TicketCreate,
    current_user: User = Depends(get_current_employee),
    db: Session = Depends(get_db),
) -> Ticket:
    if payload.priority is not TicketPriority.MEDIUM:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employees cannot set ticket priority.",
        )
    ticket = Ticket(
        **payload.model_dump(),
        submitted_by_user_id=current_user.id,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


@router.get(
    "/{ticket_id}",
    response_model=TicketRead,
)
def get_ticket(
    ticket_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Ticket:
    owner_user_id = (
        current_user.id if current_user.role is UserRole.EMPLOYEE else None
    )
    return _get_ticket_record(db, ticket_id, owner_user_id)


@technician_router.get(
    "/{ticket_id}",
    response_model=TicketRead,
    dependencies=[Depends(get_current_technician_or_administrator)],
)
def get_technician_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
) -> Ticket:
    return _get_ticket_record(db, ticket_id)


@router.patch(
    "/{ticket_id}/status",
    response_model=TicketRead,
    dependencies=[Depends(get_current_technician_or_administrator)],
)
def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdate,
    db: Session = Depends(get_db),
) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        )

    ticket.status = payload.status
    db.commit()
    db.refresh(ticket)
    return ticket
