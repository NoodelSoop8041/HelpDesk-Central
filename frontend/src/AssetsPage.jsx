import { useCallback, useEffect, useRef, useState } from "react";

import {
  ApiError,
  assignAsset,
  createAsset,
  getAssetAssignments,
  getAssets,
  getEligibleEmployees,
  getMyAssignedAssets,
  reassignAsset,
  returnAsset,
  updateAsset,
} from "./api.js";
import ProfileMenu from "./ProfileMenu.jsx";

const requiredAssetFields = [
  {
    name: "device_type",
    label: "Device type",
    placeholder: "e.g. Laptop",
    maxLength: 100,
  },
  {
    name: "manufacturer",
    label: "Manufacturer",
    placeholder: "e.g. Lenovo",
    maxLength: 200,
  },
  {
    name: "model",
    label: "Model",
    placeholder: "e.g. ThinkPad T14",
    maxLength: 200,
  },
  {
    name: "serial_number",
    label: "Serial number",
    placeholder: "e.g. SN-1001",
    maxLength: 200,
  },
];

const initialForm = {
  device_type: "",
  manufacturer: "",
  model: "",
  serial_number: "",
  status: "Available",
};

function validateForm(form) {
  const errors = {};
  for (const field of requiredAssetFields) {
    if (!form[field.name].trim()) {
      errors[field.name] = `Enter a ${field.label.toLowerCase()}.`;
    }
  }
  return errors;
}

function formatDate(value) {
  if (!value) {
    return "Unknown";
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Unknown"
    : date.toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      });
}

function assetStatusClass(status) {
      return `asset-status asset-status-${status.toLowerCase()}`;
}

function AssetsPage({ isUserAuthenticated, onLogout, userRole = null }) {
  const isEmployee = userRole === "employee";
  const canManageAssets =
    isUserAuthenticated &&
    ["technician", "administrator"].includes(userRole);
  const canViewAssets = isEmployee && isUserAuthenticated;
  const canViewPage = canManageAssets || canViewAssets;
  const [assets, setAssets] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [form, setForm] = useState(initialForm);
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingAsset, setEditingAsset] = useState(null);
  const [touched, setTouched] = useState({});
  const [formError, setFormError] = useState("");
  const [formNotice, setFormNotice] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [selectedAsset, setSelectedAsset] = useState(null);
  const [assignmentHistory, setAssignmentHistory] = useState(null);
  const [eligibleEmployees, setEligibleEmployees] = useState([]);
  const [selectedEmployeeId, setSelectedEmployeeId] = useState("");
  const [assignmentError, setAssignmentError] = useState("");
  const [assignmentNotice, setAssignmentNotice] = useState("");
  const [isAssignmentLoading, setIsAssignmentLoading] = useState(false);
  const [isAssignmentSubmitting, setIsAssignmentSubmitting] = useState(false);
  const submissionInFlight = useRef(false);
  const validationErrors = validateForm(form);
  const canSubmit = Object.keys(validationErrors).length === 0;

  const refreshAssets = useCallback(async () => {
    if (!canViewPage) {
      setAssets([]);
      setIsLoading(false);
      return false;
    }
    setIsLoading(true);
    setLoadError("");
    try {
      if (canManageAssets) {
        setAssets(await getAssets());
      } else {
        const assignments = await getMyAssignedAssets();
        setAssets(
          assignments.map((assignment) => ({
            ...assignment.asset,
            assigned_at: assignment.assigned_at,
          })),
        );
      }
      return true;
    } catch (error) {
      setAssets(null);
      setLoadError(error.message || "Unable to load equipment.");
      return false;
    } finally {
      setIsLoading(false);
    }
  }, [canManageAssets, canViewPage]);

  useEffect(() => {
    refreshAssets();
  }, [refreshAssets]);

  function updateField(field, value) {
    setForm((currentForm) => ({ ...currentForm, [field]: value }));
    setFormError("");
    setFormNotice("");
  }

  function fieldError(field) {
    return touched[field] ? validationErrors[field] : "";
  }

  function startAddingAsset() {
    setEditingAsset(null);
    setForm({ ...initialForm });
    setTouched({});
    setFormError("");
    setFormNotice("");
    setIsFormOpen(true);
  }

  function startEditingAsset(asset) {
    setEditingAsset(asset);
    setForm({
      device_type: asset.device_type,
      manufacturer: asset.manufacturer,
      model: asset.model,
      serial_number: asset.serial_number,
      status: asset.status,
    });
    setTouched({});
    setFormError("");
    setFormNotice("");
    setIsFormOpen(true);
  }

  function cancelForm() {
    setIsFormOpen(false);
    setEditingAsset(null);
    setForm({ ...initialForm });
    setTouched({});
    setFormError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (submissionInFlight.current) {
      return;
    }

    setTouched(
      Object.fromEntries(requiredAssetFields.map(({ name }) => [name, true])),
    );
    setFormError("");
    setFormNotice("");

    if (!canSubmit) {
      return;
    }

    submissionInFlight.current = true;
    setIsSubmitting(true);
    const isEditing = editingAsset !== null;
    const payload = {
      ...Object.fromEntries(
        requiredAssetFields.map(({ name }) => [name, form[name].trim()]),
      ),
    };
    if (isEditing && editingAsset.status === "Available") {
      payload.status = form.status;
    }

    try {
      const savedAsset = isEditing
        ? await updateAsset(editingAsset.id, payload)
        : await createAsset(payload);
      setForm({ ...initialForm });
      setTouched({});
      setIsFormOpen(false);
      setEditingAsset(null);
      const refreshed = await refreshAssets();
      const message = `Asset ${savedAsset.serial_number}`;
      setFormNotice(
        refreshed
          ? `${message} ${isEditing ? "updated" : "created"} successfully.`
          : `${message} was saved, but the inventory could not be refreshed.`,
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setFormError(error.message);
      } else if (error instanceof ApiError && error.status === 422) {
        setFormError(error.message);
      } else if (error instanceof ApiError && error.status === 401) {
        setFormError("Log in to create or edit hardware assets.");
      } else if (error instanceof ApiError && error.status >= 500) {
        setFormError(
          "The asset service is temporarily unavailable. Please try again.",
        );
      } else {
        setFormError(
          error.message || "Unable to save this asset. Please try again.",
        );
      }
    } finally {
      submissionInFlight.current = false;
      setIsSubmitting(false);
    }
  }

  async function openAssignmentManager(asset) {
    setSelectedAsset(asset);
    setAssignmentHistory(null);
    setEligibleEmployees([]);
    setSelectedEmployeeId("");
    setAssignmentError("");
    setAssignmentNotice("");
    setIsAssignmentLoading(true);
    try {
      const [history, employees] = await Promise.all([
        getAssetAssignments(asset.id),
        getEligibleEmployees(),
      ]);
      setAssignmentHistory(history);
      setEligibleEmployees(employees);
      setSelectedEmployeeId(employees[0] ? String(employees[0].id) : "");
    } catch (error) {
      setAssignmentError(
        error.message || "Unable to load assignment information.",
      );
    } finally {
      setIsAssignmentLoading(false);
    }
  }

  async function handleAssignmentAction(action) {
    if (
      !selectedAsset ||
      isAssignmentSubmitting ||
      (action !== "return" && !selectedEmployeeId)
    ) {
      return;
    }

    const activeAssignment = assignmentHistory?.find(
      (assignment) => assignment.returned_at === null,
    );
    setIsAssignmentSubmitting(true);
    setAssignmentError("");
    setAssignmentNotice("");
    try {
      if (action === "assign") {
        await assignAsset(selectedAsset.id, Number(selectedEmployeeId));
      } else if (action === "reassign" && activeAssignment) {
        await reassignAsset(
          selectedAsset.id,
          activeAssignment.id,
          Number(selectedEmployeeId),
        );
      } else if (action === "return" && activeAssignment) {
        await returnAsset(selectedAsset.id, activeAssignment.id);
      }

      const refreshed = await refreshAssets();
      const [history] = await Promise.all([
        getAssetAssignments(selectedAsset.id),
      ]);
      setAssignmentHistory(history);
      setSelectedAsset({
        ...selectedAsset,
        status:
          action === "return"
            ? "Available"
            : action === "assign" || action === "reassign"
              ? "Assigned"
              : selectedAsset.status,
      });
      setAssignmentNotice(
        refreshed
          ? `Equipment ${action === "return" ? "returned" : action === "assign" ? "assigned" : "reassigned"} successfully.`
          : "The assignment was saved, but the inventory could not be refreshed.",
      );
    } catch (error) {
      setAssignmentError(
        error.message || "Unable to update this equipment assignment.",
      );
    } finally {
      setIsAssignmentSubmitting(false);
    }
  }

  const activeAssignment = assignmentHistory?.find(
    (assignment) => assignment.returned_at === null,
  );
  const requiresReconciliation =
    selectedAsset?.status === "Assigned" &&
    assignmentHistory !== null &&
    activeAssignment === undefined;
  const canAssign =
    selectedAsset?.status === "Available" &&
    assignmentHistory !== null &&
    activeAssignment === undefined;
  const canReassign =
    selectedAsset?.status === "Assigned" && activeAssignment !== undefined;
  const pageTitle = isEmployee ? "My assigned equipment" : "Asset inventory";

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
          {userRole === "employee" && (
            <a className="nav-link" href="/my-tickets">
              <span className="nav-icon ticket-icon" aria-hidden="true" />
              My tickets
            </a>
          )}
          {["technician", "administrator"].includes(userRole) && (
            <a className="nav-link" href="/technician">
              <span className="nav-icon ticket-icon" aria-hidden="true" />
              Technician tickets
            </a>
          )}
          <a className="nav-link active" href="/assets" aria-current="page">
            <span className="nav-icon asset-icon" aria-hidden="true" />
            {isEmployee ? "My equipment" : "Assets"}
          </a>
          {userRole === "administrator" && (
            <a className="nav-link" href="/admin/dashboard">
              <span className="nav-icon dashboard-icon" aria-hidden="true" />
              Admin dashboard
            </a>
          )}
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
          <p>IT Service Desk <span>/</span> {pageTitle}</p>
          <ProfileMenu
            isUserAuthenticated={isUserAuthenticated}
            onLogout={onLogout}
          />
        </header>

        <div className="dashboard-content">
          <section className="page-heading" aria-labelledby="assets-page-title">
            <div>
              <p className="eyebrow">{isEmployee ? "MY EQUIPMENT" : "INVENTORY"}</p>
              <h1 id="assets-page-title">{pageTitle}</h1>
              <p className="page-description">
                {isEmployee
                  ? "Equipment currently assigned to your account."
                  : "Browse the inventory and manage company equipment."}
              </p>
            </div>
            <span className="data-notice">
              <span className="status-dot" aria-hidden="true" />
              {isLoading
                ? "Loading equipment"
                : loadError
                  ? "Equipment data unavailable"
                  : `${assets?.length ?? 0} ${isEmployee ? "items assigned" : "assets registered"}`}
            </span>
          </section>

          {formNotice && (
            <p className="inline-message success-message" role="status">
              {formNotice}
            </p>
          )}

          {!isUserAuthenticated && (
            <p className="asset-access-notice">
              <a href="/login">Log in</a> to view your assigned equipment.
            </p>
          )}
          {isUserAuthenticated && !canViewPage && (
            <p className="asset-access-notice" role="alert">
              An employee or IT staff account is required to view equipment.
            </p>
          )}

          {loadError && (
            <div className="data-state error-state panel" role="alert">
              <div>
                <h2>Equipment could not be loaded</h2>
                <p>{loadError}</p>
              </div>
              <button
                className="button-secondary"
                type="button"
                onClick={refreshAssets}
              >
                Retry
              </button>
            </div>
          )}

          {canViewPage && (
            <section
              className="panel inventory-panel"
              aria-labelledby="assets-table-title"
            >
              <div className="panel-heading">
                <div>
                  <h2 id="assets-table-title">
                    {isEmployee ? "Equipment assigned to you" : "Registered assets"}
                  </h2>
                  <p>
                    {isEmployee
                      ? "Only active assignments for your account are shown."
                      : "Assets are listed by device type, manufacturer, and model."}
                  </p>
                </div>
                <div className="asset-panel-actions">
                  {assets && <span className="asset-count">{assets.length}</span>}
                  {canManageAssets && (
                    <>
                      <button
                        className="button-secondary"
                        type="button"
                        onClick={refreshAssets}
                        disabled={isLoading}
                      >
                        Refresh
                      </button>
                      <button
                        className="button-primary"
                        type="button"
                        disabled={isSubmitting}
                        onClick={startAddingAsset}
                      >
                        Add asset
                      </button>
                    </>
                  )}
                </div>
              </div>

              {isLoading && (
                <div className="data-state" role="status" aria-live="polite">
                  <span className="loading-spinner" aria-hidden="true" />
                  {isEmployee
                    ? "Loading assigned equipment…"
                    : "Loading assets…"}
                </div>
              )}

              {!isLoading && !loadError && assets && (
                <div className="asset-table-scroll">
                  <table className="asset-table">
                    <caption>
                      {isEmployee
                        ? "Equipment assigned to your account"
                        : "Registered IT assets"}
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">Device type</th>
                        <th scope="col">Manufacturer</th>
                        <th scope="col">Model</th>
                        <th scope="col">Serial number</th>
                        <th scope="col">Status</th>
                        {isEmployee && <th scope="col">Assigned since</th>}
                        {canManageAssets && <th scope="col">Actions</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {assets.length === 0 ? (
                        <tr>
                          <td colSpan={canManageAssets ? 6 : isEmployee ? 6 : 5}>
                            <div className="asset-table-empty" role="status">
                              {isEmployee
                                ? "No equipment is currently assigned to your account."
                                : "No assets have been registered yet."}
                            </div>
                          </td>
                        </tr>
                      ) : (
                        assets.map((asset) => (
                          <tr key={asset.id}>
                            <td>{asset.device_type}</td>
                            <td>{asset.manufacturer}</td>
                            <td>{asset.model}</td>
                            <td className="asset-tag-cell">{asset.serial_number}</td>
                            <td>
                              <span className={assetStatusClass(asset.status)}>
                                {asset.status}
                              </span>
                            </td>
                            {isEmployee && (
                              <td>{formatDate(asset.assigned_at)}</td>
                            )}
                            {canManageAssets && (
                              <td>
                                <div className="asset-row-actions">
                                  <button
                                    className="button-secondary asset-edit-button"
                                    type="button"
                                    disabled={isSubmitting || isAssignmentSubmitting}
                                    onClick={() => startEditingAsset(asset)}
                                    aria-label={`Edit ${asset.serial_number}`}
                                  >
                                    Edit
                                  </button>
                                  <button
                                    className="button-secondary asset-edit-button"
                                    type="button"
                                    onClick={() => openAssignmentManager(asset)}
                                    aria-label={`Manage assignment for ${asset.serial_number}`}
                                  >
                                    Assignment
                                  </button>
                                </div>
                              </td>
                            )}
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}

          {selectedAsset && canManageAssets && (
            <section
              className="panel assignment-panel"
              aria-labelledby="assignment-panel-title"
            >
              <div className="panel-heading">
                <div>
                  <h2 id="assignment-panel-title">
                    Assignment: {selectedAsset.serial_number}
                  </h2>
                  <p>
                    Current asset status:{" "}
                    <span className={assetStatusClass(selectedAsset.status)}>
                      {selectedAsset.status}
                    </span>
                  </p>
                </div>
                <button
                  className="button-secondary"
                  type="button"
                  onClick={() => setSelectedAsset(null)}
                >
                  Close
                </button>
              </div>

              {assignmentNotice && (
                <p className="inline-message success-message" role="status">
                  {assignmentNotice}
                </p>
              )}
              {assignmentError && (
                <p className="inline-message error-message" role="alert">
                  {assignmentError}
                </p>
              )}
              {isAssignmentLoading && (
                <div className="data-state" role="status">
                  <span className="loading-spinner" aria-hidden="true" />
                  Loading assignment history…
                </div>
              )}

              {!isAssignmentLoading && assignmentHistory && (
                <>
                  {activeAssignment && (
                    <p className="current-assignment" role="status">
                      Currently assigned to{" "}
                      <strong>{activeAssignment.employee.full_name}</strong>
                      {" "}({activeAssignment.employee.email}) since{" "}
                      {formatDate(activeAssignment.assigned_at)}.
                    </p>
                  )}
                  {requiresReconciliation && (
                    <p className="inline-message error-message" role="alert">
                      This asset is marked Assigned but has no verified active
                      assignment. Manual staff reconciliation is required.
                    </p>
                  )}
                  {assignmentHistory.length === 0 && (
                    <p className="asset-table-empty" role="status">
                      No assignment history is recorded for this asset.
                    </p>
                  )}
                  <div className="assignment-history">
                    <h3>Assignment history</h3>
                    {assignmentHistory.length > 0 && (
                      <ol>
                        {assignmentHistory.map((assignment) => (
                          <li key={assignment.id}>
                            <strong>{assignment.employee.full_name}</strong>
                            <span>{assignment.employee.email}</span>
                            <span>
                              Assigned {formatDate(assignment.assigned_at)} by{" "}
                              {assignment.assigned_by.full_name}
                            </span>
                            {assignment.returned_at && (
                              <span>
                                Returned {formatDate(assignment.returned_at)} by{" "}
                                {assignment.returned_by?.full_name ?? "Unknown"}
                              </span>
                            )}
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>

                  {(canAssign || canReassign) && !requiresReconciliation && (
                    <div className="assignment-controls">
                      <label className="asset-form-field" htmlFor="assignment-employee">
                        Assign to employee
                        <select
                          id="assignment-employee"
                          value={selectedEmployeeId}
                          disabled={
                            isAssignmentSubmitting || eligibleEmployees.length === 0
                          }
                          onChange={(event) =>
                            setSelectedEmployeeId(event.target.value)
                          }
                        >
                          {eligibleEmployees.map((employee) => (
                            <option key={employee.id} value={employee.id}>
                              {employee.full_name} ({employee.email})
                            </option>
                          ))}
                        </select>
                      </label>
                      {eligibleEmployees.length === 0 && (
                        <p>No active employee accounts are available.</p>
                      )}
                      {canAssign && (
                        <button
                          className="button-primary"
                          type="button"
                          disabled={
                            isAssignmentSubmitting || !selectedEmployeeId
                          }
                          onClick={() => handleAssignmentAction("assign")}
                        >
                          {isAssignmentSubmitting ? "Assigning…" : "Assign"}
                        </button>
                      )}
                      {canReassign && (
                        <>
                          <button
                            className="button-primary"
                            type="button"
                            disabled={
                              isAssignmentSubmitting ||
                              !selectedEmployeeId ||
                              Number(selectedEmployeeId) ===
                                activeAssignment.employee.id
                            }
                            onClick={() => handleAssignmentAction("reassign")}
                          >
                            {isAssignmentSubmitting ? "Reassigning…" : "Reassign"}
                          </button>
                          <button
                            className="button-secondary"
                            type="button"
                            disabled={isAssignmentSubmitting}
                            onClick={() => handleAssignmentAction("return")}
                          >
                            {isAssignmentSubmitting ? "Returning…" : "Return"}
                          </button>
                        </>
                      )}
                    </div>
                  )}
                </>
              )}
            </section>
          )}

          {isFormOpen && canManageAssets && (
            <section
              className="panel asset-registration-panel"
              aria-labelledby="asset-form-title"
            >
              <div className="panel-heading">
                <div>
                  <h2 id="asset-form-title">
                    {editingAsset === null ? "Add asset" : "Edit asset"}
                  </h2>
                  <p>All hardware details are required.</p>
                </div>
              </div>

              {formError && (
                <p className="inline-message error-message" role="alert">
                  {formError}
                </p>
              )}

              <form className="asset-form" noValidate onSubmit={handleSubmit}>
                {requiredAssetFields.map(({ name, label, placeholder, maxLength }) => {
                  const error = fieldError(name);
                  const inputId = `asset-${name.replaceAll("_", "-")}`;
                  const errorId = `${inputId}-error`;
                  return (
                    <label
                      className="asset-form-field"
                      htmlFor={inputId}
                      key={name}
                    >
                      {label}
                      <input
                        id={inputId}
                        name={name}
                        type="text"
                        maxLength={maxLength}
                        placeholder={placeholder}
                        required
                        disabled={isSubmitting}
                        value={form[name]}
                        aria-invalid={Boolean(error)}
                        aria-describedby={error ? errorId : undefined}
                        onChange={(event) => updateField(name, event.target.value)}
                        onBlur={() =>
                          setTouched((currentTouched) => ({
                            ...currentTouched,
                            [name]: true,
                          }))
                        }
                      />
                      {error && (
                        <span className="field-error" id={errorId}>
                          {error}
                        </span>
                      )}
                    </label>
                  );
                })}

                {editingAsset?.status === "Available" && (
                  <label className="asset-form-field" htmlFor="asset-status">
                    Status
                    <select
                      id="asset-status"
                      name="status"
                      disabled={isSubmitting}
                      value={form.status}
                      onChange={(event) => updateField("status", event.target.value)}
                    >
                      <option value="Available">Available</option>
                      <option value="Retired">Retired</option>
                    </select>
                  </label>
                )}
                {editingAsset?.status === "Assigned" && (
                  <p className="asset-access-notice">
                    Return the verified assignment before retiring this asset.
                    Legacy assignments require staff reconciliation.
                  </p>
                )}

                <div className="asset-form-actions">
                  <button
                    className="button-secondary"
                    type="button"
                    disabled={isSubmitting}
                    onClick={cancelForm}
                  >
                    Cancel
                  </button>
                  <button
                    className="button-primary"
                    type="submit"
                    disabled={!canSubmit || isSubmitting}
                  >
                    {isSubmitting
                      ? "Saving asset…"
                      : editingAsset === null
                        ? "Create asset"
                        : "Save changes"}
                  </button>
                </div>
              </form>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}

export default AssetsPage;
