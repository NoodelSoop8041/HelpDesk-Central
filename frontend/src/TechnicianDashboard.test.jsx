import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { storeAccessToken } from "./api.js";
import TechnicianDashboard from "./TechnicianDashboard.jsx";

const fetchMock = vi.fn();

const ticket = {
  id: 12,
  title: "Laptop cannot connect to Wi-Fi",
  requester: "Riley Employee",
  description: "Connection drops after login.",
  priority: "High",
  status: "Open",
  created_at: "2026-12-10T12:30:00Z",
  updated_at: "2026-12-10T12:30:00Z",
};

function apiResponse(data, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(data),
  };
}

function renderDashboard() {
  storeAccessToken("test.jwt.token", 1800);
  return render(
    <TechnicianDashboard
      isUserAuthenticated
      onLogout={vi.fn()}
    />,
  );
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

describe("TechnicianDashboard", () => {
  it("shows loading state and then renders ticket details from the API", async () => {
    let resolveTickets;
    fetchMock.mockReturnValue(
      new Promise((resolve) => {
        resolveTickets = resolve;
      }),
    );
    renderDashboard();

    expect(screen.getByText("Loading technician tickets…")).toBeInTheDocument();

    await act(async () => {
      resolveTickets(apiResponse([ticket]));
    });

    expect(
      await screen.findByText(/Laptop cannot connect to Wi-Fi/, {
        selector: "strong",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Riley Employee")).toBeInTheDocument();
    expect(screen.getByText("Connection drops after login.")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText("Open")).toBeInTheDocument();
    expect(screen.getByText(/2026/)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/technician\/tickets$/),
      expect.objectContaining({
        headers: { Authorization: "Bearer test.jwt.token" },
      }),
    );
  });

  it("shows an empty state when the queue has no tickets", async () => {
    fetchMock.mockResolvedValue(apiResponse([]));
    renderDashboard();

    expect(
      await screen.findByRole("heading", { name: "No tickets in the queue" }),
    ).toBeInTheDocument();
  });

  it("shows an API error and lets the user retry", async () => {
    const user = userEvent.setup();
    fetchMock
      .mockResolvedValueOnce(apiResponse({ detail: "Service unavailable" }, 503))
      .mockResolvedValueOnce(apiResponse([ticket]));
    renderDashboard();

    expect(await screen.findByText("Service unavailable")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));

    expect(
      await screen.findByText(/Laptop cannot connect to Wi-Fi/, {
        selector: "strong",
      }),
    ).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("explains when the API denies technician access", async () => {
    fetchMock.mockResolvedValue(
      apiResponse({ detail: "Insufficient permissions." }, 403),
    );
    renderDashboard();

    expect(
      await screen.findByText(
        "Your account does not have permission to access technician tickets.",
      ),
    ).toBeInTheDocument();
  });

  it("loads an individual ticket from the detail endpoint", async () => {
    const user = userEvent.setup();
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/technician/tickets")) {
        return apiResponse([ticket]);
      }
      if (url.endsWith("/api/technician/tickets/12")) {
        return apiResponse(ticket);
      }
      throw new Error(`Unexpected request: ${url}`);
    });
    renderDashboard();

    await user.click(
      await screen.findByRole("button", { name: "View details" }),
    );

    expect(
      await screen.findByRole("heading", { name: "Ticket #12 details" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Submission date")).toBeInTheDocument();
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringMatching(/\/api\/technician\/tickets\/12$/),
        expect.objectContaining({
          headers: { Authorization: "Bearer test.jwt.token" },
        }),
      );
    });
  });

  it("provides a manual refresh action", async () => {
    const user = userEvent.setup();
    fetchMock.mockResolvedValue(apiResponse([ticket]));
    renderDashboard();

    await screen.findByRole("button", { name: "View details" });
    await user.click(screen.getByRole("button", { name: "Refresh tickets" }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  });
});
