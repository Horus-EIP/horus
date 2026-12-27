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
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MantineProvider } from "@mantine/core";
import { ModalsProvider } from "@mantine/modals";
import { NotificationProvider } from "@/contexts/notification-context";
import TaskDetailPage from "@/app/(protected)/tasks/[id]/page";
import TaskQueuePage from "@/app/(protected)/tasks/page";
import { chatApi } from "@/lib/chat/api";
import { agentApi } from "@/lib/agents/api";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "task-100" }),
  usePathname: () => "/tasks",
}));

vi.mock("@/components/auth/auth-provider", () => ({
  useAuth: () => ({
    user: { id: 1, username: "boss", role: "admin", is_active: true },
  }),
}));

const QUERY = "Summarise the security policy";

const renderWithModals = (page: React.ReactNode) =>
  render(
    <MantineProvider>
      <ModalsProvider>
        <NotificationProvider>{page}</NotificationProvider>
      </ModalsProvider>
    </MantineProvider>,
  );

// Issue #155: "Cancel task" cancelled at once. It now asks first, like
// deleting a user or an agent, and nothing happens until it is confirmed.
describe("Cancelling a task asks first", () => {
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
    vi.spyOn(agentApi, "getAgents").mockResolvedValue({ ok: true, data: [] });
    vi.spyOn(chatApi, "getTask").mockResolvedValue({
      ok: true,
      data: {
        task_id: "task-100",
        conversation_id: 1,
        agent_id: "agent-1",
        query: QUERY,
        status: "running",
        created_at: "2026-10-17T01:00:00Z",
      },
    });
    vi.spyOn(chatApi, "getTaskQueueStats").mockResolvedValue({
      ok: true,
      data: {
        pending: 0,
        running: 1,
        completed: 0,
        failed: 0,
        cancelled: 0,
        total: 1,
      },
    });
    vi.spyOn(chatApi, "listTasks").mockResolvedValue({
      ok: true,
      data: [
        {
          id: "task-100",
          status: "running",
          agent_id: "agent-1",
          conversation_id: 1,
          query: QUERY,
          created_at: "2026-10-17T01:00:00Z",
        },
      ],
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("task view: nothing is cancelled until the dialog is confirmed", async () => {
    const cancelTask = vi
      .spyOn(chatApi, "cancelTask")
      .mockResolvedValue({ ok: true });
    const user = userEvent.setup();
    renderWithModals(<TaskDetailPage />);

    await user.click(
      await screen.findByRole("button", { name: "Cancel task" }),
    );

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent(QUERY);
    expect(cancelTask).not.toHaveBeenCalled();

    await user.click(
      within(dialog).getByRole("button", { name: "Cancel Task" }),
    );

    await waitFor(() =>
      expect(cancelTask).toHaveBeenCalledWith(
        "task-100",
        "Cancelled from task view",
      ),
    );
  });

  it("task view: keeping the task cancels nothing", async () => {
    const cancelTask = vi
      .spyOn(chatApi, "cancelTask")
      .mockResolvedValue({ ok: true });
    const user = userEvent.setup();
    renderWithModals(<TaskDetailPage />);

    await user.click(
      await screen.findByRole("button", { name: "Cancel task" }),
    );
    await user.click(await screen.findByRole("button", { name: "Keep Task" }));

    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
    );
    expect(cancelTask).not.toHaveBeenCalled();
  });

  it("task queue: nothing is cancelled until the dialog is confirmed", async () => {
    const cancelTask = vi
      .spyOn(chatApi, "cancelTask")
      .mockResolvedValue({ ok: true });
    const user = userEvent.setup();
    renderWithModals(<TaskQueuePage />);

    await user.click(await screen.findByRole("button", { name: "Cancel" }));

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent(QUERY);
    expect(cancelTask).not.toHaveBeenCalled();

    await user.click(
      within(dialog).getByRole("button", { name: "Cancel Task" }),
    );

    await waitFor(() =>
      expect(cancelTask).toHaveBeenCalledWith(
        "task-100",
        "Cancelled from task queue",
      ),
    );
  });
});
