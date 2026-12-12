import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";

import App from "./App.jsx";
import { storeAccessToken } from "./api.js";

const fetchMock = vi.fn();

const ticket = {
  id: 21,
  title: "Unable to access shared drive",
  requester: "Morgan Employee",
  description: "Access fails after password reset.",
  priority: "Medium",
  status: "In Progress",
  created_at: "2026-12-11T09:00:00Z",
  updated_at: "2026-12-11T09:00:00Z",
};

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

function currentUser(role) {
  return {
    id: 1,
    full_name: "Test User",
    email: "test.user@example.com",
    role,
    created_at: "2026-01-01T00:00:00Z",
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
  setPath("/");
  vi.unstubAllGlobals();
});

describe("Technician dashboard access and navigation", () => {
  it.each(["technician", "administrator"])(
    "allows an authenticated %s to use the technician dashboard",
    async (role) => {
      prepareAuthenticatedRoute("/technician");
      fetchMock.mockImplementation(async (url) => {
        if (url.endsWith("/api/auth/me")) {
          return apiResponse(currentUser(role));
        }
        if (url.endsWith("/api/technician/tickets")) {
          return apiResponse([ticket]);
        }
        throw new Error(`Unexpected request: ${url}`);
      });

      render(<App />);

      expect(
        await screen.findByRole("heading", {
          name: "Technician ticket queue",
        }),
      ).toBeInTheDocument();
      expect(
        await screen.findByText(/Unable to access shared drive/, {
          selector: "strong",
        }),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("link", { name: "Technician tickets" }),
      ).toHaveAttribute("aria-current", "page");
      const userManagementLink = screen.queryByRole("link", {
        name: "User management",
      });
      if (role === "administrator") {
        expect(userManagementLink).toBeInTheDocument();
      } else {
        expect(userManagementLink).not.toBeInTheDocument();
      }
    },
  );

  it("does not show technician navigation to employees", async () => {
    prepareAuthenticatedRoute("/assets");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(currentUser("employee"));
      }
      if (url.endsWith("/api/assets/my")) {
        return apiResponse([]);
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    expect(
      await screen.findByRole("heading", { name: "My assigned equipment" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Technician tickets" }),
    ).not.toBeInTheDocument();
  });

  it("blocks employees from opening the technician dashboard directly", async () => {
    prepareAuthenticatedRoute("/technician");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse(currentUser("employee"));
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    render(<App />);

    expect(
      await screen.findByRole("heading", {
        name: "Technician access required",
      }),
    ).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([url]) =>
        url.endsWith("/api/technician/tickets"),
      ),
    ).toBe(false);
  });
});
