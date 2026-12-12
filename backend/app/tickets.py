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
    statement = select(Ticket)
    if current_user.role is UserRole.EMPLOYEE:
        statement = statement.where(
            Ticket.submitted_by_user_id == current_user.id
        )
    return list(
        db.scalars(
            statement.order_by(
                Ticket.created_at.desc(),
                Ticket.id.desc(),
            )
        )
    )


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
    if current_user.role is UserRole.EMPLOYEE:
        ticket = db.scalar(
            select(Ticket).where(
                Ticket.id == ticket_id,
                Ticket.submitted_by_user_id == current_user.id,
            )
        )
    else:
        ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found.",
        )
    return ticket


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
