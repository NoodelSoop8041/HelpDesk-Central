import { useCallback, useEffect, useState } from "react";

import {
  ApiError,
  getTechnicianTicket,
  getTechnicianTickets,
} from "./api.js";
import ProfileMenu from "./ProfileMenu.jsx";

function formatDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "Unknown";
  }

  return date.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function valueClass(value) {
  return value.toLowerCase().replace(/\s+/g, "-");
}

function ticketErrorMessage(error, fallback) {
  if (error instanceof ApiError && error.status === 401) {
    return "Your session has expired. Log in again to continue.";
  }
  if (error instanceof ApiError && error.status === 403) {
    return "Your account does not have permission to access technician tickets.";
  }
  if (error instanceof ApiError && error.status === 404) {
    return "This ticket could not be found.";
  }
  return error.message || fallback;
}

function TicketDetails({ ticket, onClose }) {
  return (
    <section
      className="panel technician-detail-panel"
      aria-labelledby="ticket-detail-title"
    >
      <div className="panel-heading">
        <div>
          <h2 id="ticket-detail-title">Ticket #{ticket.id} details</h2>
          <p>{ticket.title}</p>
        </div>
        <button className="button-secondary" type="button" onClick={onClose}>
          Close details
        </button>
      </div>
      <dl className="technician-detail-grid">
        <div>
          <dt>Requester</dt>
          <dd>{ticket.requester}</dd>
        </div>
        <div>
          <dt>Priority</dt>
          <dd>{ticket.priority}</dd>
        </div>
        <div>
          <dt>Status</dt>
          <dd>{ticket.status}</dd>
        </div>
        <div>
          <dt>Submission date</dt>
          <dd>{formatDate(ticket.created_at)}</dd>
        </div>
        <div className="technician-detail-description">
          <dt>Description</dt>
          <dd>{ticket.description}</dd>
        </div>
      </dl>
    </section>
  );
}

function TechnicianDashboard({ isUserAuthenticated, onLogout, userRole }) {
  const [tickets, setTickets] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [selectedTicket, setSelectedTicket] = useState(null);
  const [isDetailLoading, setIsDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");

  const refreshTickets = useCallback(async () => {
    setIsLoading(true);
    setLoadError("");
    try {
      setTickets(await getTechnicianTickets());
    } catch (error) {
      setTickets(null);
      setLoadError(
        ticketErrorMessage(error, "Unable to load technician tickets."),
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshTickets();
  }, [refreshTickets]);

  async function handleViewTicket(ticketId) {
    setSelectedTicket(null);
    setDetailError("");
    setIsDetailLoading(true);
    try {
      setSelectedTicket(await getTechnicianTicket(ticketId));
    } catch (error) {
      setDetailError(
        ticketErrorMessage(error, "Unable to load ticket details."),
      );
    } finally {
      setIsDetailLoading(false);
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="HelpDesk Central home">
          <span className="brand-mark" aria-hidden="true">H</span>
          <span className="brand-name">HelpDesk<span>Central</span></span>
        </a>

        <p className="nav-heading">WORKSPACE</p>
        <nav className="primary-nav" aria-label="Main navigation">
          <a className="nav-link" href="/">
            <span className="nav-icon dashboard-icon" aria-hidden="true" />
            Dashboard
          </a>
          <a
            className="nav-link active"
            href="/technician"
            aria-current="page"
          >
            <span className="nav-icon ticket-icon" aria-hidden="true" />
            Technician tickets
          </a>
          {userRole === "administrator" && (
            <a className="nav-link" href="/admin/dashboard">
              <span className="nav-icon dashboard-icon" aria-hidden="true" />
              Admin dashboard
            </a>
          )}
          <a className="nav-link" href="/assets">
            <span className="nav-icon asset-icon" aria-hidden="true" />
            Assets
          </a>
          {userRole === "administrator" && (
            <a className="nav-link" href="/admin/users">
              <span className="nav-icon user-management-icon" aria-hidden="true" />
              User management
            </a>
          )}
        </nav>

        <div className="sidebar-footer">
          <span className="status-dot" aria-hidden="true" />
          <span>Workspace ready</span>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <p>IT Service Desk <span>/</span> Technician tickets</p>
          <ProfileMenu
            isUserAuthenticated={isUserAuthenticated}
            onLogout={onLogout}
          />
        </header>

        <div className="dashboard-content">
          <section className="page-heading" aria-labelledby="technician-title">
            <div>
              <p className="eyebrow">SUPPORT WORKSPACE</p>
              <h1 id="technician-title">Technician ticket queue</h1>
              <p className="page-description">
                Review support requests and inspect their details.
              </p>
            </div>
            <button
              className="button-secondary"
              type="button"
              onClick={refreshTickets}
              disabled={isLoading}
            >
              {isLoading ? "Refreshing…" : "Refresh tickets"}
            </button>
          </section>

          <p className="technician-queue-note">
            The queue includes all tickets, including resolved and legacy
            tickets without a verified owner.
          </p>

          {isLoading && (
            <div className="data-state panel" role="status" aria-live="polite">
              <span className="loading-spinner" aria-hidden="true" />
              Loading technician tickets…
            </div>
          )}

          {loadError && (
            <div className="data-state error-state panel" role="alert">
              <div>
                <h2>Technician tickets could not be loaded</h2>
                <p>{loadError}</p>
              </div>
              <button
                className="button-secondary"
                type="button"
                onClick={refreshTickets}
              >
                Retry
              </button>
            </div>
          )}

          {!isLoading && !loadError && tickets?.length === 0 && (
            <section className="panel technician-empty-state" role="status">
              <h2>No tickets in the queue</h2>
              <p>New support requests will appear here.</p>
            </section>
          )}

          {!isLoading && !loadError && tickets?.length > 0 && (
            <section
              className="panel technician-ticket-panel"
              aria-labelledby="technician-list-title"
            >
              <div className="panel-heading">
                <div>
                  <h2 id="technician-list-title">All support tickets</h2>
                  <p>Tickets are ordered by most recently submitted.</p>
                </div>
                <span className="panel-count">{tickets.length} total</span>
              </div>
              <div className="ticket-table-scroll">
                <table className="ticket-table technician-ticket-table">
                  <caption>Support tickets available to the IT team</caption>
                  <thead>
                    <tr>
                      <th scope="col">Ticket</th>
                      <th scope="col">Requester</th>
                      <th scope="col">Priority</th>
                      <th scope="col">Status</th>
                      <th scope="col">Submitted</th>
                      <th scope="col">Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tickets.map((ticket) => (
                      <tr key={ticket.id}>
                        <td className="ticket-title-cell">
                          <strong>#{ticket.id} · {ticket.title}</strong>
                          <span>{ticket.description}</span>
                        </td>
                        <td>{ticket.requester}</td>
                        <td>
                          <span
                            className={`priority-badge priority-${valueClass(ticket.priority)}`}
                          >
                            {ticket.priority}
                          </span>
                        </td>
                        <td>
                          <span
                            className={`ticket-status-badge status-${valueClass(ticket.status)}`}
                          >
                            {ticket.status}
                          </span>
                        </td>
                        <td className="date-cell">
                          {formatDate(ticket.created_at)}
                        </td>
                        <td>
                          <button
                            className="button-secondary technician-detail-button"
                            type="button"
                            onClick={() => handleViewTicket(ticket.id)}
                          >
                            View details
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {isDetailLoading && (
            <div className="data-state panel" role="status" aria-live="polite">
              <span className="loading-spinner" aria-hidden="true" />
              Loading ticket details…
            </div>
          )}

          {detailError && (
            <p className="inline-message error-message" role="alert">
              {detailError}
            </p>
          )}

          {selectedTicket && (
            <TicketDetails
              ticket={selectedTicket}
              onClose={() => setSelectedTicket(null)}
            />
          )}
        </div>
      </main>
    </div>
  );
}

export default TechnicianDashboard;
