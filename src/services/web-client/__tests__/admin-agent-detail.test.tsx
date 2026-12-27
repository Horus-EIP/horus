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
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MantineProvider } from "@mantine/core";
import { NotificationProvider } from "@/contexts/notification-context";
import AdminAgentsPage from "@/app/(protected)/admin/agents/page";
import { agentApi, type Agent } from "@/lib/agents/api";

let mockRole = "admin";

vi.mock("@/components/auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: 1, username: "boss", role: mockRole } }),
}));

const supportAgent: Agent = {
  id: "agent-7f3c",
  name: "support-agent",
  skills: ["support", "faq_lookup"],
  description: "Answers customer questions",
  status: "active",
  last_heartbeat: new Date().toISOString(),
  created_at: "2026-10-17T01:00:00Z",
};

const offlineAgent: Agent = {
  id: "agent-0b21",
  name: "billing-agent",
  skills: [],
  description: "",
  status: "inactive",
  last_heartbeat: "",
  created_at: "2026-10-18T01:00:00Z",
};

const renderPage = () =>
  render(
    <MantineProvider>
      <NotificationProvider>
        <AdminAgentsPage />
      </NotificationProvider>
    </MantineProvider>,
  );

const details = async () => within(await screen.findByRole("dialog"));

// Issue #141: clicking an agent in /admin/agents opened nothing.
describe("Agent detail view", () => {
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
    mockRole = "admin";
    vi.spyOn(agentApi, "getAgents").mockResolvedValue({
      ok: true,
      data: [supportAgent, offlineAgent],
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("opens with id, name, description, skills, status and last heartbeat when the name is clicked", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(
      await screen.findByRole("button", {
        name: "View details of support-agent",
      }),
    );

    const panel = await details();
    expect(panel.getByText("agent-7f3c")).toBeInTheDocument();
    expect(panel.getAllByText("support-agent").length).toBeGreaterThan(0);
    expect(panel.getByText("Answers customer questions")).toBeInTheDocument();
    const skills = panel.getByRole("list", { name: "Skills" });
    expect(
      within(skills)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["support", "faq_lookup"]);
    expect(panel.getByText("Online")).toBeInTheDocument();
    expect(panel.getByText("Last heartbeat")).toBeInTheDocument();
    expect(panel.getByText("Just now")).toBeInTheDocument();
  });

  it("opens when another cell of the row is clicked", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByText("Answers customer questions"));

    expect((await details()).getByText("agent-7f3c")).toBeInTheDocument();
  });

  it("shows an offline agent that never sent a heartbeat", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(
      await screen.findByRole("button", {
        name: "View details of billing-agent",
      }),
    );

    const panel = await details();
    expect(panel.getByText("agent-0b21")).toBeInTheDocument();
    expect(panel.getByText("Offline")).toBeInTheDocument();
    expect(panel.getByText("Never")).toBeInTheDocument();
  });

  it("does not open from the row's action buttons", async () => {
    const user = userEvent.setup();
    renderPage();

    const deleteButtons = await screen.findAllByRole("button", {
      name: "Delete agent",
    });
    await user.click(deleteButtons[0]);

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/permanently/)).toBeInTheDocument();
    expect(within(dialog).queryByText("agent-7f3c")).not.toBeInTheDocument();
  });

  it("is open to managers, who cannot manage agents", async () => {
    mockRole = "manager";
    const user = userEvent.setup();
    renderPage();

    await user.click(
      await screen.findByRole("button", {
        name: "View details of support-agent",
      }),
    );

    expect((await details()).getByText("agent-7f3c")).toBeInTheDocument();
  });
});
