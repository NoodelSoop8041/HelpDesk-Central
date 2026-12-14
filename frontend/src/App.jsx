import { useCallback, useEffect, useState } from "react";

import {
  AUTH_SESSION_INVALID_EVENT,
  ApiError,
  clearAccessToken,
  createTicket,
  getCurrentUser,
  getTicket,
  getAccessToken,
  getAccessTokenExpiration,
  getDashboardData,
  isAuthenticated,
  getTickets,
  updateTicketStatus,
} from "./api.js";
import AdminDashboardPage from "./AdminDashboardPage.jsx";
import AssetsPage from "./AssetsPage.jsx";
import LoginPage from "./LoginPage.jsx";
import ProfileMenu from "./ProfileMenu.jsx";
import RegistrationPage from "./RegistrationPage.jsx";
import TechnicianDashboard from "./TechnicianDashboard.jsx";
import UserManagementPage from "./UserManagementPage.jsx";

const initialForm = {
  title: "",
  description: "",
  requester: "",
  priority: "Medium",
};

const statuses = ["Open", "In Progress", "Resolved"];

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

function statusClass(status) {
  return status.toLowerCase().replace(/\s+/g, "-");
}

function ticketDetailErrorMessage(error) {
  if (error instanceof ApiError && error.status === 401) {
    return "Your session has expired. Log in again to continue.";
  }
  if (error instanceof ApiError && error.status === 404) {
    return "This ticket could not be found or is no longer available to your account.";
  }
  return error.message || "Unable to load ticket details.";
}

function DashboardPage({
  isUserAuthenticated,
  onLogout,
  currentUserRole,
  currentPath,
}) {
  const [tickets, setTickets] = useState(null);
  const [stats, setStats] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [ticketForm, setTicketForm] = useState(initialForm);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [formError, setFormError] = useState("");
  const [formNotice, setFormNotice] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionNotice, setActionNotice] = useState("");
  const [updatingTicketId, setUpdatingTicketId] = useState(null);
  const [selectedTicket, setSelectedTicket] = useState(null);
  const [isDetailLoading, setIsDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const isEmployee = currentUserRole === "employee";
  const isEmployeeTicketsPage = currentPath === "/my-tickets";

  const refreshDashboard = useCallback(async () => {
    setIsLoading(true);
    setLoadError("");
    try {
      if (currentUserRole === "employee") {
        setTickets(await getTickets());
        setStats(null);
        return true;
      }
      const dashboard = await getDashboardData();
      setTickets(dashboard.tickets);
      setStats(dashboard.stats);
      return true;
    } catch (error) {
      setTickets(null);
      setStats(null);
      setLoadError(error.message || "Unable to load dashboard data.");
      return false;
    } finally {
      setIsLoading(false);
    }
  }, [currentUserRole]);

  useEffect(() => {
    refreshDashboard();
  }, [refreshDashboard]);

  async function handleCreateTicket(event) {
    event.preventDefault();
    setFormError("");
    setFormNotice("");

    const payload = {
      ...ticketForm,
      title: ticketForm.title.trim(),
      description: ticketForm.description.trim(),
      requester: ticketForm.requester.trim(),
    };

    if (!payload.title || !payload.description || !payload.requester) {
      setFormError("Title, description, and requester must not be blank.");
      return;
    }

    setIsSubmitting(true);
    try {
      const createdTicket = await createTicket(payload);
      setTicketForm({ ...initialForm });
      const refreshed = await refreshDashboard();
      setFormNotice(
        refreshed
          ? `Ticket #${createdTicket.id} created successfully.`
          : `Ticket #${createdTicket.id} was created, but the dashboard could not refresh. Retry to load the latest data.`,
      );
    } catch (error) {
      setFormError(error.message || "Unable to create the ticket.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleStatusChange(ticketId, nextStatus) {
    setActionError("");
    setActionNotice("");
    setUpdatingTicketId(ticketId);

    try {
      await updateTicketStatus(ticketId, nextStatus);
      const refreshed = await refreshDashboard();
      setActionNotice(
        refreshed
          ? `Ticket #${ticketId} status updated to ${nextStatus}.`
          : `Ticket #${ticketId} was updated, but the dashboard could not refresh. Retry to load the latest data.`,
      );
    } catch (error) {
      setActionError(error.message || "Unable to update ticket status.");
    } finally {
      setUpdatingTicketId(null);
    }
  }

  async function handleViewTicket(ticketId) {
    setSelectedTicket(null);
    setDetailError("");
    setIsDetailLoading(true);
    try {
      setSelectedTicket(await getTicket(ticketId));
    } catch (error) {
      setDetailError(ticketDetailErrorMessage(error));
    } finally {
      setIsDetailLoading(false);
    }
  }

  const dashboardReady = !isLoading && !loadError && tickets !== null && stats;
  const employeeDashboardReady =
    !isLoading && !loadError && tickets !== null;
  const navTicketCount = isEmployee
    ? tickets
      ? tickets.length
      : isLoading
        ? "…"
        : "—"
    : stats
      ? stats.total_tickets
      : isLoading
        ? "…"
        : "—";
  const pageReady = isEmployee ? employeeDashboardReady : dashboardReady;
  const visibleTickets = isEmployee ? tickets ?? [] : (tickets ?? []).slice(0, 5);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#dashboard" aria-label="HelpDesk Central home">
          <span className="brand-mark" aria-hidden="true">H</span>
          <span className="brand-name">HelpDesk<span>Central</span></span>
        </a>

        <p className="nav-heading">WORKSPACE</p>
        <nav className="primary-nav" aria-label="Main navigation">
          <a className="nav-link active" href="#dashboard" aria-current="page">
            <span className="nav-icon dashboard-icon" aria-hidden="true" />
            Dashboard
          </a>
          {currentUserRole === "administrator" && (
            <a className="nav-link" href="/admin/dashboard">
              <span className="nav-icon dashboard-icon" aria-hidden="true" />
              Admin dashboard
            </a>
          )}
          <a
            className={`nav-link ${isEmployeeTicketsPage ? "active" : ""}`}
            href={isEmployee ? "/my-tickets" : "#recent-tickets"}
            aria-current={isEmployeeTicketsPage ? "page" : undefined}
          >
            <span className="nav-icon ticket-icon" aria-hidden="true" />
            {isEmployee ? "My tickets" : "Tickets"}
            <span className="nav-count">{navTicketCount}</span>
          </a>
          {["technician", "administrator"].includes(currentUserRole) && (
            <a className="nav-link" href="/technician">
              <span className="nav-icon ticket-icon" aria-hidden="true" />
              Technician tickets
            </a>
          )}
          <a className="nav-link" href="/assets">
            <span className="nav-icon asset-icon" aria-hidden="true" />
            {currentUserRole === "employee" ? "My equipment" : "Assets"}
          </a>
          {currentUserRole === "administrator" && (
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

      <main className="main-content" id="dashboard">
        <header className="topbar">
          <p>IT Service Desk <span>/</span> Dashboard</p>
          <ProfileMenu
            isUserAuthenticated={isUserAuthenticated}
            onLogout={onLogout}
          />
        </header>

        <div className="dashboard-content">
          <section className="page-heading" aria-labelledby="page-title">
            <div>
              <p className="eyebrow">OVERVIEW</p>
              <h1 id="page-title">
                {isEmployee ? "My submitted tickets" : "Dashboard"}
              </h1>
              <p className="page-description">
                {isEmployee
                  ? "Review your submitted support requests and track their progress."
                  : "A quick look at your support desk and IT inventory."}
              </p>
            </div>
            <span className="data-notice">
              <span className="status-dot" aria-hidden="true" />
              {isLoading
                ? "Loading ticket data"
                : loadError
                  ? "Ticket data unavailable"
                  : isEmployee
                    ? `${tickets.length} tickets submitted`
                    : `${stats.total_tickets} tickets tracked`}
            </span>
            <button
              className="button-secondary"
              type="button"
              onClick={refreshDashboard}
              disabled={isLoading}
            >
              Refresh tickets
            </button>
            <a className="button-primary heading-button" href="#create-ticket">
              New ticket
            </a>
          </section>

          {actionError && (
            <p className="inline-message error-message" role="alert">
              {actionError}
            </p>
          )}
          {actionNotice && (
            <p className="inline-message success-message" role="status">
              {actionNotice}
            </p>
          )}

          {isLoading && (
            <div className="data-state panel" role="status" aria-live="polite">
              <span className="loading-spinner" aria-hidden="true" />
              Loading dashboard data…
            </div>
          )}

          {loadError && (
            <div className="data-state error-state panel" role="alert">
              <div>
                <h2>Dashboard data could not be loaded</h2>
                <p>{loadError}</p>
              </div>
              <button
                className="button-secondary"
                type="button"
                onClick={refreshDashboard}
              >
                Retry
              </button>
            </div>
          )}

          {pageReady && (
            <>
              {!isEmployee && (
                <section className="stats-grid" aria-label="Ticket statistics">
                  {[
                    {
                      label: "Total tickets",
                      value: stats.total_tickets,
                      detail: "All support requests",
                      tone: "purple",
                    },
                    {
                      label: "Open tickets",
                      value: stats.open_tickets,
                      detail: "Waiting for support",
                      tone: "blue",
                    },
                    {
                      label: "In progress",
                      value: stats.in_progress_tickets,
                      detail: "Being worked on",
                      tone: "amber",
                    },
                    {
                      label: "Resolved",
                      value: stats.resolved_tickets,
                      detail: "Completed tickets",
                      tone: "green",
                    },
                  ].map((stat) => (
                    <article className="stat-card" key={stat.label}>
                      <div className="stat-card-heading">
                        <span>{stat.label}</span>
                        <span
                          className={`stat-icon ${stat.tone}`}
                          aria-hidden="true"
                        />
                      </div>
                      <p className="stat-value">{stat.value}</p>
                      <p className="stat-detail">{stat.detail}</p>
                    </article>
                  ))}
                </section>
              )}

              <div className="dashboard-grid">
                <section
                  className="panel ticket-panel"
                  id="recent-tickets"
                  aria-labelledby="recent-title"
                >
                  <div className="panel-heading">
                    <div>
                      <h2 id="recent-title">
                        {isEmployee ? "My submitted tickets" : "Recent tickets"}
                      </h2>
                      <p>
                        {isEmployee
                          ? "Your tickets are ordered by most recently submitted."
                          : "Your latest support requests"}
                      </p>
                    </div>
                    <span className="panel-count">
                      {isEmployee ? tickets.length : `${stats.total_tickets} total`}
                    </span>
                  </div>

                  {tickets.length === 0 ? (
                    <div className="empty-state">
                      <span
                        className="empty-icon ticket-empty-icon"
                        aria-hidden="true"
                      />
                      <h3>No tickets yet</h3>
                      <p>
                        {isEmployee
                          ? "Submit a support request and it will appear here."
                          : "Create a ticket to see it in this list."}
                      </p>
                    </div>
                  ) : (
                    <div className="ticket-table-scroll">
                      <table className="ticket-table">
                        <caption className="visually-hidden">
                          Recent support tickets and their current status
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Ticket</th>
                            <th scope="col">Requester</th>
                            <th scope="col">Priority</th>
                            <th scope="col">Created</th>
                            <th scope="col">Status</th>
                            {isEmployee && <th scope="col">Details</th>}
                          </tr>
                        </thead>
                        <tbody>
                          {visibleTickets.map((ticket) => (
                            <tr key={ticket.id}>
                              <td className="ticket-title-cell">
                                <strong>#{ticket.id} · {ticket.title}</strong>
                                <span>{ticket.description}</span>
                              </td>
                              <td>{ticket.requester}</td>
                              <td>
                                <span
                                  className={`priority-badge priority-${statusClass(ticket.priority)}`}
                                >
                                  {ticket.priority}
                                </span>
                              </td>
                              <td className="date-cell">
                                {formatDate(ticket.created_at)}
                              </td>
                              <td>
                                {isEmployee ? (
                                  <span
                                    className={`ticket-status-badge status-${statusClass(ticket.status)}`}
                                  >
                                    {ticket.status}
                                  </span>
                                ) : (
                                  <>
                                    <label
                                      className="visually-hidden"
                                      htmlFor={`ticket-status-${ticket.id}`}
                                    >
                                      Status for ticket {ticket.id}: {ticket.title}
                                    </label>
                                    <select
                                      id={`ticket-status-${ticket.id}`}
                                      className={`status-select status-${statusClass(ticket.status)}`}
                                      value={ticket.status}
                                      disabled={updatingTicketId !== null}
                                      onChange={(event) =>
                                        handleStatusChange(
                                          ticket.id,
                                          event.target.value,
                                        )
                                      }
                                    >
                                      {statuses.map((status) => (
                                        <option key={status} value={status}>
                                          {status}
                                        </option>
                                      ))}
                                    </select>
                                  </>
                                )}
                              </td>
                              {isEmployee && (
                                <td>
                                  <button
                                    className="button-secondary technician-detail-button"
                                    type="button"
                                    onClick={() => handleViewTicket(ticket.id)}
                                    aria-label={`View details for ticket #${ticket.id}`}
                                  >
                                    View details
                                  </button>
                                </td>
                              )}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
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
                    <section
                      className="panel technician-detail-panel"
                      aria-labelledby="employee-ticket-detail-title"
                    >
                      <div className="panel-heading">
                        <div>
                          <h2 id="employee-ticket-detail-title">
                            Ticket #{selectedTicket.id} details
                          </h2>
                          <p>{selectedTicket.title}</p>
                        </div>
                        <button
                          className="button-secondary"
                          type="button"
                          onClick={() => setSelectedTicket(null)}
                        >
                          Close details
                        </button>
                      </div>
                      <dl className="technician-detail-grid">
                        <div>
                          <dt>Requester</dt>
                          <dd>{selectedTicket.requester}</dd>
                        </div>
                        <div>
                          <dt>Priority</dt>
                          <dd>{selectedTicket.priority}</dd>
                        </div>
                        <div>
                          <dt>Status</dt>
                          <dd>{selectedTicket.status}</dd>
                        </div>
                        <div>
                          <dt>Submitted</dt>
                          <dd>{formatDate(selectedTicket.created_at)}</dd>
                        </div>
                        <div>
                          <dt>Last updated</dt>
                          <dd>{formatDate(selectedTicket.updated_at)}</dd>
                        </div>
                        <div className="technician-detail-description">
                          <dt>Description</dt>
                          <dd>{selectedTicket.description}</dd>
                        </div>
                      </dl>
                    </section>
                  )}
                </section>

                {!isEmployee && <section
                  className="panel status-panel"
                  aria-labelledby="status-title"
                >
                  <div className="panel-heading">
                    <div>
                      <h2 id="status-title">Ticket status</h2>
                      <p>Current workload</p>
                    </div>
                    <span className="period-label">All time</span>
                  </div>

                  <div className="status-total">
                    <strong>{stats.total_tickets}</strong>
                    <span>Total tickets</span>
                  </div>
                  <div className="status-list">
                    {[
                      {
                        label: "Open",
                        value: stats.open_tickets,
                        tone: "blue",
                      },
                      {
                        label: "In Progress",
                        value: stats.in_progress_tickets,
                        tone: "amber",
                      },
                      {
                        label: "Resolved",
                        value: stats.resolved_tickets,
                        tone: "green",
                      },
                    ].map((status) => (
                      <div className="status-row" key={status.label}>
                        <span className={`status-label ${status.tone}`}>
                          <span className="status-dot" aria-hidden="true" />
                          {status.label}
                        </span>
                        <strong>{status.value}</strong>
                      </div>
                    ))}
                  </div>
                </section>}

                <section
                  className="panel asset-panel"
                  id="asset-inventory"
                  aria-labelledby="assets-title"
                >
                  <div className="panel-heading">
                    <div>
                      <h2 id="assets-title">Asset inventory</h2>
                      <p>Keep track of your IT equipment</p>
                    </div>
                    <span className="asset-icon panel-asset-icon" aria-hidden="true" />
                  </div>
                  <a className="asset-empty asset-overview-link" href="/assets">
                    <span className="asset-count">View</span>
                    <div>
                      <strong>Browse asset inventory</strong>
                      <p>View and register IT equipment.</p>
                    </div>
                  </a>
                </section>
              </div>
              <p className="data-footnote">
                Ticket totals and requests are loaded from the HelpDesk API.
              </p>
            </>
          )}

          <section
            className="panel create-ticket-panel"
            id="create-ticket"
            aria-labelledby="create-title"
          >
            <div className="panel-heading">
              <div>
                <h2 id="create-title">Create a ticket</h2>
                <p>Describe the issue and who needs help.</p>
              </div>
            </div>

            {formError && (
              <p className="form-message error-message" role="alert">
                {formError}
              </p>
            )}
            {formNotice && (
              <p className="form-message success-message" role="status">
                {formNotice}
              </p>
            )}

            <form className="ticket-form" onSubmit={handleCreateTicket}>
              <label className="form-field" htmlFor="ticket-title">
                Title
                <input
                  id="ticket-title"
                  name="title"
                  type="text"
                  maxLength="200"
                  required
                  disabled={isSubmitting}
                  value={ticketForm.title}
                  onChange={(event) =>
                    setTicketForm({ ...ticketForm, title: event.target.value })
                  }
                />
              </label>
              <label className="form-field" htmlFor="ticket-requester">
                Requester
                <input
                  id="ticket-requester"
                  name="requester"
                  type="text"
                  maxLength="200"
                  required
                  disabled={isSubmitting}
                  value={ticketForm.requester}
                  onChange={(event) =>
                    setTicketForm({
                      ...ticketForm,
                      requester: event.target.value,
                    })
                  }
                />
              </label>
              <label className="form-field form-field-wide" htmlFor="ticket-description">
                Description
                <textarea
                  id="ticket-description"
                  name="description"
                  rows="3"
                  required
                  disabled={isSubmitting}
                  value={ticketForm.description}
                  onChange={(event) =>
                    setTicketForm({
                      ...ticketForm,
                      description: event.target.value,
                    })
                  }
                />
              </label>
              <label className="form-field" htmlFor="ticket-priority">
                Priority
                <select
                  id="ticket-priority"
                  name="priority"
                  disabled={isSubmitting}
                  value={ticketForm.priority}
                  onChange={(event) =>
                    setTicketForm({
                      ...ticketForm,
                      priority: event.target.value,
                    })
                  }
                >
                  <option>Low</option>
                  <option>Medium</option>
                  <option>High</option>
                </select>
              </label>
              <div className="form-actions">
                <button
                  className="button-primary"
                  type="submit"
                  disabled={isSubmitting}
                >
                  {isSubmitting ? "Submitting…" : "Submit ticket"}
                </button>
              </div>
            </form>
          </section>
        </div>
      </main>
    </div>
  );
}

function getCurrentPath() {
  return window.location.pathname.replace(/\/+$/, "") || "/";
}

function AccountState({ isLoading, error, onRetry }) {
  return (
    <main className="account-state">
      {isLoading ? (
        <div className="data-state panel" role="status" aria-live="polite">
          <span className="loading-spinner" aria-hidden="true" />
          Loading your account…
        </div>
      ) : (
        <div className="data-state error-state panel" role="alert">
          <div>
            <h2>Account information could not be loaded</h2>
            <p>{error}</p>
          </div>
          <button className="button-secondary" type="button" onClick={onRetry}>
            Retry
          </button>
        </div>
      )}
    </main>
  );
}

function AccessDeniedPage({
  onBack,
  title = "Technician access required",
  description = "This dashboard is available to technicians and administrators.",
}) {
  return (
    <main className="account-state">
      <section className="data-state error-state panel" role="alert">
        <div>
          <h1>{title}</h1>
          <p>{description}</p>
        </div>
        <button className="button-secondary" type="button" onClick={onBack}>
          Back to dashboard
        </button>
      </section>
    </main>
  );
}

function App() {
  const [path, setPath] = useState(getCurrentPath);
  const [accessToken, setAccessToken] = useState(getAccessToken);
  const userIsAuthenticated = Boolean(accessToken) && isAuthenticated();
  const [currentUser, setCurrentUser] = useState(null);
  const [isCurrentUserLoading, setIsCurrentUserLoading] = useState(
    () => Boolean(getAccessToken()),
  );
  const [currentUserError, setCurrentUserError] = useState("");
  const [identityRetry, setIdentityRetry] = useState(0);

  const navigate = useCallback((nextPath, replace = false) => {
    if (replace) {
      window.history.replaceState(null, "", nextPath);
    } else {
      window.history.pushState(null, "", nextPath);
    }
    setPath(nextPath);
  }, []);

  useEffect(() => {
    function handlePopState() {
      setPath(getCurrentPath());
    }

    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  useEffect(() => {
    function handleInvalidSession() {
      clearAccessToken();
      setAccessToken(null);
      setCurrentUser(null);
      navigate("/login", true);
    }

    window.addEventListener(
      AUTH_SESSION_INVALID_EVENT,
      handleInvalidSession,
    );
    return () =>
      window.removeEventListener(
        AUTH_SESSION_INVALID_EVENT,
        handleInvalidSession,
      );
  }, [navigate]);

  useEffect(() => {
    if (!userIsAuthenticated) {
      setCurrentUser(null);
      setCurrentUserError("");
      setIsCurrentUserLoading(false);
      return undefined;
    }

    let isActive = true;
    setCurrentUser(null);
    setCurrentUserError("");
    setIsCurrentUserLoading(true);
    getCurrentUser()
      .then((user) => {
        if (isActive) {
          setCurrentUser(user);
        }
      })
      .catch((error) => {
        if (isActive) {
          setCurrentUserError(
            error.message || "Unable to load account information.",
          );
        }
      })
      .finally(() => {
        if (isActive) {
          setIsCurrentUserLoading(false);
        }
      });

    return () => {
      isActive = false;
    };
  }, [accessToken, identityRetry, userIsAuthenticated]);

  useEffect(() => {
    if (path === "/login" && userIsAuthenticated) {
      navigate("/", true);
    }
  }, [navigate, path, userIsAuthenticated]);

  useEffect(() => {
    if (!userIsAuthenticated) {
      return undefined;
    }

    const expiresAt = getAccessTokenExpiration();
    if (!expiresAt) {
      clearAccessToken();
      setAccessToken(null);
      navigate("/login", true);
      return undefined;
    }

    const remaining = expiresAt - Date.now();
    if (remaining <= 0) {
      clearAccessToken();
      setAccessToken(null);
      navigate("/login", true);
      return undefined;
    }

    const timeoutId = window.setTimeout(() => {
      clearAccessToken();
      setAccessToken(null);
      navigate("/login", true);
    }, remaining);

    return () => window.clearTimeout(timeoutId);
  }, [navigate, userIsAuthenticated]);

  const handleLoginSuccess = useCallback(() => {
    setAccessToken(getAccessToken());
    navigate("/", true);
  }, [navigate]);

  const handleLogout = useCallback(() => {
    clearAccessToken();
    setAccessToken(null);
    setCurrentUser(null);
    setCurrentUserError("");
    navigate("/login", true);
  }, [navigate]);

  if (path === "/register") {
    return <RegistrationPage />;
  }
  if (path === "/login" && !userIsAuthenticated) {
    return <LoginPage onLoginSuccess={handleLoginSuccess} />;
  }
  if (path === "/technician" && !userIsAuthenticated) {
    return <LoginPage onLoginSuccess={handleLoginSuccess} />;
  }
  if (path === "/my-tickets" && !userIsAuthenticated) {
    return <LoginPage onLoginSuccess={handleLoginSuccess} />;
  }
  if (path === "/admin/dashboard" && !userIsAuthenticated) {
    return <LoginPage onLoginSuccess={handleLoginSuccess} />;
  }
  if (path === "/admin/users" && !userIsAuthenticated) {
    return <LoginPage onLoginSuccess={handleLoginSuccess} />;
  }
  if (userIsAuthenticated && isCurrentUserLoading) {
    return <AccountState isLoading />;
  }
  if (userIsAuthenticated && currentUserError) {
    return (
      <AccountState
        error={currentUserError}
        onRetry={() => setIdentityRetry((attempt) => attempt + 1)}
      />
    );
  }
  if (path === "/technician") {
    if (
      currentUser?.role !== "technician" &&
      currentUser?.role !== "administrator"
    ) {
      return <AccessDeniedPage onBack={() => navigate("/", true)} />;
    }
    return (
      <TechnicianDashboard
        isUserAuthenticated={userIsAuthenticated}
        onLogout={handleLogout}
        userRole={currentUser?.role}
      />
    );
  }
  if (path === "/my-tickets") {
    if (currentUser?.role !== "employee") {
      return (
        <AccessDeniedPage
          onBack={() => navigate("/", true)}
          title="Employee access required"
          description="My submitted tickets is available to employee accounts."
        />
      );
    }
    return (
      <DashboardPage
        isUserAuthenticated={userIsAuthenticated}
        onLogout={handleLogout}
        currentUserRole={currentUser.role}
        currentPath={path}
      />
    );
  }
  if (path === "/admin/users") {
    if (currentUser?.role !== "administrator") {
      return (
        <AccessDeniedPage
          onBack={() => navigate("/", true)}
          title="Administrator access required"
          description="User management is available to administrators only."
        />
      );
    }
    return (
      <UserManagementPage
        isUserAuthenticated={userIsAuthenticated}
        onLogout={handleLogout}
        currentUserId={currentUser.id}
        onCurrentUserUpdate={(updatedUser) =>
          setCurrentUser((user) =>
            user?.id === updatedUser.id ? updatedUser : user,
          )
        }
      />
    );
  }
  if (path === "/admin/dashboard") {
    if (currentUser?.role !== "administrator") {
      return (
        <AccessDeniedPage
          onBack={() => navigate("/", true)}
          title="Administrator access required"
          description="Dashboard statistics are available to administrators only."
        />
      );
    }
    return (
      <AdminDashboardPage
        isUserAuthenticated={userIsAuthenticated}
        onLogout={handleLogout}
      />
    );
  }
  if (path === "/assets") {
    return (
      <AssetsPage
        isUserAuthenticated={userIsAuthenticated}
        onLogout={handleLogout}
        userRole={currentUser?.role}
      />
    );
  }

  return (
    <DashboardPage
      isUserAuthenticated={userIsAuthenticated}
      onLogout={handleLogout}
      currentUserRole={currentUser?.role}
      currentPath={path}
    />
  );
}

export default App;
