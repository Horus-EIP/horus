import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import TasksPage from "@/app/(protected)/tasks/page";
import { chatApi } from "@/lib/chat/api";

vi.mock("@/contexts/notification-context", () => ({
  useNotification: () => ({ error: vi.fn() }),
}));
vi.mock("@/components/auth/auth-provider", () => ({
  useAuth: () => ({ user: { role: "admin" } }),
}));

describe("TasksPage stats tiles", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows the Timeout count", async () => {
    vi.spyOn(chatApi, "getTaskQueueStats").mockResolvedValue({
      ok: true,
      data: {
        pending: 0,
        running: 0,
        completed: 4,
        failed: 0,
        cancelled: 1,
        timeout: 2,
        total: 7,
      },
    } as never);
    vi.spyOn(chatApi, "listTasks").mockResolvedValue({
      ok: true,
      data: [],
    } as never);

    render(<TasksPage />);

    const tile = (await screen.findByText("Timeout")).parentElement!;
    expect(tile).toHaveTextContent("2");
  });
});
