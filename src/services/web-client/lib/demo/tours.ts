/**
 * Guided scenarios (part 6): one tour per role, then free exploration.
 * A step points at an element of the real UI:
 *   - a CSS selector, e.g. `nav button[aria-label="Chat"]`, or
 *   - `text=<label>` for the first button or link whose text is that label.
 * Missing targets are not an error: the bubble then shows in the middle.
 */
import type { DemoRole } from "@/lib/demo/types";

export interface TourStep {
  /** App path to open first (the router adds any base path). */
  route?: string;
  target?: string;
  title: string;
  body: string;
  /** Extra button in the bubble: download the test files to upload (no network, built in the browser). */
  action?: "download-test-files";
}

export interface Tour {
  id: DemoRole;
  number: number;
  label: string;
  steps: TourStep[];
}

const FREE_EXPLORATION: TourStep = {
  title: "Free exploration",
  body:
    "That is the scenario. Explore freely: every page works, nothing leaves your browser. " +
    "Switch role or start another scenario in the demo bar, and use Reset demo to start again.",
};

export const TOURS: Tour[] = [
  {
    id: "user",
    number: 1,
    label: "User",
    steps: [
      {
        route: "/dashboard",
        target: '[data-testid="demo-bar"]',
        title: "Scenario 1: a standard user",
        body:
          "You are horus.user. Everything here is a demo: no backend and no AI model run, the data and answers are " +
          "scripted from the test corpus (5 FinCorp documents) and marked Demo / Simulated.",
      },
      {
        route: "/dashboard",
        target: 'nav button[aria-label="Dashboard"]',
        title: "Dashboard",
        body: "The agents registered in Horus, their skills and status, and the live activity graph (ATP F9, F31).",
      },
      {
        route: "/knowledge-store",
        target: "text=Add files",
        title: "Upload a document",
        body:
          "Three test documents are already stored; two are left for you to upload (ATP F12). Get them with the " +
          "button below, then Add files: they stay in your browser, get a category and a summary, and appear in " +
          "the list. Questions that cite them work fully once they are uploaded.",
        action: "download-test-files",
      },
      {
        route: "/knowledge-store",
        target: 'input[placeholder="Search documents..."]',
        title: "Search the documents",
        body: "Type Q4 revenue, then pick the Finance category in the filter (ATP F13, F14).",
      },
      {
        route: "/chat?conversation=1",
        target: '[data-testid="demo-questions"]',
        title: "Ask a question",
        body:
          "Click a prepared question, for example F18. It is typed for you and sent; watch the agent being picked, " +
          "the documents searched, the token count, then the answer with its sources. Free text works too.",
      },
      {
        route: "/tasks/demo-task-001",
        title: "Your question as a task",
        body:
          "Every question becomes a task: this page shows its agent, timings, sources and result (ATP F29). " +
          "The task queue (Tasks menu) is for managers and admins, so a user sees a permission message there.",
      },
      FREE_EXPLORATION,
    ],
  },
  {
    id: "manager",
    number: 2,
    label: "Manager",
    steps: [
      {
        route: "/dashboard",
        target: '[data-testid="demo-bar"]',
        title: "Scenario 2: a manager",
        body:
          "You are now horus.manager. A manager sees more than a user: every conversation and task, and can stop " +
          "or remove them. The admin pages stay hidden.",
      },
      {
        route: "/tasks",
        target: "text=New task",
        title: "Create a task",
        body:
          "Create a task without a chat (ATP F25): demand Summarise the Q4 financial report, skills financial_analysis " +
          "and document_qa. The router sends it to the matching agent (F26) and the result arrives without a refresh (F27).",
      },
      {
        route: "/tasks",
        target: 'nav button[aria-label="Tasks"]',
        title: "The task queue",
        body: "The tiles count pending, running, completed, failed and cancelled tasks; a manager can cancel a running task.",
      },
      {
        route: "/chat",
        target: 'nav button[aria-label="Chat"]',
        title: "Moderate conversations",
        body:
          "Managers see the conversations of every user and can delete one they do not own (ATP F24). " +
          "Try the compare question F19 here: it needs two documents.",
      },
      FREE_EXPLORATION,
    ],
  },
  {
    id: "admin",
    number: 3,
    label: "Admin",
    steps: [
      {
        route: "/admin/users",
        target: 'nav button[aria-label="Admin"]',
        title: "Scenario 3: an administrator",
        body: "You are now horus.admin. The admin section appears in the menu: users, roles, agents, licence and monitoring.",
      },
      {
        route: "/admin/users",
        target: "text=Create User",
        title: "Users and roles",
        body: "Create accounts and change a role; the change applies at once (ATP F4). Self-registration always gives the user role.",
      },
      {
        route: "/admin/agents",
        target: "text=Register Agent",
        title: "Agent registry",
        body: "Register an agent such as FinCorp-Analyst; its API key is shown once (simulated here, ATP F8, F10, F11).",
      },
      {
        route: "/admin/logs",
        target: 'nav button[aria-label="Logs"]',
        title: "Logs",
        body: "Simulated logs of what you did in this demo: questions, routing, searches, uploads (ATP F33). Filter by service.",
      },
      {
        route: "/admin/metrics",
        target: 'nav button[aria-label="Metrics"]',
        title: "Metrics",
        body: "Latency, routing and token panels, simulated from the questions you played (ATP F34).",
      },
      {
        route: "/admin/traces",
        target: 'nav button[aria-label="Traces"]',
        title: "Traces",
        body: "Open a trace to follow one question across MAS, the knowledge store and the agent (ATP F35).",
      },
      FREE_EXPLORATION,
    ],
  },
];

export function tourById(id: string | null | undefined): Tour | undefined {
  return TOURS.find((t) => t.id === id);
}
