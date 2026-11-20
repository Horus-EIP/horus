import React from "react";
import { vi, describe, it, expect, beforeAll } from "vitest";
import { render, screen } from "@testing-library/react";
import { MantineProvider } from "@mantine/core";
import TaskDetailPage from "@/app/(protected)/tasks/[id]/page";

const { chatApiMock, agentApiMock } = vi.hoisted(() => ({
  chatApiMock: { getTask: vi.fn(), cancelTask: vi.fn() },
  agentApiMock: { getAgents: vi.fn() },
}));

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "task-1" }),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/tasks/task-1",
}));

vi.mock("@/contexts/notification-context", () => ({
  useNotification: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() }),
}));

vi.mock("@/lib/chat/api", () => ({ chatApi: chatApiMock }));
vi.mock("@/lib/agents/api", () => ({ agentApi: agentApiMock }));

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

describe("task page result", () => {
  it("renders the agent's Markdown like the chat, not as raw text", async () => {
    chatApiMock.getTask.mockResolvedValue({
      ok: true,
      data: {
        task_id: "task-1",
        query: "What was Q4 revenue?",
        status: "completed",
        agent_id: "finance",
        created_at: "2026-11-20T09:00:00Z",
        completed_at: "2026-11-20T09:00:05Z",
        result: "**Q4 2025 revenue was $4.2M**, up 12%.\n\n- Advisory Services\n- Asset Management",
        sources: [],
      },
    });
    agentApiMock.getAgents.mockResolvedValue({ ok: true, data: [] });

    const { container } = render(
      <MantineProvider>
        <TaskDetailPage />
      </MantineProvider>
    );

    const bold = await screen.findByText("Q4 2025 revenue was $4.2M");
    expect(bold.tagName).toBe("STRONG");
    expect(screen.getByText("Advisory Services").tagName).toBe("LI");
    expect(container.textContent).not.toContain("**");
  });
});
