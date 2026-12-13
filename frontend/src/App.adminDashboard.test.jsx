import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import App from "./App.jsx";
import { storeAccessToken } from "./api.js";

const fetchMock = vi.fn();

const adminUser = {
  id: 1,
  full_name: "Alex Administrator",
  email: "alex@example.com",
  role: "administrator",
  created_at: "2026-01-01T10:00:00Z",
  is_active: true,
};

const dashboardStats = {
  total_tickets: 12,
  open_tickets: 5,
  in_progress_tickets: 4,
  resolved_tickets: 3,
  total_hardware_assets: 8,
  available_assets: 2,
  assigned_assets: 5,
  retired_assets: 1,
};

function apiResponse(data, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(data),
  };
}

function prepareAuthenticatedRoute(role) {
  storeAccessToken("test.jwt.token", 1800);
  window.history.replaceState(null, "", "/admin/dashboard");
  fetchMock.mockImplementation(async (url) => {
    if (url.endsWith("/api/auth/me")) {
      return apiResponse({ ...adminUser, role });
    }
    if (url.endsWith("/api/admin/dashboard/stats")) {
      return apiResponse(dashboardStats);
    }
    throw new Error(`Unexpected request: ${url}`);
  });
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

describe("administrator dashboard routing and rendering", () => {
  it("renders ticket and hardware statistics for administrators", async () => {
    prepareAuthenticatedRoute("administrator");

    render(<App />);

    expect(
      await screen.findByRole("heading", { name: "Admin dashboard" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("Ticket overview")).toBeInTheDocument();
    expect(screen.getByText("Hardware inventory")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByText("Available")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Admin dashboard" }),
    ).toHaveAttribute("aria-current", "page");
  });

  it.each(["employee", "technician"])(
    "denies %s direct access without requesting dashboard statistics",
    async (role) => {
      prepareAuthenticatedRoute(role);

      render(<App />);

      expect(
        await screen.findByRole("heading", {
          name: "Administrator access required",
        }),
      ).toBeInTheDocument();
      expect(
        fetchMock.mock.calls.some(([url]) =>
          url.endsWith("/api/admin/dashboard/stats"),
        ),
      ).toBe(false);
    },
  );

  it("shows loading state, reports an API error, and retries successfully", async () => {
    const user = userEvent.setup();
    let resolveFirstStats;
    let statsRequestCount = 0;
    prepareAuthenticatedRoute("administrator");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(adminUser);
      }
      if (url.endsWith("/api/admin/dashboard/stats")) {
        statsRequestCount += 1;
        if (statsRequestCount === 1) {
          return new Promise((resolve) => {
            resolveFirstStats = resolve;
          });
        }
        return apiResponse(dashboardStats);
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    expect(
      await screen.findByText("Loading dashboard statistics…"),
    ).toHaveAttribute("role", "status");
    await act(async () => {
      resolveFirstStats(apiResponse({ detail: "Dashboard unavailable." }, 500));
    });
    expect(
      await screen.findByRole("heading", {
        name: "Dashboard statistics could not be loaded",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Dashboard unavailable.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("12")).toBeInTheDocument();
    expect(statsRequestCount).toBe(2);
  });

  it("shows zero values for an empty dashboard", async () => {
    prepareAuthenticatedRoute("administrator");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(adminUser);
      }
      if (url.endsWith("/api/admin/dashboard/stats")) {
        return apiResponse(
          Object.fromEntries(
            Object.keys(dashboardStats).map((field) => [field, 0]),
          ),
        );
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    expect(
      await screen.findByRole("heading", { name: "Hardware inventory" }),
    ).toBeInTheDocument();
    expect(screen.getAllByText("0")).toHaveLength(8);
  });
});
