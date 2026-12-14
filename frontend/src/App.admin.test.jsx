import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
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

const accountList = [
  adminUser,
  {
    id: 2,
    full_name: "Taylor Employee",
    email: "taylor@example.com",
    role: "employee",
    created_at: "2026-02-01T10:00:00Z",
    is_active: true,
  },
];

function apiResponse(data, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(data),
  };
}

function setPath(path) {
  window.history.replaceState(null, "", path);
}

function prepareAuthenticatedRoute(path) {
  storeAccessToken("test.jwt.token", 1800);
  setPath(path);
}

beforeEach(() => {
  fetchMock.mockReset();
  sessionStorage.clear();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  setPath("/");
  vi.unstubAllGlobals();
});

describe("administrator user management routing and navigation", () => {
  it("allows administrators to open user management and shows its navigation entry", async () => {
    prepareAuthenticatedRoute("/admin/users");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(adminUser);
      }
      if (url.endsWith("/api/admin/users")) {
        return apiResponse(accountList);
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    expect(
      await screen.findByRole("heading", { name: "User management" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "User management" }),
    ).toHaveAttribute("aria-current", "page");
    expect(await screen.findByText("Taylor Employee")).toBeInTheDocument();
  });

  it.each(["employee", "technician"])(
    "denies %s direct access without requesting the admin user list",
    async (role) => {
      prepareAuthenticatedRoute("/admin/users");
      fetchMock.mockImplementation(async (url) => {
        if (url.endsWith("/api/auth/me")) {
          return apiResponse({ ...adminUser, role });
        }
        throw new Error(`Unexpected request: ${url}`);
      });

      render(<App />);

      expect(
        await screen.findByRole("heading", {
          name: "Administrator access required",
        }),
      ).toBeInTheDocument();
      expect(
        fetchMock.mock.calls.some(([url]) => url.endsWith("/api/admin/users")),
      ).toBe(false);
    },
  );

  it("removes management access after an administrator demotes their own account", async () => {
    const user = userEvent.setup();
    prepareAuthenticatedRoute("/admin/users");
    fetchMock.mockImplementation(async (url, options = {}) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(adminUser);
      }
      if (url.endsWith("/api/admin/users") && !options.method) {
        return apiResponse(accountList);
      }
      if (
        url.endsWith("/api/admin/users/1/role") &&
        options.method === "PATCH"
      ) {
        return apiResponse({ ...adminUser, role: "employee" });
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    await user.click(
      await screen.findByRole("button", {
        name: "Manage role for Alex Administrator",
      }),
    );
    await user.selectOptions(screen.getByLabelText("New role"), "employee");
    await user.type(
      screen.getByLabelText("Audit reason"),
      "Approved administrator transition",
    );
    await user.click(screen.getByRole("button", { name: "Review role change" }));
    await user.click(
      screen.getByRole("button", { name: "Confirm role change" }),
    );

    expect(
      await screen.findByRole("heading", {
        name: "Administrator access required",
      }),
    ).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.filter(([url]) => url.endsWith("/api/admin/users")),
    ).toHaveLength(1);
  });

  it.each([
    ["administrator", true],
    ["technician", false],
    ["employee", false],
  ])(
    "shows user-management navigation for %s on the dashboard: %s",
    async (role, shouldShow) => {
      prepareAuthenticatedRoute("/");
      fetchMock.mockImplementation(async (url) => {
        if (url.endsWith("/api/auth/me")) {
          return apiResponse({ ...adminUser, role });
        }
        if (url.endsWith("/api/tickets")) {
          return apiResponse([]);
        }
        if (url.endsWith("/api/tickets/stats")) {
          if (role === "employee") {
            return apiResponse({ detail: "Insufficient permissions." }, 403);
          }
          return apiResponse({
            total_tickets: 0,
            open_tickets: 0,
            in_progress_tickets: 0,
            resolved_tickets: 0,
          });
        }
        throw new Error(`Unexpected request: ${url}`);
      });

      render(<App />);

      expect(
        await screen.findByRole("heading", {
          name: role === "employee" ? "My submitted tickets" : "Dashboard",
        }),
      ).toBeInTheDocument();
      const managementLink = screen.queryByRole("link", {
        name: "User management",
      });
      if (shouldShow) {
        expect(managementLink).toBeInTheDocument();
      } else {
        expect(managementLink).not.toBeInTheDocument();
      }
    },
  );

  it.each([
    ["administrator", true],
    ["technician", false],
  ])(
    "shows user-management navigation for %s on technician tickets: %s",
    async (role, shouldShow) => {
      prepareAuthenticatedRoute("/technician");
      fetchMock.mockImplementation(async (url) => {
        if (url.endsWith("/api/auth/me")) {
          return apiResponse({ ...adminUser, role });
        }
        if (url.endsWith("/api/technician/tickets")) {
          return apiResponse([]);
        }
        throw new Error(`Unexpected request: ${url}`);
      });

      render(<App />);

      expect(
        await screen.findByRole("heading", { name: "Technician ticket queue" }),
      ).toBeInTheDocument();
      const managementLink = screen.queryByRole("link", {
        name: "User management",
      });
      if (shouldShow) {
        expect(managementLink).toBeInTheDocument();
      } else {
        expect(managementLink).not.toBeInTheDocument();
      }
    },
  );
});
