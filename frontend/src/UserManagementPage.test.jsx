import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import UserManagementPage from "./UserManagementPage.jsx";
import { storeAccessToken } from "./api.js";

const fetchMock = vi.fn();

const users = [
  {
    id: 1,
    full_name: "Alex Administrator",
    email: "alex@example.com",
    role: "administrator",
    created_at: "2026-01-01T10:00:00Z",
    is_active: true,
  },
  {
    id: 2,
    full_name: "Taylor Employee",
    email: "taylor@example.com",
    role: "employee",
    created_at: "2026-02-01T10:00:00Z",
    is_active: false,
  },
];

function apiResponse(data, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(data),
  };
}

function renderPage() {
  return render(
    <UserManagementPage
      isUserAuthenticated
      onLogout={vi.fn()}
    />,
  );
}

beforeEach(() => {
  fetchMock.mockReset();
  sessionStorage.clear();
  storeAccessToken("test.jwt.token", 1800);
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

describe("administrator user management page", () => {
  it("shows loading state before rendering user identity, role, and active state", async () => {
    let resolveList;
    fetchMock.mockReturnValue(
      new Promise((resolve) => {
        resolveList = resolve;
      }),
    );

    renderPage();
    expect(screen.getByRole("status")).toHaveTextContent("Loading users");
    resolveList(apiResponse(users));

    expect(await screen.findByText("Alex Administrator")).toBeInTheDocument();
    expect(screen.getByText("alex@example.com")).toBeInTheDocument();
    expect(screen.getByText("Administrator")).toBeInTheDocument();
    expect(screen.getByText("Taylor Employee")).toBeInTheDocument();
    expect(screen.getByText("Inactive")).toBeInTheDocument();
    expect(screen.queryByText(/hashed_password/i)).not.toBeInTheDocument();
    await waitFor(() => {
      expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe(
        "Bearer test.jwt.token",
      );
    });
  });

  it("shows an empty state when no accounts are returned", async () => {
    fetchMock.mockResolvedValue(apiResponse([]));

    renderPage();

    expect(
      await screen.findByText("No registered users."),
    ).toBeInTheDocument();
  });

  it("shows an API error and retries loading users", async () => {
    const user = userEvent.setup();
    fetchMock
      .mockResolvedValueOnce(apiResponse({ detail: "Service unavailable." }, 500))
      .mockResolvedValueOnce(apiResponse(users));

    renderPage();

    expect(
      await screen.findByRole("heading", { name: "Users could not be loaded" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Service unavailable.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Taylor Employee")).toBeInTheDocument();
  });

  it("reviews and submits a role change with the required audit reason", async () => {
    const user = userEvent.setup();
    const updatedUser = { ...users[1], role: "technician" };
    let currentUsers = users;
    fetchMock.mockImplementation(async (url, options = {}) => {
      if (url.endsWith("/api/admin/users") && !options.method) {
        return apiResponse(currentUsers);
      }
      if (
        url.endsWith("/api/admin/users/2/role") &&
        options.method === "PATCH"
      ) {
        expect(JSON.parse(options.body)).toEqual({
          role: "technician",
          reason: "Approved support rotation",
        });
        currentUsers = [users[0], updatedUser];
        return apiResponse(updatedUser);
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    renderPage();
    await user.click(
      await screen.findByRole("button", {
        name: "Manage role for Taylor Employee",
      }),
    );
    await user.selectOptions(screen.getByLabelText("New role"), "technician");
    await user.type(
      screen.getByLabelText("Audit reason"),
      "Approved support rotation",
    );
    await user.click(screen.getByRole("button", { name: "Review role change" }));

    expect(screen.getByRole("alertdialog")).toHaveTextContent(
      "Change Taylor Employee's role from Employee to Technician?",
    );
    await user.click(
      screen.getByRole("button", { name: "Confirm role change" }),
    );

    expect(
      await screen.findByRole("status"),
    ).toHaveTextContent("Taylor Employee's role was changed to Technician.");
    expect(screen.getAllByText("Technician").length).toBeGreaterThan(0);
    const updateCall = fetchMock.mock.calls.find(
      ([url, options]) =>
        url.endsWith("/api/admin/users/2/role") &&
        options.method === "PATCH",
    );
    expect(updateCall[1].headers.Authorization).toBe(
      "Bearer test.jwt.token",
    );
  });

  it.each([
    [401, "Session expired.", "Your session has expired"],
    [403, "Administrator access is required.", "Administrator access is required"],
    [404, "User not found.", "This user could not be found"],
    [
      409,
      "The last active administrator cannot be demoted.",
      "The last active administrator cannot be demoted",
    ],
  ])(
    "explains role update HTTP %s failures",
    async (status, detail, expectedMessage) => {
      const user = userEvent.setup();
      fetchMock.mockImplementation(async (url, options = {}) => {
        if (url.endsWith("/api/admin/users") && !options.method) {
          return apiResponse(users);
        }
        if (url.endsWith("/api/admin/users/2/role")) {
          return apiResponse({ detail }, status);
        }
        throw new Error(`Unexpected request: ${url}`);
      });

      renderPage();
      await user.click(
        await screen.findByRole("button", {
          name: "Manage role for Taylor Employee",
        }),
      );
      await user.selectOptions(screen.getByLabelText("New role"), "technician");
      await user.type(
        screen.getByLabelText("Audit reason"),
        "Approved support rotation",
      );
      await user.click(
        screen.getByRole("button", { name: "Review role change" }),
      );
      await user.click(
        screen.getByRole("button", { name: "Confirm role change" }),
      );

      expect(await screen.findByRole("alert")).toHaveTextContent(
        expectedMessage,
      );
    },
  );

  it("prevents repeated submissions while a role update is pending", async () => {
    const user = userEvent.setup();
    const updatedUser = { ...users[1], role: "technician" };
    let currentUsers = users;
    let resolveUpdate;
    fetchMock.mockImplementation(async (url, options = {}) => {
      if (url.endsWith("/api/admin/users") && !options.method) {
        return apiResponse(currentUsers);
      }
      if (
        url.endsWith("/api/admin/users/2/role") &&
        options.method === "PATCH"
      ) {
        return new Promise((resolve) => {
          resolveUpdate = () => {
            currentUsers = [users[0], updatedUser];
            resolve(apiResponse(updatedUser));
          };
        });
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    renderPage();
    await user.click(
      await screen.findByRole("button", {
        name: "Manage role for Taylor Employee",
      }),
    );
    await user.selectOptions(screen.getByLabelText("New role"), "technician");
    await user.type(
      screen.getByLabelText("Audit reason"),
      "Approved support rotation",
    );
    await user.click(screen.getByRole("button", { name: "Review role change" }));
    const confirmButton = screen.getByRole("button", {
      name: "Confirm role change",
    });
    await user.click(confirmButton);

    expect(
      await screen.findByRole("button", { name: "Saving…" }),
    ).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Saving…" }));
    expect(
      fetchMock.mock.calls.filter(
        ([url, options]) =>
          url.endsWith("/api/admin/users/2/role") &&
          options.method === "PATCH",
      ),
    ).toHaveLength(1);

    resolveUpdate();
    expect(
      await screen.findByText("Taylor Employee's role was changed to Technician."),
    ).toBeInTheDocument();
  });
});
