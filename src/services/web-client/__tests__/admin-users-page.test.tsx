import React from "react";
import {
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MantineProvider } from "@mantine/core";
import { NotificationProvider } from "@/contexts/notification-context";
import AdminUsersPage from "@/app/(protected)/admin/users/page";
import { userApi } from "@/lib/users/api";
import type { User } from "@/lib/types";

const mockCurrentUser: User = {
  id: 1,
  username: "boss",
  role: "admin",
  is_active: true,
};

vi.mock("@/components/auth/auth-provider", () => ({
  useAuth: () => ({ user: mockCurrentUser }),
}));

const users: User[] = [
  mockCurrentUser,
  { id: 2, username: "alice", role: "user", is_active: true },
];

// Issue #157: an admin who changed their own role kept the admin pages,
// because the web client keeps the role it read at login. Self role changes
// are refused by the API and the page does not offer them.
describe("AdminUsersPage own role", () => {
  beforeAll(() => {
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      configurable: true,
      value: (query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addListener: () => {},
        removeListener: () => {},
        addEventListener: () => {},
        removeEventListener: () => {},
        dispatchEvent: () => false,
      }),
    });
    class ResizeObserverStub {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
    window.ResizeObserver =
      ResizeObserverStub as unknown as typeof ResizeObserver;
  });

  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(userApi, "listUsers").mockResolvedValue(users);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  const renderPage = () =>
    render(
      <MantineProvider>
        <NotificationProvider>
          <AdminUsersPage />
        </NotificationProvider>
      </MantineProvider>,
    );

  const editButtonFor = async (username: string) => {
    await waitFor(() => expect(screen.getByText(username)).toBeInTheDocument());
    const index = users.findIndex((u) => u.username === username);
    return screen.getAllByRole("button", { name: "Edit user role" })[index];
  };

  it("does not open the role editor for the signed-in admin", async () => {
    const updateRole = vi.spyOn(userApi, "updateRole");
    renderPage();

    fireEvent.click(await editButtonFor("boss"));

    await waitFor(() =>
      expect(
        screen.getByText("You can't change your own role."),
      ).toBeInTheDocument(),
    );
    expect(
      screen.queryByText(/Changing role for user/i),
    ).not.toBeInTheDocument();
    expect(updateRole).not.toHaveBeenCalled();
  });

  it("still opens the role editor for another user", async () => {
    renderPage();

    fireEvent.click(await editButtonFor("alice"));

    await waitFor(() =>
      expect(screen.getByText(/Changing role for user/i)).toBeInTheDocument(),
    );
  });
});
