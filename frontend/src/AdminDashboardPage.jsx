import { useCallback, useEffect, useState } from "react";

import { ApiError, getAdminDashboardStats } from "./api.js";
import ProfileMenu from "./ProfileMenu.jsx";

const ticketCards = [
  { field: "total_tickets", label: "Total tickets", tone: "purple" },
  { field: "open_tickets", label: "Open tickets", tone: "blue" },
  { field: "in_progress_tickets", label: "In progress", tone: "amber" },
  { field: "resolved_tickets", label: "Resolved", tone: "green" },
];

const assetCards = [
  { field: "total_hardware_assets", label: "Total equipment", tone: "purple" },
  { field: "available_assets", label: "Available", tone: "blue" },
  { field: "assigned_assets", label: "Assigned", tone: "amber" },
  { field: "retired_assets", label: "Retired", tone: "green" },
];

function dashboardErrorMessage(error) {
  if (error instanceof ApiError && error.status === 401) {
    return "Your session has expired. Log in again to continue.";
  }
  if (error instanceof ApiError && error.status === 403) {
    return "Administrator access is required to view dashboard statistics.";
  }
  return error.message || "Unable to load administrator dashboard statistics.";
}

function StatCards({ cards, stats }) {
  return (
    <div className="stats-grid">
      {cards.map(({ field, label, tone }) => (
        <article className="stat-card" key={field}>
          <div className="stat-card-heading">
            <span>{label}</span>
            <span className={`stat-icon ${tone}`} aria-hidden="true" />
          </div>
          <p className="stat-value">{stats[field]}</p>
        </article>
      ))}
    </div>
  );
}

function AdminDashboardPage({ isUserAuthenticated, onLogout }) {
  const [stats, setStats] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  const refreshStats = useCallback(async () => {
    setIsLoading(true);
    setLoadError("");
    try {
      setStats(await getAdminDashboardStats());
    } catch (error) {
      setStats(null);
      setLoadError(dashboardErrorMessage(error));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshStats();
  }, [refreshStats]);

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
          <a className="nav-link active" href="/admin/dashboard" aria-current="page">
            <span className="nav-icon dashboard-icon" aria-hidden="true" />
            Admin dashboard
          </a>
          <a className="nav-link" href="/technician">
            <span className="nav-icon ticket-icon" aria-hidden="true" />
            Technician tickets
          </a>
          <a className="nav-link" href="/assets">
            <span className="nav-icon asset-icon" aria-hidden="true" />
            Assets
          </a>
          <a className="nav-link" href="/admin/users">
            <span className="nav-icon user-management-icon" aria-hidden="true" />
            User management
          </a>
        </nav>

        <div className="sidebar-footer">
          <span className="status-dot" aria-hidden="true" />
          <span>Workspace ready</span>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <p>IT Service Desk <span>/</span> Admin dashboard</p>
          <ProfileMenu
            isUserAuthenticated={isUserAuthenticated}
            onLogout={onLogout}
          />
        </header>

        <div className="dashboard-content">
          <section className="page-heading" aria-labelledby="admin-dashboard-title">
            <div>
              <p className="eyebrow">ADMINISTRATION</p>
              <h1 id="admin-dashboard-title">Admin dashboard</h1>
              <p className="page-description">
                Current ticket workload and company hardware inventory.
              </p>
            </div>
            <button
              className="button-secondary"
              type="button"
              onClick={refreshStats}
              disabled={isLoading}
            >
              Refresh
            </button>
          </section>

          {isLoading && (
            <div className="data-state panel" role="status">
              Loading dashboard statistics…
            </div>
          )}

          {loadError && (
            <div className="data-state error-state panel" role="alert">
              <div>
                <h2>Dashboard statistics could not be loaded</h2>
                <p>{loadError}</p>
              </div>
              <button
                className="button-secondary"
                type="button"
                onClick={refreshStats}
              >
                Retry
              </button>
            </div>
          )}

          {stats && !isLoading && !loadError && (
            <>
              <section aria-labelledby="ticket-summary-title">
                <h2 id="ticket-summary-title">Ticket overview</h2>
                <StatCards cards={ticketCards} stats={stats} />
              </section>
              <section aria-labelledby="asset-summary-title">
                <h2 id="asset-summary-title">Hardware inventory</h2>
                <StatCards cards={assetCards} stats={stats} />
              </section>
            </>
          )}
        </div>
      </main>
    </div>
  );
}

export default AdminDashboardPage;
