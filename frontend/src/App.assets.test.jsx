import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";

import App from "./App.jsx";
import { storeAccessToken } from "./api.js";

const fetchMock = vi.fn();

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

beforeEach(() => {
  fetchMock.mockReset();
  sessionStorage.clear();
  setPath("/assets");
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  setPath("/");
  vi.unstubAllGlobals();
});

describe("App asset routing", () => {
  it("opens the inventory page directly at /assets", async () => {
    storeAccessToken("test.jwt.token", 1800);
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/auth/me")) {
        return apiResponse({
          id: 1,
          full_name: "Test Employee",
          email: "employee@example.com",
          role: "employee",
          created_at: "2026-01-01T00:00:00Z",
        });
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
    expect(screen.getByRole("link", { name: "My equipment" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(
      await screen.findByText(
        "No equipment is currently assigned to your account.",
      ),
    ).toBeInTheDocument();
  });

  it("links the dashboard Assets navigation to the inventory route", async () => {
    setPath("/");
    fetchMock.mockImplementation(async (url) => {
      if (url.endsWith("/api/tickets")) {
        return apiResponse([]);
      }
      if (url.endsWith("/api/tickets/stats")) {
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
      await screen.findByRole("heading", { name: "Dashboard" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Assets" })).toHaveAttribute(
      "href",
      "/assets",
    );
  });
});
