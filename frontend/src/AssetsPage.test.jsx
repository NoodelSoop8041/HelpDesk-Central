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

function renderAssetsPage(isUserAuthenticated = false) {
  if (isUserAuthenticated) {
    storeAccessToken("test.jwt.token", 1800);
  }
  return render(
    <AssetsPage
      isUserAuthenticated={isUserAuthenticated}
      onLogout={vi.fn()}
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
  it("shows a loading indicator until the inventory request completes", async () => {
    let resolveInventory;
    fetchMock.mockReturnValue(
      new Promise((resolve) => {
        resolveInventory = resolve;
      }),
    );
    renderAssetsPage();

    expect(screen.getByText("Loading assets…")).toBeInTheDocument();

    await act(async () => {
      resolveInventory(apiResponse([]));
    });
    expect(
      await screen.findByText("No assets have been registered yet."),
    ).toBeInTheDocument();
  });

  it("loads an empty inventory and renders hardware asset columns", async () => {
    fetchMock.mockResolvedValue(apiResponse([]));
    renderAssetsPage();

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
    expect(screen.getByText(/to add or edit equipment\./))
      .toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add asset" }))
      .not.toBeInTheDocument();
  });

  it("does not show edit actions to unauthenticated visitors", async () => {
    fetchMock.mockResolvedValue(
      apiResponse([
        {
          id: 21,
          device_type: "Laptop",
          manufacturer: "Lenovo",
          model: "ThinkPad T14",
          serial_number: "SN-1001",
          status: "Available",
        },
      ]),
    );
    renderAssetsPage();

    expect(
      await screen.findByRole("cell", { name: "SN-1001" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Edit SN-1001" }),
    ).not.toBeInTheDocument();
  });

  it("registers an asset and refreshes the inventory", async () => {
    const user = userEvent.setup();
    const registeredAsset = {
      id: 21,
      device_type: "Laptop",
      manufacturer: "Lenovo",
      model: "ThinkPad T14",
      serial_number: "SN-1001",
      status: "Assigned",
      created_at: "2026-11-22T20:00:00Z",
      updated_at: "2026-11-22T20:00:00Z",
    };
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

    expect(
      await screen.findByText("No assets have been registered yet."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add asset" }));

    await fillRequiredFields(user);
    await user.selectOptions(screen.getByLabelText("Status"), "Assigned");
    await user.click(screen.getByRole("button", { name: "Create asset" }));

    expect(
      await screen.findByText("Asset SN-1001 created successfully."),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("cell", { name: "ThinkPad T14" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Laptop" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Lenovo" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "SN-1001" })).toBeInTheDocument();
    expect(screen.getByText("Assigned")).toHaveClass("asset-status");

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
      status: "Assigned",
    });
    expect(screen.queryByLabelText("Device type")).not.toBeInTheDocument();
  });

  it("edits an asset and displays the refreshed inventory record", async () => {
    const user = userEvent.setup();
    const originalAsset = {
      id: 21,
      device_type: "Laptop",
      manufacturer: "Lenovo",
      model: "ThinkPad T14",
      serial_number: "SN-1001",
      status: "Available",
      created_at: "2026-11-22T20:00:00Z",
      updated_at: "2026-11-22T20:00:00Z",
    };
    const updatedAsset = {
      ...originalAsset,
      model: "ThinkPad T16",
      status: "Retired",
      updated_at: "2026-11-22T21:00:00Z",
    };
    let inventoryRequestCount = 0;
    fetchMock.mockImplementation(async (_url, options = {}) => {
      if (options.method === "PATCH") {
        return apiResponse(updatedAsset);
      }
      inventoryRequestCount += 1;
      return apiResponse([
        inventoryRequestCount === 1 ? originalAsset : updatedAsset,
      ]);
    });
    renderAssetsPage(true);

    expect(
      await screen.findByRole("cell", { name: "ThinkPad T14" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Edit SN-1001" }));
    expect(screen.getByLabelText("Model")).toHaveValue("ThinkPad T14");
    await user.clear(screen.getByLabelText("Model"));
    await user.type(screen.getByLabelText("Model"), "ThinkPad T16");
    await user.selectOptions(screen.getByLabelText("Status"), "Retired");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(
      await screen.findByText("Asset SN-1001 updated successfully."),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("cell", { name: "ThinkPad T16" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Retired")).toHaveClass("asset-status");

    const updateRequest = fetchMock.mock.calls.find(
      ([, options]) => options?.method === "PATCH",
    );
    expect(updateRequest[0]).toBe("http://localhost:8000/api/assets/21");
    expect(updateRequest[1].headers.Authorization).toBe("Bearer test.jwt.token");
    expect(JSON.parse(updateRequest[1].body)).toEqual({
      device_type: "Laptop",
      manufacturer: "Lenovo",
      model: "ThinkPad T16",
      serial_number: "SN-1001",
      status: "Retired",
    });
  });

  it("shows API errors and can retry loading the inventory", async () => {
    const user = userEvent.setup();
    fetchMock
      .mockRejectedValueOnce(new Error("Network unavailable"))
      .mockResolvedValueOnce(apiResponse([]));
    renderAssetsPage();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Network unavailable",
    );
    await user.click(screen.getByRole("button", { name: "Retry" }));

    expect(
      await screen.findByText("No assets have been registered yet."),
    ).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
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
      "That serial number is already registered. Use a unique serial number.",
    );
    expect(screen.getByLabelText("Serial number")).toHaveValue("SN-1001");
  });

  it("shows API failures and keeps the entered asset details", async () => {
    const user = userEvent.setup();
    fetchMock.mockImplementation(async (_url, options = {}) =>
      options.method === "POST"
        ? apiResponse({ detail: "Asset service unavailable." }, 503)
        : apiResponse([]),
    );
    renderAssetsPage(true);

    await screen.findByText("No assets have been registered yet.");
    await user.click(screen.getByRole("button", { name: "Add asset" }));
    await fillRequiredFields(user);
    await user.click(screen.getByRole("button", { name: "Create asset" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The asset service is temporarily unavailable.",
    );
    expect(screen.getByLabelText("Serial number")).toHaveValue("SN-1001");
    expect(screen.getByRole("heading", { name: "Add asset" }))
      .toBeInTheDocument();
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

  it("prevents duplicate submissions while the request is pending", async () => {
    const user = userEvent.setup();
    let resolveCreate;
    fetchMock.mockImplementation(async (_url, options = {}) => {
      if (options.method === "POST") {
        return new Promise((resolve) => {
          resolveCreate = resolve;
        });
      }
      return apiResponse([]);
    });
    renderAssetsPage(true);

    await screen.findByText("No assets have been registered yet.");
    await user.click(screen.getByRole("button", { name: "Add asset" }));
    await fillRequiredFields(user);
    await user.click(screen.getByRole("button", { name: "Create asset" }));

    expect(
      screen.getByRole("button", { name: "Saving asset…" }),
    ).toBeDisabled();
    fireEvent.submit(
      screen.getByRole("button", { name: "Saving asset…" }).closest("form"),
    );
    expect(
      fetchMock.mock.calls.filter(([, options]) => options?.method === "POST"),
    ).toHaveLength(1);
    resolveCreate(
      apiResponse({
        id: 22,
        device_type: "Laptop",
        manufacturer: "Lenovo",
        model: "ThinkPad T14",
        serial_number: "SN-1001",
        status: "Available",
        created_at: "2026-11-22T20:00:00Z",
        updated_at: "2026-11-22T20:00:00Z",
      }, 201),
    );

    await waitFor(() => {
      expect(
        screen.queryByRole("button", { name: "Saving asset…" }),
      ).not.toBeInTheDocument();
    });
  });
});
