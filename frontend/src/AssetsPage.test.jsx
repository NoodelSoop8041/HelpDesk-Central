import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { storeAccessToken } from "./api.js";
import AssetsPage from "./AssetsPage.jsx";

const fetchMock = vi.fn();

function apiResponse(data, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(data),
  };
}

function renderAssetsPage(
  isUserAuthenticated = false,
  userRole = isUserAuthenticated ? "technician" : null,
) {
  if (isUserAuthenticated) {
    storeAccessToken("test.jwt.token", 1800);
  }
  return render(
    <AssetsPage
      isUserAuthenticated={isUserAuthenticated}
      onLogout={vi.fn()}
      userRole={userRole}
    />,
  );
}

async function fillRequiredFields(user, values = {}) {
  const asset = {
    "Device type": "Laptop",
    Manufacturer: "Lenovo",
    Model: "ThinkPad T14",
    "Serial number": "SN-1001",
    ...values,
  };
  for (const [label, value] of Object.entries(asset)) {
    await user.type(screen.getByLabelText(label), value);
  }
}

const availableAsset = {
  id: 21,
  device_type: "Laptop",
  manufacturer: "Lenovo",
  model: "ThinkPad T14",
  serial_number: "SN-1001",
  status: "Available",
  created_at: "2026-11-22T20:00:00Z",
  updated_at: "2026-11-22T20:00:00Z",
};

const employees = [
  { id: 5, full_name: "Morgan Employee", email: "morgan@example.com" },
  { id: 6, full_name: "Taylor Employee", email: "taylor@example.com" },
];

beforeEach(() => {
  sessionStorage.clear();
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

describe("AssetsPage", () => {
  it("shows loading until the staff inventory request completes", async () => {
    let resolveInventory;
    fetchMock.mockReturnValue(
      new Promise((resolve) => {
        resolveInventory = resolve;
      }),
    );
    renderAssetsPage(true);

    expect(screen.getByText("Loading assets…")).toBeInTheDocument();

    await act(async () => {
      resolveInventory(apiResponse([]));
    });
    expect(
      await screen.findByText("No assets have been registered yet."),
    ).toBeInTheDocument();
  });

  it("renders the employee's empty current-assignment state", async () => {
    fetchMock.mockResolvedValue(apiResponse([]));
    renderAssetsPage(true, "employee");

    expect(
      await screen.findByText(
        "No equipment is currently assigned to your account.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "My assigned equipment" }),
    ).toBeInTheDocument();
    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/assets/my",
    );
  });

  it("does not fetch or expose inventory controls to unauthenticated visitors", () => {
    renderAssetsPage();

    expect(screen.getAllByRole("link", { name: "Log in" }).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Add asset" }))
      .not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("renders only the API-scoped current equipment for employees", async () => {
    fetchMock.mockResolvedValue(
      apiResponse([
        {
          id: 91,
          assigned_at: "2026-12-01T10:00:00Z",
          asset: {
            ...availableAsset,
            id: 31,
            status: "Assigned",
            serial_number: "EMPLOYEE-ONLY",
          },
        },
      ]),
    );
    renderAssetsPage(true, "employee");

    expect(
      await screen.findByRole("cell", { name: "EMPLOYEE-ONLY" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Assigned" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Assigned since" }))
      .toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add asset" }))
      .not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /assignment/i }))
      .not.toBeInTheDocument();
    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/assets/my",
    );
    expect(fetchMock.mock.calls[0][1].headers.Authorization)
      .toBe("Bearer test.jwt.token");
  });

  it("loads an empty staff inventory and renders hardware asset columns", async () => {
    fetchMock.mockResolvedValue(apiResponse([]));
    renderAssetsPage(true);

    expect(
      await screen.findByText("No assets have been registered yet."),
    ).toBeInTheDocument();
    for (const column of [
      "Device type",
      "Manufacturer",
      "Model",
      "Serial number",
      "Status",
    ]) {
      expect(
        screen.getByRole("columnheader", { name: column }),
      ).toBeInTheDocument();
    }
    expect(screen.getByRole("button", { name: "Add asset" }))
      .toBeInTheDocument();
  });

  it("shows assignment controls to administrators", async () => {
    fetchMock.mockResolvedValue(apiResponse([availableAsset]));
    renderAssetsPage(true, "administrator");

    await screen.findByRole("cell", { name: "SN-1001" });

    expect(screen.getByRole("button", { name: "Add asset" }))
      .toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: "Manage assignment for SN-1001",
      }),
    ).toBeInTheDocument();
  });

  it("creates an available asset without allowing direct Assigned status", async () => {
    const user = userEvent.setup();
    const registeredAsset = { ...availableAsset };
    fetchMock.mockImplementation(async (_url, options = {}) => {
      if (options.method === "POST") {
        return apiResponse(registeredAsset, 201);
      }
      return apiResponse(
        fetchMock.mock.calls.some(([, request]) => request?.method === "POST")
          ? [registeredAsset]
          : [],
      );
    });
    renderAssetsPage(true);

    await screen.findByText("No assets have been registered yet.");
    await user.click(screen.getByRole("button", { name: "Add asset" }));
    await fillRequiredFields(user);

    expect(screen.queryByLabelText("Status")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Create asset" }));

    expect(
      await screen.findByText("Asset SN-1001 created successfully."),
    ).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Available" })).toBeInTheDocument();
    const createRequest = fetchMock.mock.calls.find(
      ([, options]) => options?.method === "POST",
    );
    expect(createRequest[0]).toBe("http://localhost:8000/api/assets");
    expect(createRequest[1].headers.Authorization).toBe("Bearer test.jwt.token");
    expect(JSON.parse(createRequest[1].body)).toEqual({
      device_type: "Laptop",
      manufacturer: "Lenovo",
      model: "ThinkPad T14",
      serial_number: "SN-1001",
    });
  });

  it("edits asset details and offers only safe status options", async () => {
    const user = userEvent.setup();
    const retiredAsset = { ...availableAsset, model: "ThinkPad T16", status: "Retired" };
    let inventoryRequestCount = 0;
    fetchMock.mockImplementation(async (_url, options = {}) => {
      if (options.method === "PATCH") {
        return apiResponse(retiredAsset);
      }
      inventoryRequestCount += 1;
      return apiResponse([
        inventoryRequestCount === 1 ? availableAsset : retiredAsset,
      ]);
    });
    renderAssetsPage(true);

    await screen.findByRole("cell", { name: "ThinkPad T14" });
    await user.click(screen.getByRole("button", { name: "Edit SN-1001" }));
    expect(screen.getByLabelText("Model")).toHaveValue("ThinkPad T14");
    expect(screen.getByRole("option", { name: "Available" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Retired" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Assigned" }))
      .not.toBeInTheDocument();
    await user.clear(screen.getByLabelText("Model"));
    await user.type(screen.getByLabelText("Model"), "ThinkPad T16");
    await user.selectOptions(screen.getByLabelText("Status"), "Retired");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(
      await screen.findByText("Asset SN-1001 updated successfully."),
    ).toBeInTheDocument();
    const updateRequest = fetchMock.mock.calls.find(
      ([, options]) => options?.method === "PATCH",
    );
    expect(updateRequest[0]).toBe("http://localhost:8000/api/assets/21");
    expect(JSON.parse(updateRequest[1].body)).toEqual({
      device_type: "Laptop",
      manufacturer: "Lenovo",
      model: "ThinkPad T16",
      serial_number: "SN-1001",
      status: "Retired",
    });
  });

  it("shows assignment history and supports assign, reassign, and return", async () => {
    const user = userEvent.setup();
    let status = "Available";
    let history = [];
    fetchMock.mockImplementation(async (url, options = {}) => {
      if (url.endsWith("/api/assets")) {
        return apiResponse([{ ...availableAsset, status }]);
      }
      if (url.endsWith("/api/assets/eligible-employees")) {
        return apiResponse(employees);
      }
      if (
        url.endsWith("/api/assets/21/assignments") &&
        options.method !== "POST"
      ) {
        return apiResponse(history);
      }
      if (options.method === "POST" && url.endsWith("/reassign")) {
        const now = "2026-12-12T10:00:00Z";
        history = [
          { ...history[0], returned_at: now, returned_by: employees[0] },
          {
            id: 42,
            asset_id: 21,
            employee: employees.find(
              (employee) =>
                employee.id === JSON.parse(options.body).employee_user_id,
            ),
            assigned_by: { id: 1, full_name: "Technician", email: "tech@example.com" },
            assigned_at: now,
            returned_at: null,
            returned_by: null,
          },
        ];
        return apiResponse(history[1]);
      }
      if (options.method === "POST" && url.endsWith("/return")) {
        history = history.map((assignment) =>
          assignment.returned_at === null
            ? {
                ...assignment,
                returned_at: "2026-12-12T11:00:00Z",
                returned_by: employees[0],
              }
            : assignment,
        );
        status = "Available";
        return apiResponse(history[1]);
      }
      if (options.method === "POST") {
        const employee = employees.find(
          (item) => item.id === JSON.parse(options.body).employee_user_id,
        );
        history = [
          {
            id: 41,
            asset_id: 21,
            employee,
            assigned_by: { id: 1, full_name: "Technician", email: "tech@example.com" },
            assigned_at: "2026-12-12T09:00:00Z",
            returned_at: null,
            returned_by: null,
          },
        ];
        status = "Assigned";
        return apiResponse(history[0], 201);
      }
      throw new Error(`Unexpected request: ${url}`);
    });
    renderAssetsPage(true);

    await screen.findByRole("cell", { name: "SN-1001" });
    await user.click(
      screen.getByRole("button", {
        name: "Manage assignment for SN-1001",
      }),
    );
    expect(await screen.findByText("No assignment history is recorded for this asset."))
      .toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Assign" }));
    await waitFor(() => {
      expect(document.querySelector(".current-assignment"))
        .toHaveTextContent("Morgan Employee");
    });

    await user.selectOptions(
      screen.getByLabelText("Assign to employee"),
      "6",
    );
    await user.click(screen.getByRole("button", { name: "Reassign" }));
    await waitFor(() => {
      expect(document.querySelector(".current-assignment"))
        .toHaveTextContent("Taylor Employee");
    });
    expect(screen.getByText("Assignment history")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Return" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Assign" })).toBeInTheDocument();
    });
    expect(screen.getByRole("cell", { name: "Available" })).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/return")))
      .toBe(true);
    expect(
      fetchMock.mock.calls.some(([url]) => url.endsWith("/reassign")),
    ).toBe(true);
  });

  it("shows loading, empty, and retryable API error states for employees", async () => {
    const user = userEvent.setup();
    let resolveAssignments;
    fetchMock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveAssignments = resolve;
      }),
    );
    renderAssetsPage(true, "employee");
    expect(screen.getByText("Loading assigned equipment…")).toBeInTheDocument();
    await act(async () => resolveAssignments(apiResponse([])));
    expect(
      await screen.findByText(
        "No equipment is currently assigned to your account.",
      ),
    ).toBeInTheDocument();

    cleanup();
    fetchMock.mockReset();
    fetchMock
      .mockResolvedValueOnce(apiResponse({ detail: "Service unavailable." }, 503))
      .mockResolvedValueOnce(apiResponse([]));
    renderAssetsPage(true, "employee");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Service unavailable.",
    );
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText(
        "No equipment is currently assigned to your account.",
      ),
    ).toBeInTheDocument();
  });

  it("reports duplicate serial numbers and preserves form entries", async () => {
    const user = userEvent.setup();
    fetchMock.mockImplementation(async (_url, options = {}) =>
      options.method === "POST"
        ? apiResponse(
            { detail: "An asset with this serial number already exists." },
            409,
          )
        : apiResponse([]),
    );
    renderAssetsPage(true);

    await screen.findByText("No assets have been registered yet.");
    await user.click(screen.getByRole("button", { name: "Add asset" }));
    await fillRequiredFields(user);
    await user.click(screen.getByRole("button", { name: "Create asset" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "An asset with this serial number already exists.",
    );
    expect(screen.getByLabelText("Serial number")).toHaveValue("SN-1001");
  });

  it("prevents submission when a required value is blank", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValue(apiResponse([]));
    renderAssetsPage(true);

    await screen.findByText("No assets have been registered yet.");
    await user.click(screen.getByRole("button", { name: "Add asset" }));
    const submitButton = screen.getByRole("button", { name: "Create asset" });
    expect(submitButton).toBeDisabled();
    await user.type(screen.getByLabelText("Device type"), "Laptop");
    expect(submitButton).toBeDisabled();

    fireEvent.blur(screen.getByLabelText("Manufacturer"));
    expect(await screen.findByText("Enter a manufacturer."))
      .toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([, options]) =>
      options?.method === "POST",
    )).toBe(false);
  });
});
