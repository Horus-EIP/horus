import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import TasksPage from "@/app/(protected)/tasks/page";
import { chatApi } from "@/lib/chat/api";

let role = "user";
const notifyError = vi.fn();

vi.mock("@/components/auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: 1, username: "user", role } }),
}));

vi.mock("@/contexts/notification-context", () => ({
  useNotification: () => ({ error: notifyError }),
}));

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(chatApi, "getTaskQueueStats").mockResolvedValue({
    ok: true,
    data: {
      pending: 0,
      running: 0,
      completed: 1,
      failed: 0,
      cancelled: 0,
      total: 1,
    },
  });
  vi.spyOn(chatApi, "listTasks").mockResolvedValue({
    ok: true,
    data: [
      {
        id: "my-task",
        status: "completed",
        agent_id: "agent-1",
        conversation_id: null,
        query: "My completed task",
        created_at: "2026-12-04T10:00:00Z",
      },
    ],
  });
});

describe("regression TC-AUTH-013 task queue access", () => {
  it.each(["user", "manager", "admin"])(
    "lets a %s create a task and open the tasks returned by the API",
    async (currentRole) => {
      role = currentRole;
      render(<TasksPage />);

      expect(
        screen.getByRole("heading", {
          name: currentRole === "user" ? "My Tasks" : "Task Queue",
        }),
      ).toBeInTheDocument();
      expect(
        await screen.findByRole("link", { name: /new task/i }),
      ).toHaveAttribute("href", "/tasks/new");
      const task = await screen.findByRole("link", {
        name: /my completed task/i,
      });
      expect(task).toHaveAttribute("href", "/tasks/my-task");
    },
  );
});
