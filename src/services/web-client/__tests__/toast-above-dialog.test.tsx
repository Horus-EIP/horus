import React from "react";
import { beforeAll, describe, expect, it } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MantineProvider, Modal, getDefaultZIndex } from "@mantine/core";
import {
  NotificationProvider,
  useNotification,
} from "@/contexts/notification-context";

const DialogWithError = () => {
  const { error } = useNotification();
  return (
    <Modal opened onClose={() => {}} title="Create user">
      <button
        type="button"
        onClick={() => error("Password must be at least 10 characters")}
      >
        Create
      </button>
    </Modal>
  );
};

// Issue #154: toasts shown while a dialog is open were drawn under the
// dialog's blurred backdrop.
describe("Toasts above dialogs", () => {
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
  });

  it("draws a toast raised from an open dialog above the dialog and its backdrop", async () => {
    render(
      <MantineProvider>
        <NotificationProvider>
          <DialogWithError />
        </NotificationProvider>
      </MantineProvider>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "Create" }));

    const toast = await screen.findByText(
      "Password must be at least 10 characters",
    );
    const stack = screen.getByTestId("toast-stack");

    // Out of the app tree, straight under <body>, like the dialog's portal,
    // so no parent stacking context can hold it under the dialog.
    expect(stack.parentElement).toBe(document.body);
    expect(stack).toContainElement(toast);
    expect(screen.getByRole("dialog")).not.toContainElement(toast);

    // Above every Mantine layer: modal (200), popover (300), overlay (400).
    const zIndex = Number(stack.style.zIndex);
    expect(zIndex).toBeGreaterThan(getDefaultZIndex("modal"));
    expect(zIndex).toBeGreaterThan(getDefaultZIndex("overlay"));
  });

  it("still removes the toast after its delay", async () => {
    render(
      <MantineProvider>
        <NotificationProvider>
          <DialogWithError />
        </NotificationProvider>
      </MantineProvider>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "Create" }));
    await screen.findByText("Password must be at least 10 characters");

    await waitFor(
      () =>
        expect(
          screen.queryByText("Password must be at least 10 characters"),
        ).not.toBeInTheDocument(),
      { timeout: 5000 },
    );
  }, 10000);
});
