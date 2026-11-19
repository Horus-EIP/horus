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
import { DEMO_STATE_KEY, DEMO_STATE_REV_KEY, datasetFingerprint, forgetInMemoryStateForTests, getState, resetState } from "@/lib/demo/engine/state";
import { handleKnowledgeStore, handleMas, handleRouteHandler, storeUploadedFiles } from "@/lib/demo/engine/backend";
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

describe("demo pre-loaded documents and F12 uploads", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    localStorage.clear();
    register();
    resetState();
  });
  afterEach(() => vi.useRealTimers());

  const ks = (method: string, path: string, body?: unknown) =>
    handleKnowledgeStore({ method, path, query: new URLSearchParams(), body });
  const titles = () => getState().documents.map((d) => d.title).sort();
  const play = (demand: string) => {
    const id = (mas("POST", "/tasks/new_task", { demand, conversation_id: "1", skills_required: [] }).body as { task_id: string }).task_id;
    vi.advanceTimersByTime(60_000);
    return mas("GET", `/tasks/${id}`).body as { result: string; sources: { title: string }[] };
  };

  it("opens with 3 of the 5 ATP documents", () => {
    expect(titles()).toEqual(["1_Q4_2025_Financial_Report.md", "3_Compliance_Guidelines.md", "4_Expense_Policy.md"]);
  });

  it("hints at the upload before the source exists, plays the full answer after", async () => {
    const before = play("How fast must a security incident be reported?");
    expect(before.result).toContain("Upload **5_IT_Security_Policy.md**");
    expect(before.sources).toHaveLength(0);

    const partial = play("How quickly must we report a personal data breach?");
    expect(partial.result).toContain("72 hours");
    expect(partial.result).toContain("Upload **5_IT_Security_Policy.md**");
    expect(partial.sources.map((s) => s.title)).toEqual(["3_Compliance_Guidelines.md"]);

    vi.useRealTimers();
    const uploaded = await storeUploadedFiles([
      new File(["# IT Security Policy\nIncident reporting within 1 hour."], "5_IT_Security_Policy.md"),
      new File(["# Employee Handbook\nHybrid work, 3 days in office."], "2_Employee_Handbook.md"),
    ]);
    vi.useFakeTimers();
    expect(uploaded.map((u) => u.doc_id)).toEqual(["doc-5", "doc-2"]);
    const it5 = getState().documents.find((d) => d.id === "doc-5");
    expect(it5?.category).toBe("IT");

    const after = play("How fast must a security incident be reported?");
    expect(after.result).not.toContain("Upload **");
    expect(after.sources.map((s) => s.title)).toEqual(["5_IT_Security_Policy.md"]);
  });

  it("finds an uploaded file in search and forgets it once deleted (F15)", async () => {
    vi.useRealTimers();
    await storeUploadedFiles([new File(["# IT Security Policy\nYubiKey hardware tokens for admins."], "5_IT_Security_Policy.md")]);
    const search = () =>
      (ks("POST", "/smart-search", { query: "YubiKey", n_results: 10 }).body as { results: { ids: string[] } }).results.ids;
    expect(search()).toEqual(["doc-5"]);
    expect(ks("DELETE", "/doc-5").status).toBe(200);
    expect(search()).toEqual([]);
    expect(titles()).toHaveLength(3);
  });

  it("returns to the 3 pre-loaded documents on reset", async () => {
    vi.useRealTimers();
    await storeUploadedFiles([new File(["x"], "2_Employee_Handbook.md")]);
    expect(titles()).toHaveLength(4);
    resetState();
    expect(titles()).toHaveLength(3);
  });
});

describe("demo playback fixes", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    localStorage.clear();
    register();
  });
  afterEach(() => vi.useRealTimers());

  const playTask = (demand: string) => {
    const id = (mas("POST", "/tasks/new_task", { demand, conversation_id: "1", skills_required: [] }).body as { task_id: string }).task_id;
    vi.advanceTimersByTime(60_000);
    return { id, task: mas("GET", `/tasks/${id}`).body as { result: string; sources: { doc_id: string }[] } };
  };

  it("reports the tokens once per question, even when the scenario scripts its own reasoning.done", () => {
    registerDemoDataset((now) => ({
      scenarios: placeholderDataset(now).scenarios.map((s) => ({
        ...s,
        steps: [...s.steps, { stepType: "reasoning.done" as const, title: "Answer ready", delayMs: 900, metadata: { prompt_tokens: 1, generated_tokens: 1 } }],
      })),
    }));
    resetState();
    const { id } = playTask("What was our Q4 2025 revenue?");
    const reports = getState().actions.filter((a) => a.kind === "tokens.used" && a.taskId === id);
    expect(reports).toHaveLength(1);
    expect(reports[0]).toMatchObject({ prompt: 1184, generated: 142 });
    const done = (getState().events[id] ?? []).filter((e) => e.data.step_type === "reasoning.done");
    expect(done).toHaveLength(1);
    expect(done[0].data.title).toBe("Answer ready");
  });

  it("plays the partial answer only for the subset it was written from", async () => {
    resetState();
    const breach = "How quickly must we report a personal data breach?";
    // Pre-loaded compliance guidelines only: the compliance part plays, with its source.
    let { task } = playTask(breach);
    expect(task.result).toContain("72 hours");
    expect(task.sources.map((s) => s.doc_id)).toEqual(["doc-3"]);

    // Compliance guidelines deleted, IT policy uploaded: no compliance text, no wrong source, only the hint.
    vi.useRealTimers();
    await storeUploadedFiles([new File(["# IT Security Policy"], "5_IT_Security_Policy.md")]);
    vi.useFakeTimers();
    handleKnowledgeStore({ method: "DELETE", path: "/doc-3", query: new URLSearchParams(), body: undefined });
    ({ task } = playTask(breach));
    expect(task.result).toContain("Upload **3_Compliance_Guidelines.md**");
    expect(task.result).not.toContain("72 hours");
    expect(task.sources).toEqual([]);
  });
});

describe("demo state shared by two tabs (M1)", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    localStorage.clear();
    register();
    forgetInMemoryStateForTests();
    resetState();
  });
  afterEach(() => vi.useRealTimers());

  /** What tab B does: read the stored state, change it, save it with its own revision. */
  function otherTabWrites(change: (s: ReturnType<typeof getState>) => void) {
    const stored = JSON.parse(localStorage.getItem(DEMO_STATE_KEY) ?? "null");
    change(stored);
    localStorage.setItem(DEMO_STATE_KEY, JSON.stringify(stored));
    localStorage.setItem(DEMO_STATE_REV_KEY, `tab-b-${Math.random()}`);
  }

  it("keeps a task created in another tab when this tab saves afterwards", () => {
    getState(); // tab A has its in-memory copy
    otherTabWrites((s) => {
      s.tasks.unshift({ ...s.tasks[0], id: "demo-task-150", query: "made in tab B" });
    });
    // Tab A then changes something (a new conversation) and saves.
    mas("POST", "/conversations/create-conversation", { name: "made in tab A" });
    const saved = JSON.parse(localStorage.getItem(DEMO_STATE_KEY) ?? "null") as ReturnType<typeof getState>;
    expect(saved.tasks.map((t) => t.id)).toContain("demo-task-150");
    expect(saved.conversations.map((c) => c.name)).toContain("made in tab A");
  });

  it("shows another tab's upload on the next read, without a save", () => {
    getState();
    otherTabWrites((s) => {
      s.documents.push({ ...s.documents[0], id: "doc-5", title: "5_IT_Security_Policy.md", category: "IT" });
    });
    const listed = handleKnowledgeStore({ method: "GET", path: "/file", query: new URLSearchParams(), body: undefined }).body as {
      documents: { title: string }[];
    };
    expect(listed.documents.map((d) => d.title)).toContain("5_IT_Security_Policy.md");
  });
});
