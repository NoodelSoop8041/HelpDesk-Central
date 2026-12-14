import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import App from "./App.jsx";
import { storeAccessToken } from "./api.js";

const fetchMock = vi.fn();

const baseTicket = {
  id: 21,
  title: "Unable to access shared drive",
  requester: "Morgan Employee",
  description: "Access fails after password reset.",
  priority: "Medium",
  status: "Open",
  created_at: "2026-12-11T09:00:00Z",
  updated_at: "2026-12-11T09:00:00Z",
};

function makeTicket(id, overrides = {}) {
  return {
    ...baseTicket,
    id,
    title: `Employee request ${id}`,
    ...overrides,
  };
}

function makeStats(ticket) {
  return {
    total_tickets: 1,
    open_tickets: ticket.status === "Open" ? 1 : 0,
    in_progress_tickets: ticket.status === "In Progress" ? 1 : 0,
    resolved_tickets: ticket.status === "Resolved" ? 1 : 0,
  };
}

function apiResponse(data, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(data),
  };
}

function prepareRoute(path = "/") {
  storeAccessToken("test.jwt.token", 1800);
  window.history.replaceState(null, "", path);
}

function currentUser(role) {
  return {
    id: 7,
    full_name: "Morgan Employee",
    email: "morgan@example.com",
    role,
    created_at: "2026-01-01T10:00:00Z",
    is_active: true,
  };
}

beforeEach(() => {
  fetchMock.mockReset();
  sessionStorage.clear();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  window.history.replaceState(null, "", "/");
  vi.unstubAllGlobals();
});

describe("employee submitted ticket tracking", () => {
  it("loads every employee ticket without calling staff-only ticket statistics", async () => {
    const tickets = Array.from({ length: 7 }, (_, index) =>
      makeTicket(index + 1, {
        status: index === 0 ? "In Progress" : "Open",
      }),
    );
    prepareRoute();
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(currentUser("employee"));
      }
      if (url.endsWith("/api/tickets")) {
        return apiResponse(tickets);
      }
      if (url.endsWith("/api/tickets/stats")) {
        return apiResponse({ detail: "Insufficient permissions." }, 403);
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "My submitted tickets",
      }),
    ).toBeInTheDocument();
    for (const ticket of tickets) {
      expect(
        await screen.findByText(`#${ticket.id} · ${ticket.title}`),
      ).toBeInTheDocument();
    }
    expect(screen.getAllByRole("row")).toHaveLength(8);
    const firstTicketRow = screen
      .getByText("#1 · Employee request 1")
      .closest("tr");
    expect(within(firstTicketRow).getByText("In Progress")).toBeInTheDocument();
    expect(within(firstTicketRow).getByText("Medium")).toBeInTheDocument();
    expect(within(firstTicketRow).getByText(/2026/)).toBeInTheDocument();
    expect(
      screen.queryByLabelText(/^Status for ticket/),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /My tickets/ }),
    ).toHaveAttribute("href", "/my-tickets");
    expect(
      fetchMock.mock.calls.some(([url]) => url.endsWith("/api/tickets/stats")),
    ).toBe(false);
  });

  it("shows loading while the employee ticket list is pending", async () => {
    let resolveTickets;
    prepareRoute("/my-tickets");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(currentUser("employee"));
      }
      if (url.endsWith("/api/tickets")) {
        return new Promise((resolve) => {
          resolveTickets = resolve;
        });
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    expect(await screen.findByText("Loading dashboard data…")).toBeInTheDocument();
    await waitFor(() => expect(resolveTickets).toBeTypeOf("function"));
    await act(async () => {
      resolveTickets(apiResponse([baseTicket]));
    });
    expect(
      await screen.findByText(`#${baseTicket.id} · ${baseTicket.title}`),
    ).toBeInTheDocument();
  });

  it("shows an empty state when the employee has no submitted tickets", async () => {
    prepareRoute("/my-tickets");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(currentUser("employee"));
      }
      if (url.endsWith("/api/tickets")) {
        return apiResponse([]);
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    expect(
      await screen.findByRole("heading", { name: "No tickets yet" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Submit a support request/)).toBeInTheDocument();
  });

  it("reports ticket-list errors and retries successfully", async () => {
    const user = userEvent.setup();
    let ticketRequests = 0;
    prepareRoute("/my-tickets");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(currentUser("employee"));
      }
      if (url.endsWith("/api/tickets")) {
        ticketRequests += 1;
        return ticketRequests === 1
          ? apiResponse({ detail: "Ticket service unavailable." }, 503)
          : apiResponse([baseTicket]);
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    expect(
      await screen.findByRole("heading", {
        name: "Dashboard data could not be loaded",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Ticket service unavailable.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByText(`#${baseTicket.id} · ${baseTicket.title}`),
    ).toBeInTheDocument();
    expect(ticketRequests).toBe(2);
  });

  it("manually refreshes the employee's ticket list", async () => {
    const user = userEvent.setup();
    let ticketRequests = 0;
    prepareRoute("/my-tickets");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(currentUser("employee"));
      }
      if (url.endsWith("/api/tickets")) {
        ticketRequests += 1;
        return apiResponse(
          ticketRequests === 1
            ? [baseTicket]
            : [baseTicket, makeTicket(22, { status: "Resolved" })],
        );
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    await screen.findByText(`#${baseTicket.id} · ${baseTicket.title}`);
    await user.click(screen.getByRole("button", { name: "Refresh tickets" }));
    expect(
      await screen.findByText("#22 · Employee request 22"),
    ).toBeInTheDocument();
    expect(ticketRequests).toBe(2);
  });

  it("loads employee details from the owner-scoped ticket endpoint", async () => {
    const user = userEvent.setup();
    const detailTicket = {
      ...baseTicket,
      description: "The complete ticket description.",
      updated_at: "2026-12-12T10:30:00Z",
    };
    prepareRoute("/my-tickets");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(currentUser("employee"));
      }
      if (url.endsWith("/api/tickets")) {
        return apiResponse([baseTicket]);
      }
      if (url.endsWith(`/api/tickets/${baseTicket.id}`)) {
        return apiResponse(detailTicket);
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    await user.click(
      await screen.findByRole("button", {
        name: `View details for ticket #${baseTicket.id}`,
      }),
    );

    expect(
      await screen.findByRole("heading", {
        name: `Ticket #${baseTicket.id} details`,
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("The complete ticket description.")).toBeInTheDocument();
    expect(screen.getByText("Last updated")).toBeInTheDocument();
    const detailRequest = fetchMock.mock.calls.find(([url]) =>
      url.endsWith(`/api/tickets/${baseTicket.id}`),
    );
    expect(detailRequest).toBeDefined();
    expect(detailRequest[1]?.method ?? "GET").toBe("GET");
    expect(
      fetchMock.mock.calls.some(([url]) =>
        url.endsWith(`/api/technician/tickets/${baseTicket.id}`),
      ),
    ).toBe(false);
  });

  it("shows an API error if the employee cannot retrieve ticket details", async () => {
    const user = userEvent.setup();
    prepareRoute("/my-tickets");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(currentUser("employee"));
      }
      if (url.endsWith("/api/tickets")) {
        return apiResponse([baseTicket]);
      }
      if (url.endsWith(`/api/tickets/${baseTicket.id}`)) {
        return apiResponse({ detail: "Ticket not found." }, 404);
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);
    await user.click(
      await screen.findByRole("button", {
        name: `View details for ticket #${baseTicket.id}`,
      }),
    );

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent("This ticket could not be found");
  });

  it("denies staff direct access to the employee-only ticket route", async () => {
    prepareRoute("/my-tickets");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(currentUser("technician"));
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    expect(
      await screen.findByRole("heading", { name: "Employee access required" }),
    ).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([url]) => url.endsWith("/api/tickets")),
    ).toBe(false);
  });

  it.each(["technician", "administrator"])(
    "preserves %s status-management controls on the shared dashboard",
    async (role) => {
      const user = userEvent.setup();
      let ticket = makeTicket(41);
      prepareRoute("/");
      fetchMock.mockImplementation(async (url, options = {}) => {
        if (url.endsWith("/api/auth/me")) {
          return apiResponse(currentUser(role));
        }
        if (url.endsWith("/api/tickets/stats")) {
          return apiResponse(makeStats(ticket));
        }
        if (url.endsWith("/api/tickets") && !options.method) {
          return apiResponse([ticket]);
        }
        if (
          url.endsWith(`/api/tickets/${ticket.id}/status`) &&
          options.method === "PATCH"
        ) {
          ticket = { ...ticket, status: JSON.parse(options.body).status };
          return apiResponse(ticket);
        }
        throw new Error(`Unexpected request: ${url}`);
      });

      render(<App />);

      const statusSelect = await screen.findByLabelText(
        `Status for ticket ${ticket.id}: ${ticket.title}`,
      );
      await user.selectOptions(statusSelect, "Resolved");

      await waitFor(() => {
        expect(statusSelect).toHaveValue("Resolved");
      });
      expect(
        fetchMock.mock.calls.some(
          ([url, options]) =>
            url.endsWith(`/api/tickets/${ticket.id}/status`) &&
            options.method === "PATCH",
        ),
      ).toBe(true);
    },
  );
});
