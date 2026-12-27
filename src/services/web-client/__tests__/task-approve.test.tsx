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
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MantineProvider } from "@mantine/core";
import { NotificationProvider } from "@/contexts/notification-context";
import TaskDetailPage from "@/app/(protected)/tasks/[id]/page";
import { chatApi, type TaskDetails } from "@/lib/chat/api";
import { agentApi } from "@/lib/agents/api";

let mockRole = "manager";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "task-100" }),
}));

vi.mock("@/components/auth/auth-provider", () => ({
  useAuth: () => ({
    user: { id: 2, username: "boss", role: mockRole, is_active: true },
  }),
}));

const task = (overrides: Partial<TaskDetails> = {}): TaskDetails => ({
  task_id: "task-100",
  conversation_id: 1,
  agent_id: "agent-1",
  query: "Summarise the Q4 2025 financial report",
  status: "completed",
  created_at: "2026-10-17T01:00:00Z",
  completed_at: "2026-10-17T01:02:00Z",
  result: "Revenue was $4.2M.",
  approved_by: null,
  approved_at: null,
  ...overrides,
});

const renderPage = () =>
  render(
    <MantineProvider>
      <NotificationProvider>
        <TaskDetailPage />
      </NotificationProvider>
    </MantineProvider>,
  );

// Issue #142: managers and admins sign off a completed task's answer.
describe("Approving a task's answer", () => {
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

  beforeEach(() => {
    mockRole = "manager";
    vi.spyOn(agentApi, "getAgents").mockResolvedValue({ ok: true, data: [] });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it.each(["manager", "admin"])(
    "a %s approves a completed task",
    async (role) => {
      mockRole = role;
      vi.spyOn(chatApi, "getTask").mockResolvedValue({
        ok: true,
        data: task(),
      });
      const approve = vi.spyOn(chatApi, "approveTask").mockResolvedValue({
        ok: true,
        data: {
          task_id: "task-100",
          approved_by: "boss",
          approved_at: "2026-10-17T02:00:00Z",
          message: "Task approved.",
        },
      });
      const user = userEvent.setup();
      renderPage();

      await user.click(
        await screen.findByRole("button", { name: "Approve answer" }),
      );

      expect(approve).toHaveBeenCalledWith("task-100");
      expect(await screen.findByText("Approved by boss")).toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Approve answer" }),
      ).not.toBeInTheDocument();
    },
  );

  it("offers no approval to the user role", async () => {
    mockRole = "user";
    vi.spyOn(chatApi, "getTask").mockResolvedValue({ ok: true, data: task() });
    renderPage();

    await screen.findByRole("heading", { name: /Summarise the Q4 2025/ });
    expect(
      screen.queryByRole("button", { name: "Approve answer" }),
    ).not.toBeInTheDocument();
  });

  it("offers no approval before the task is completed", async () => {
    vi.spyOn(chatApi, "getTask").mockResolvedValue({
      ok: true,
      data: task({ status: "running" }),
    });
    renderPage();

    await screen.findByRole("heading", { name: /Summarise the Q4 2025/ });
    expect(
      screen.queryByRole("button", { name: "Approve answer" }),
    ).not.toBeInTheDocument();
  });

  it("shows who approved an approved task, to everyone", async () => {
    mockRole = "user";
    vi.spyOn(chatApi, "getTask").mockResolvedValue({
      ok: true,
      data: task({
        approved_by: "manager",
        approved_at: "2026-10-17T02:00:00Z",
      }),
    });
    renderPage();

    expect(await screen.findByText("Approved by manager")).toBeInTheDocument();
  });

  it("keeps the button and says so when the approval fails", async () => {
    vi.spyOn(chatApi, "getTask").mockResolvedValue({ ok: true, data: task() });
    vi.spyOn(chatApi, "approveTask").mockResolvedValue({
      ok: false,
      error: "Only a completed task can be approved",
    });
    const user = userEvent.setup();
    renderPage();

    await user.click(
      await screen.findByRole("button", { name: "Approve answer" }),
    );

    expect(
      await screen.findByText("Only a completed task can be approved"),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Approve answer" }),
      ).not.toBeDisabled(),
    );
  });
});
