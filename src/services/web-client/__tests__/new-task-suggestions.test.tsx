import React from "react";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MantineProvider } from "@mantine/core";
import { afterEach, beforeAll, expect, it, vi } from "vitest";
import NewTaskPage from "@/app/(protected)/tasks/new/page";
import { NotificationProvider } from "@/contexts/notification-context";
import { agentApi } from "@/lib/agents/api";
import { chatApi } from "@/lib/chat/api";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ back: vi.fn(), push: vi.fn() }),
}));

vi.mock("@/components/tasks/file-attachments", () => ({
  FileAttachments: () => null,
}));

beforeAll(() => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: (query: string) => ({
      matches: false,
      media: query,
      addEventListener: () => {},
      removeEventListener: () => {},
    }),
  });
  class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  window.ResizeObserver = ResizeObserverStub;
});

afterEach(() => vi.restoreAllMocks());

it("ignores an in-flight suggestion after the demand becomes too short", async () => {
  vi.spyOn(agentApi, "getAgents").mockResolvedValue({ ok: true, data: [] });
  let resolve!: (
    value: Awaited<ReturnType<typeof chatApi.suggestSkills>>,
  ) => void;
  const suggest = vi.spyOn(chatApi, "suggestSkills").mockImplementation(
    () =>
      new Promise((done) => {
        resolve = done;
      }),
  );
  render(
    <MantineProvider env="test">
      <NotificationProvider>
        <NewTaskPage />
      </NotificationProvider>
    </MantineProvider>,
  );

  const demand = await screen.findByPlaceholderText(
    "Summarise the Q4 financial risks...",
  );
  fireEvent.click(screen.getByRole("switch", { name: /Auto-detect skills/ }));
  fireEvent.change(demand, { target: { value: "A sufficiently long demand" } });
  await waitFor(() => expect(suggest).toHaveBeenCalledOnce());
  fireEvent.change(demand, { target: { value: "short" } });
  await act(async () => {
    resolve({
      ok: true,
      data: [
        {
          skill: "obsolete_skill",
          score: 0.9,
          agent_id: "1",
          agent_name: "Agent",
        },
      ],
    });
  });
  expect(screen.queryByText("obsolete skill")).not.toBeInTheDocument();
});
