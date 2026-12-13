import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, getAdminUsers, updateAdminUserRole } from "./api.js";
import ProfileMenu from "./ProfileMenu.jsx";

const roles = [
  { value: "employee", label: "Employee" },
  { value: "technician", label: "Technician" },
  { value: "administrator", label: "Administrator" },
];

function roleLabel(role) {
  return roles.find((item) => item.value === role)?.label || role;
}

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

function userErrorMessage(error, fallback) {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return "Your session has expired. Log in again to continue.";
    }
    if (error.status === 403) {
      return "Administrator access is required to manage users.";
    }
    if (error.status === 404) {
      return "This user could not be found. Refresh the list and try again.";
    }
    if (error.status === 409) {
      return error.message.includes("last active administrator")
        ? "The last active administrator cannot be demoted."
        : error.message || "The role change conflicts with the current account state.";
    }
    if (error.status === 422) {
      return "The role change request was invalid. Check the selected role and audit reason.";
    }
  }
  return error.message || fallback;
}

function UserManagementPage({
  isUserAuthenticated,
  onLogout,
  currentUserId,
  onCurrentUserUpdate = () => {},
}) {
  const [users, setUsers] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionNotice, setActionNotice] = useState("");
  const [editingUserId, setEditingUserId] = useState(null);
  const [selectedRole, setSelectedRole] = useState("");
  const [reason, setReason] = useState("");
  const [isReviewing, setIsReviewing] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const submissionLock = useRef(false);

  const refreshUsers = useCallback(async () => {
    setIsLoading(true);
    setLoadError("");
    try {
      setUsers(await getAdminUsers());
    } catch (error) {
      setUsers(null);
      setLoadError(userErrorMessage(error, "Unable to load users."));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUsers();
  }, [refreshUsers]);

  function startRoleEdit(user) {
    setEditingUserId(user.id);
    setSelectedRole(user.role);
    setReason("");
    setIsReviewing(false);
    setActionError("");
    setActionNotice("");
  }

  function cancelRoleEdit() {
    if (isSubmitting) {
      return;
    }
    setEditingUserId(null);
    setIsReviewing(false);
    setReason("");
  }

  async function confirmRoleChange(user) {
    if (submissionLock.current) {
      return;
    }
    submissionLock.current = true;
    setIsSubmitting(true);
    setActionError("");
    setActionNotice("");

    try {
      const updatedUser = await updateAdminUserRole(
        user.id,
        selectedRole,
        reason,
      );
      onCurrentUserUpdate(updatedUser);
      setUsers((currentUsers) =>
        currentUsers?.map((item) =>
          item.id === updatedUser.id ? updatedUser : item,
        ),
      );
      setEditingUserId(null);
      setIsReviewing(false);
      setReason("");
      setActionNotice(
        `${updatedUser.full_name}'s role was changed to ${roleLabel(updatedUser.role)}.`,
      );

      if (
        updatedUser.id === currentUserId &&
        updatedUser.role !== "administrator"
      ) {
        return;
      }

      setIsLoading(true);
      setLoadError("");
      try {
        setUsers(await getAdminUsers());
      } catch {
        setLoadError(
          "The role change succeeded, but the user list could not be refreshed. The updated role is shown below.",
        );
      } finally {
        setIsLoading(false);
      }
    } catch (error) {
      setActionError(
        userErrorMessage(error, "Unable to change this user's role."),
      );
      setIsReviewing(false);
    } finally {
      submissionLock.current = false;
      setIsSubmitting(false);
    }
  }

  const pageLoading = isLoading && users === null;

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
          <a className="nav-link" href="/technician">
            <span className="nav-icon ticket-icon" aria-hidden="true" />
            Technician tickets
          </a>
          <a className="nav-link" href="/admin/dashboard">
            <span className="nav-icon dashboard-icon" aria-hidden="true" />
            Admin dashboard
          </a>
          <a className="nav-link" href="/assets">
            <span className="nav-icon asset-icon" aria-hidden="true" />
            Assets
          </a>
          <a
            className="nav-link active"
            href="/admin/users"
            aria-current="page"
          >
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
          <p>IT Service Desk <span>/</span> User management</p>
          <ProfileMenu
            isUserAuthenticated={isUserAuthenticated}
            onLogout={onLogout}
          />
        </header>

        <div className="dashboard-content">
          <section className="page-heading" aria-labelledby="users-page-title">
            <div>
              <p className="eyebrow">ADMINISTRATION</p>
              <h1 id="users-page-title">User management</h1>
              <p className="page-description">
                Review registered accounts and manage their application roles.
              </p>
            </div>
            <button
              className="button-secondary"
              type="button"
              onClick={refreshUsers}
              disabled={isLoading}
            >
              {isLoading && users !== null ? "Refreshing…" : "Refresh users"}
            </button>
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
          {loadError && users !== null && (
            <p className="inline-message error-message" role="alert">
              {loadError}
            </p>
          )}

          {pageLoading && (
            <div className="data-state panel" role="status" aria-live="polite">
              <span className="loading-spinner" aria-hidden="true" />
              Loading users…
            </div>
          )}
          {users === null && !isLoading && (
            <section className="data-state error-state panel" role="alert">
              <div>
                <h2>Users could not be loaded</h2>
                <p>{loadError || "Unable to load users."}</p>
              </div>
              <button
                className="button-secondary"
                type="button"
                onClick={refreshUsers}
              >
                Retry
              </button>
            </section>
          )}
          {users?.length === 0 && (
            <section className="panel user-empty-state" role="status">
              No registered users.
            </section>
          )}
          {users && users.length > 0 && (
            <section className="panel user-management-panel">
              <div className="panel-heading">
                <div>
                  <h2>Registered users</h2>
                  <p>
                    Role changes require a reason and are recorded by the API.
                  </p>
                </div>
                <span className="panel-count">{users.length} accounts</span>
              </div>
              <div className="user-table-scroll">
                <table className="user-table">
                  <thead>
                    <tr>
                      <th scope="col">User</th>
                      <th scope="col">Role</th>
                      <th scope="col">Account status</th>
                      <th scope="col">Registered</th>
                      <th scope="col">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((user) => (
                      <UserRow
                        key={user.id}
                        user={user}
                        isEditing={editingUserId === user.id}
                        selectedRole={selectedRole}
                        reason={reason}
                        isReviewing={isReviewing}
                        isSubmitting={isSubmitting}
                        onEdit={() => startRoleEdit(user)}
                        onCancel={cancelRoleEdit}
                        onRoleChange={(value) => {
                          setSelectedRole(value);
                          setIsReviewing(false);
                        }}
                        onReasonChange={(value) => {
                          setReason(value);
                          setIsReviewing(false);
                        }}
                        onReview={(event) => {
                          event.preventDefault();
                          setActionError("");
                          setIsReviewing(true);
                        }}
                        onConfirm={() => confirmRoleChange(user)}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}

function UserRow({
  user,
  isEditing,
  selectedRole,
  reason,
  isReviewing,
  isSubmitting,
  onEdit,
  onCancel,
  onRoleChange,
  onReasonChange,
  onReview,
  onConfirm,
}) {
  return (
    <>
      <tr>
        <th className="user-name-cell" scope="row">
          <strong>{user.full_name}</strong>
          <span>{user.email}</span>
        </th>
        <td>
          <span className={`user-role-badge role-${user.role}`}>
            {roleLabel(user.role)}
          </span>
        </td>
        <td>
          <span
            className={`user-account-status ${user.is_active ? "is-active" : "is-inactive"}`}
          >
            {user.is_active ? "Active" : "Inactive"}
          </span>
        </td>
        <td className="user-date-cell">{formatDate(user.created_at)}</td>
        <td>
          <button
            className="button-secondary user-manage-button"
            type="button"
            onClick={onEdit}
            aria-label={`Manage role for ${user.full_name}`}
            disabled={isSubmitting}
          >
            Manage role
          </button>
        </td>
      </tr>
      {isEditing && (
        <tr className="user-editor-row">
          <td colSpan="5">
            <form className="user-role-editor" onSubmit={onReview}>
              <div className="user-editor-heading">
                <h3>Change {user.full_name}&apos;s role</h3>
                <p>
                  Current role: <strong>{roleLabel(user.role)}</strong>
                </p>
              </div>
              <div className="user-editor-fields">
                <label className="form-field" htmlFor={`role-${user.id}`}>
                  New role
                  <select
                    id={`role-${user.id}`}
                    value={selectedRole}
                    onChange={(event) => onRoleChange(event.target.value)}
                    disabled={isSubmitting || isReviewing}
                  >
                    {roles.map((role) => (
                      <option key={role.value} value={role.value}>
                        {role.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="form-field" htmlFor={`reason-${user.id}`}>
                  Audit reason
                  <input
                    id={`reason-${user.id}`}
                    value={reason}
                    onChange={(event) => onReasonChange(event.target.value)}
                    maxLength={500}
                    required
                    disabled={isSubmitting || isReviewing}
                    placeholder="Explain why this role change is approved"
                  />
                </label>
              </div>
              {!isReviewing ? (
                <div className="user-editor-actions">
                  <button
                    className="button-primary"
                    type="submit"
                    disabled={
                      isSubmitting ||
                      selectedRole === user.role ||
                      !reason.trim()
                    }
                  >
                    Review role change
                  </button>
                  <button
                    className="button-secondary"
                    type="button"
                    onClick={onCancel}
                    disabled={isSubmitting}
                  >
                    Cancel
                  </button>
                </div>
              ) : (
                <div
                  className="user-role-confirmation"
                  role="alertdialog"
                  aria-labelledby={`confirm-title-${user.id}`}
                  aria-describedby={`confirm-description-${user.id}`}
                >
                  <div>
                    <h4 id={`confirm-title-${user.id}`}>
                      Confirm role change
                    </h4>
                    <p id={`confirm-description-${user.id}`}>
                      Change {user.full_name}&apos;s role from{" "}
                      <strong>{roleLabel(user.role)}</strong> to{" "}
                      <strong>{roleLabel(selectedRole)}</strong>?
                    </p>
                    <p className="user-confirm-reason">
                      Reason: {reason.trim()}
                    </p>
                  </div>
                  <div className="user-editor-actions">
                    <button
                      className="button-primary"
                      type="button"
                      onClick={onConfirm}
                      disabled={isSubmitting}
                    >
                      {isSubmitting ? "Saving…" : "Confirm role change"}
                    </button>
                    <button
                      className="button-secondary"
                      type="button"
                      onClick={onCancel}
                      disabled={isSubmitting}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </form>
          </td>
        </tr>
      )}
    </>
  );
}

export default UserManagementPage;
