import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { registerDemoDataset, registerDemoProvider, resetDemoRegistryForTests } from "@/lib/demo/registry";
import { placeholderDataset } from "@/lib/demo/placeholder/dataset";
import {
  placeholderLogs,
  placeholderMetrics,
  placeholderSearch,
  placeholderTraces,
} from "@/lib/demo/placeholder/providers";
import { defaultQuestionMatcher } from "@/lib/demo/engine/matcher";
import { defaultUploadAnalyzer } from "@/lib/demo/engine/analyzer";
import { datasetFingerprint, getState, resetState } from "@/lib/demo/engine/state";
import { handleMas, handleRouteHandler } from "@/lib/demo/engine/backend";
import { switchPersona } from "@/lib/demo/engine/session";

function register() {
  resetDemoRegistryForTests();
  registerDemoDataset((now) => placeholderDataset(now));
  registerDemoProvider("logs", placeholderLogs);
  registerDemoProvider("metrics", placeholderMetrics);
  registerDemoProvider("traces", placeholderTraces);
  registerDemoProvider("search", placeholderSearch);
  registerDemoProvider("uploadAnalyzer", defaultUploadAnalyzer);
  registerDemoProvider("questionMatcher", defaultQuestionMatcher);
}

const mas = (method: string, path: string, body?: unknown) =>
  handleMas({ method, path: path.split("?")[0], query: new URLSearchParams(path.split("?")[1] ?? ""), body });

describe("demo question matcher", () => {
  beforeEach(register);

  it("maps free text to the closest prepared question", () => {
    const scenarios = placeholderDataset(0).scenarios;
    expect(defaultQuestionMatcher.match("how much revenue in Q4 2025?", scenarios)?.atpRef).toBe("F18");
    expect(defaultQuestionMatcher.match("Compare the Q4 spend with the expense policy", scenarios)?.atpRef).toBe("F19");
  });

  it("returns null for unrelated text so the demo-only note answers", () => {
    expect(defaultQuestionMatcher.match("tell me a joke about cats", placeholderDataset(0).scenarios)).toBeNull();
  });
});

describe("demo upload analyzer", () => {
  it("categorises a text file from its own words", () => {
    const result = defaultUploadAnalyzer.analyze(
      { name: "note.md", size: 10, text: "Password rotation and MFA for every laptop; report an incident to security." },
      { actions: [], documents: [], agents: [], tasks: [], now: 0 }
    );
    expect(result.category).toBe("IT");
  });
});

describe("demo fake backend", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    localStorage.clear();
    register();
    resetState();
  });
  afterEach(() => vi.useRealTimers());

  it("opens logged in as the user persona", () => {
    const me = mas("GET", "/users/me");
    expect(me.status).toBe(200);
    expect(me.body).toMatchObject({ username: "horus.user", role: "user" });
  });

  it("enforces the admin role like the real services", () => {
    expect(mas("GET", "/users/users_list").status).toBe(403);
    expect(handleRouteHandler({ method: "GET", path: "/api/logs", query: new URLSearchParams(), body: undefined }).status).toBe(403);
    switchPersona("admin");
    expect(mas("GET", "/users/users_list").status).toBe(200);
    expect(handleRouteHandler({ method: "GET", path: "/api/logs", query: new URLSearchParams(), body: undefined }).status).toBe(200);
  });

  it("plays a prepared question to a completed task with sources and logs it", () => {
    const created = mas("POST", "/tasks/new_task", {
      demand: "What was our Q4 2025 revenue?",
      conversation_id: "1",
      skills_required: [],
    });
    expect(created.status).toBe(200);
    const taskId = (created.body as { task_id: string }).task_id;
    expect(mas("GET", `/tasks/${taskId}`).body).toMatchObject({ status: "queued" });

    vi.advanceTimersByTime(60_000);

    const task = mas("GET", `/tasks/${taskId}`).body as { status: string; sources: unknown[]; result: string };
    expect(task.status).toBe("completed");
    expect(task.result).toContain("$4.2M");
    expect(task.sources).toHaveLength(1);

    const events = mas("GET", `/tasks/${taskId}/events?since=0`).body as { events: { seq: number; type: string }[] };
    expect(events.events.at(-1)?.type).toBe("result");
    expect(events.events.map((e) => e.seq)).toEqual(events.events.map((_, i) => i + 1));

    const kinds = getState().actions.filter((a) => "taskId" in a && a.taskId === taskId).map((a) => a.kind);
    expect(kinds).toEqual(expect.arrayContaining(["question.asked", "task.routed", "retrieval.done", "tokens.used", "task.finished"]));
  });
});

describe("demo dataset fingerprint", () => {
  beforeEach(register);
  afterEach(() => vi.useRealTimers());

  it("does not change with the clock, so a reload keeps the tester's state", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-23T09:00:00Z"));
    const first = datasetFingerprint();
    vi.setSystemTime(new Date("2026-11-24T17:30:00Z"));
    expect(datasetFingerprint()).toBe(first);
  });
});
