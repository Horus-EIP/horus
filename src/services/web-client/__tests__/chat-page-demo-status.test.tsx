import React from "react";
import { vi, describe, it, expect, beforeAll, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MantineProvider } from "@mantine/core";
import ChatPage from "@/app/(protected)/chat/page";
import { installMockWebSocket } from "./support/mock-web-socket";

const { flag, chatApiMock, agentApiMock } = vi.hoisted(() => ({
  flag: { demo: false },
  chatApiMock: {
    getConversations: vi.fn(),
    getHistory: vi.fn(),
    getRunningTasksForConversation: vi.fn(),
    getTask: vi.fn(),
    getTaskEvents: vi.fn(),
    createTask: vi.fn(),
    cancelTask: vi.fn(),
    createConversation: vi.fn(),
    deleteConversation: vi.fn(),
  },
  agentApiMock: { getAgents: vi.fn() },
}));

vi.mock("@/lib/demo/flag", () => ({
  get IS_DEMO() {
    return flag.demo;
  },
  DEMO_LABEL: "Demo / Simulated",
}));

vi.mock("next/dynamic", () => ({ default: () => () => null }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => ({ get: () => null }),
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

vi.mock("@/contexts/notification-context", () => ({
  useNotification: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() }),
}));

vi.mock("@/components/auth/auth-provider", () => ({
  useAuth: () => ({ user: { username: "alice", role: "user" } }),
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
  window.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  window.HTMLElement.prototype.scrollIntoView = () => {};
});

beforeEach(() => {
  installMockWebSocket();
  localStorage.setItem("auth_token", "token");
  chatApiMock.getConversations.mockResolvedValue({ ok: true, data: [] });
  agentApiMock.getAgents.mockResolvedValue({ ok: true, data: [] });
});

function renderChat() {
  return render(
    <MantineProvider>
      <ChatPage />
    </MantineProvider>
  );
}

describe("chat header with no conversation selected", () => {
  it("shows a neutral status in the demo, not Disconnected", async () => {
    flag.demo = true;
    renderChat();
    await waitFor(() => expect(screen.getByTestId("chat-status-neutral")).toBeTruthy());
    expect(screen.getByText("Select or start a conversation")).toBeTruthy();
    expect(screen.queryByText("Disconnected")).toBeNull();
  });

  it("keeps the real app's socket status when the demo flag is off", async () => {
    flag.demo = false;
    renderChat();
    await waitFor(() => expect(screen.getByText("Disconnected")).toBeTruthy());
    expect(screen.queryByTestId("chat-status-neutral")).toBeNull();
  });
});
