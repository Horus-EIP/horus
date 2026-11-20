import React from "react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MantineProvider } from "@mantine/core";
import DemoBar from "@/components/demo/demo-bar";

const { session } = vi.hoisted(() => ({
  session: { resetDemo: vi.fn(), switchPersona: vi.fn() },
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/components/auth/auth-provider", () => ({
  useAuth: () => ({ refresh: vi.fn(async () => {}) }),
}));

vi.mock("@/lib/demo/engine/session", () => ({
  PERSONA_FOR_ROLE: { user: "horus.user", manager: "horus.manager", admin: "horus.admin" },
  resetDemo: session.resetDemo,
  switchPersona: session.switchPersona,
}));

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
  window.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
});

describe("demo bar: Reset demo", () => {
  let confirmSpy: MockInstance<(message?: string) => boolean>;

  beforeEach(() => {
    window.localStorage.clear();
    window.localStorage.setItem("horus-demo-welcome-seen", "true");
    session.resetDemo.mockReset();
    confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
  });

  afterEach(() => confirmSpy.mockRestore());

  function renderBar() {
    return render(
      <MantineProvider>
        <DemoBar />
      </MantineProvider>
    );
  }

  it("asks in the page, and Cancel keeps the demo as it is", async () => {
    renderBar();
    fireEvent.click(screen.getByRole("button", { name: /reset/i }));
    expect(await screen.findByText("Reset the demo?")).toBeTruthy();
    fireEvent.click(screen.getByTestId("demo-reset-cancel"));
    await waitFor(() => expect(screen.queryByText("Reset the demo?")).toBeNull());
    expect(session.resetDemo).not.toHaveBeenCalled();
    expect(window.localStorage.getItem("horus-demo-welcome-seen")).toBe("true");
    expect(confirmSpy).not.toHaveBeenCalled();
  });

  it("resets the demo and clears the welcome flag once confirmed in the page", async () => {
    // jsdom cannot navigate: it reports the dashboard reload as "not implemented".
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    renderBar();
    fireEvent.click(screen.getByRole("button", { name: /reset/i }));
    fireEvent.click(await screen.findByTestId("demo-reset-confirm"));
    consoleError.mockRestore();
    expect(session.resetDemo).toHaveBeenCalledTimes(1);
    expect(window.localStorage.getItem("horus-demo-welcome-seen")).toBeNull();
    expect(confirmSpy).not.toHaveBeenCalled();
  });
});
