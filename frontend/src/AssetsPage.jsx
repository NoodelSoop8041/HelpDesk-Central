import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, createAsset, getAssets, updateAsset } from "./api.js";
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

const assetStatuses = ["Available", "Assigned", "Retired"];

function validateForm(form) {
  const errors = {};
  for (const field of requiredAssetFields) {
    if (!form[field.name].trim()) {
      errors[field.name] = `Enter a ${field.label.toLowerCase()}.`;
    }
  }
  return errors;
}

function AssetsPage({ isUserAuthenticated, onLogout, userRole = null }) {
  const [assets, setAssets] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [form, setForm] = useState(initialForm);
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingAssetId, setEditingAssetId] = useState(null);
  const [touched, setTouched] = useState({});
  const [formError, setFormError] = useState("");
  const [formNotice, setFormNotice] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const submissionInFlight = useRef(false);
  const validationErrors = validateForm(form);
  const canSubmit = Object.keys(validationErrors).length === 0;

  const refreshAssets = useCallback(async () => {
    setIsLoading(true);
    setLoadError("");
    try {
      setAssets(await getAssets());
      return true;
    } catch (error) {
      setAssets(null);
      setLoadError(error.message || "Unable to load the asset inventory.");
      return false;
    } finally {
      setIsLoading(false);
    }
  }, []);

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
    setEditingAssetId(null);
    setForm({ ...initialForm });
    setTouched({});
    setFormError("");
    setFormNotice("");
    setIsFormOpen(true);
  }

  function startEditingAsset(asset) {
    setEditingAssetId(asset.id);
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
    setEditingAssetId(null);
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
    const payload = {
      ...form,
      ...Object.fromEntries(
        requiredAssetFields.map(({ name }) => [name, form[name].trim()]),
      ),
    };

    try {
      const isEditing = editingAssetId !== null;
      const savedAsset = isEditing
        ? await updateAsset(editingAssetId, payload)
        : await createAsset(payload);
      setForm({ ...initialForm });
      setTouched({});
      setIsFormOpen(false);
      setEditingAssetId(null);
      const refreshed = await refreshAssets();
      const message = `Asset ${savedAsset.serial_number}`;
      setFormNotice(
        refreshed
          ? `${message} ${isEditing ? "updated" : "created"} successfully.`
          : `${message} was saved, but the inventory could not be refreshed.`,
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setFormError(
          "That serial number is already registered. Use a unique serial number.",
        );
        setTouched((currentTouched) => ({
          ...currentTouched,
          serial_number: true,
        }));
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
          {["technician", "administrator"].includes(userRole) && (
            <a className="nav-link" href="/technician">
              <span className="nav-icon ticket-icon" aria-hidden="true" />
              Technician tickets
            </a>
          )}
          <a className="nav-link active" href="/assets" aria-current="page">
            <span className="nav-icon asset-icon" aria-hidden="true" />
            Assets
          </a>
        </nav>

        <div className="sidebar-footer">
          <span className="status-dot" aria-hidden="true" />
          <span>Workspace ready</span>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <p>IT Service Desk <span>/</span> Assets</p>
          <ProfileMenu
            isUserAuthenticated={isUserAuthenticated}
            onLogout={onLogout}
          />
        </header>

        <div className="dashboard-content">
          <section className="page-heading" aria-labelledby="assets-page-title">
            <div>
              <p className="eyebrow">INVENTORY</p>
              <h1 id="assets-page-title">Asset inventory</h1>
              <p className="page-description">
                Browse the inventory and keep equipment records up to date.
              </p>
            </div>
            <span className="data-notice">
              <span className="status-dot" aria-hidden="true" />
              {isLoading
                ? "Loading assets"
                : loadError
                  ? "Asset data unavailable"
                  : `${assets.length} assets registered`}
            </span>
          </section>

          {formNotice && (
            <p className="inline-message success-message" role="status">
              {formNotice}
            </p>
          )}

          {loadError && (
            <div className="data-state error-state panel" role="alert">
              <div>
                <h2>Asset inventory could not be loaded</h2>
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

          <section className="panel inventory-panel" aria-labelledby="assets-table-title">
            <div className="panel-heading">
              <div>
                <h2 id="assets-table-title">Registered assets</h2>
                <p>Assets are listed by device type, manufacturer, and model.</p>
              </div>
              <div className="asset-panel-actions">
                {assets && <span className="asset-count">{assets.length}</span>}
                {isUserAuthenticated && (
                  <button
                    className="button-primary"
                    type="button"
                    disabled={isSubmitting}
                    onClick={startAddingAsset}
                  >
                    Add asset
                  </button>
                )}
              </div>
            </div>

            {!isUserAuthenticated && (
              <p className="asset-access-notice">
                <a href="/login">Log in</a> to add or edit equipment.
              </p>
            )}

            {isLoading && (
              <div className="data-state" role="status" aria-live="polite">
                <span className="loading-spinner" aria-hidden="true" />
                Loading assets…
              </div>
            )}

            {!isLoading && !loadError && assets && (
              <div className="asset-table-scroll">
                <table className="asset-table">
                  <caption>Registered IT assets</caption>
                  <thead>
                    <tr>
                      <th scope="col">Device type</th>
                      <th scope="col">Manufacturer</th>
                      <th scope="col">Model</th>
                      <th scope="col">Serial number</th>
                      <th scope="col">Status</th>
                      {isUserAuthenticated && <th scope="col">Actions</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {assets.length === 0 ? (
                      <tr>
                        <td colSpan={isUserAuthenticated ? 6 : 5}>
                          <div className="asset-table-empty" role="status">
                            No assets have been registered yet.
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
                            <span className="asset-status">{asset.status}</span>
                          </td>
                          {isUserAuthenticated && (
                            <td>
                              <button
                                className="button-secondary asset-edit-button"
                                type="button"
                                disabled={isSubmitting}
                                onClick={() => startEditingAsset(asset)}
                                aria-label={`Edit ${asset.serial_number}`}
                              >
                                Edit
                              </button>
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

          {isFormOpen && (
            <section
              className="panel asset-registration-panel"
              aria-labelledby="asset-form-title"
            >
              <div className="panel-heading">
                <div>
                  <h2 id="asset-form-title">
                    {editingAssetId === null ? "Add asset" : "Edit asset"}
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

                <label className="asset-form-field" htmlFor="asset-status">
                  Status
                  <select
                    id="asset-status"
                    name="status"
                    disabled={isSubmitting}
                    value={form.status}
                    onChange={(event) => updateField("status", event.target.value)}
                  >
                    {assetStatuses.map((status) => (
                      <option key={status} value={status}>
                        {status}
                      </option>
                    ))}
                  </select>
                </label>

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
                      : editingAssetId === null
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
