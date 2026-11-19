import { describe, expect, it } from "vitest";
import type { DemoAction, DemoContext, DemoDocument } from "@/lib/demo/types";
import { METRIC_PANELS } from "@/lib/metrics/panels";
import { TRACED_SERVICES } from "@/lib/traces/services";
import { allAtpDocuments } from "@/lib/demo/atp/documents";
import { atpDataset } from "@/lib/demo/atp/dataset";
import { logsProvider } from "@/lib/demo/providers/logs";
import { metricsProvider, UNKNOWN_QUERY_SERIES } from "@/lib/demo/providers/metrics";
import { searchProvider } from "@/lib/demo/providers/search";
import { tracesProvider } from "@/lib/demo/providers/traces";

const NOW = Date.parse("2026-11-19T12:00:00.000Z");
const MIN = 60_000;
const iso = (ms: number) => new Date(ms).toISOString();
const ALL_DOCS = allAtpDocuments();
const AGENTS = atpDataset(NOW).agents!;

function ctx(actions: DemoAction[] = [], documents: readonly DemoDocument[] = ALL_DOCS, now = NOW): DemoContext {
  return { actions, documents, agents: AGENTS, tasks: [], now };
}

/** The actions the engine logs for one played question, `ago` ms before NOW. */
function playedQuestion(
  taskId: string,
  ago: number,
  opts: { question?: string; hits?: number; status?: "completed" | "failed" | "cancelled"; method?: "llm" | "skill_match" | "direct" } = {}
): DemoAction[] {
  const t0 = NOW - ago;
  const actor = "horus.user";
  const agentName = "Finance-Analyst";
  const hits = opts.hits ?? 6;
  return [
    { kind: "question.asked", at: iso(t0), actor, taskId, conversationId: 1, question: opts.question ?? "What was our Q4 2025 revenue?", scenarioId: "f18-q4-revenue" },
    { kind: "task.routed", at: iso(t0 + 700), actor, taskId, agentName, skill: "quarterly_report_qa", method: opts.method ?? "skill_match", durationMs: 237 },
    { kind: "task.step", at: iso(t0 + 1300), actor, taskId, agentName, step: "retrieval.start", title: "Searching the knowledge store" },
    { kind: "retrieval.done", at: iso(t0 + 2200), actor, taskId, agentName, sources: [], hits, durationMs: 341 },
    { kind: "tokens.used", at: iso(t0 + 5200), actor, taskId, agentName, prompt: 1312, generated: 142 },
    { kind: "task.finished", at: iso(t0 + 5400), actor, taskId, agentName, status: opts.status ?? "completed", durationMs: 5400 },
  ];
}

const upload = (doc: DemoDocument, ago: number): DemoAction => ({
  kind: "document.uploaded",
  at: iso(NOW - ago),
  actor: "horus.user",
  documentId: doc.id,
  title: doc.title,
  category: doc.category,
  size: doc.size,
});

describe("search provider", () => {
  const search = (query: string, extra: object = {}, c = ctx()) => searchProvider.search({ query, ...extra }, c);

  it("ranks the matching document first and returns its id, snippet and metadata", () => {
    const hits = search("Q4 revenue");
    expect(hits[0].id).toBe("doc-1");
    expect(hits[0].content.toLowerCase()).toContain("revenue");
    expect(hits[0].metadata).toMatchObject({ title: "1_Q4_2025_Financial_Report.md", auto_category: "Finance" });
    const distances = hits.map((h) => h.distance as number);
    expect([...distances].sort((a, b) => a - b)).toEqual(distances);
  });

  it("applies the category filter exactly (F13: Finance only)", () => {
    const hits = search("policy", { categories: ["Finance"] });
    expect(hits.length).toBeGreaterThan(0);
    expect(hits.every((h) => h.metadata.auto_category === "Finance")).toBe(true);
    expect(search("password", { categories: ["Finance"] })).toEqual([]);
  });

  it("finds an uploaded document, and nothing once it is deleted (F12, F15)", () => {
    const without = ctx([], ALL_DOCS.filter((d) => d.id !== "doc-5"));
    expect(search("YubiKey", {}, without)).toEqual([]);
    expect(search("YubiKey", {}, ctx())[0].id).toBe("doc-5");
    expect(search("YubiKey", {}, ctx([], ALL_DOCS))[0].metadata.auto_category).toBe("IT");
  });

  it("indexes an unknown upload from its own text and honours n_results", () => {
    const custom: DemoDocument = {
      id: "doc-upload-1",
      title: "notes.txt",
      category: "general",
      document_type: "document",
      date: "2026-11-19",
      size: 40,
      summary: "Meeting notes",
      excerpt: "",
      content: "The zeppelin maintenance schedule is on Tuesday.",
      uploadedInBrowser: true,
    };
    const c = ctx([], [...ALL_DOCS, custom]);
    expect(search("zeppelin", {}, c)[0].id).toBe("doc-upload-1");
    expect(search("policy", { n_results: 1 }, c)).toHaveLength(1);
  });

  it("handles an empty query, a stop-word-only query and no hit", () => {
    expect(search("")).toEqual([]);
    expect(search("   ")).toEqual([]);
    expect(search("the of and")).toEqual([]);
    expect(search("xylophone")).toEqual([]);
    expect(searchProvider.search({ query: "revenue" }, ctx([], []))).toEqual([]);
  });

  it("filters by entity, entity type and confidence", () => {
    expect(search("policy", { entities: ["Priya Patel"] }).map((h) => h.id)).toContain("doc-5");
    expect(search("policy", { entities: ["Priya Patel"] }).every((h) => ["doc-5", "doc-3"].includes(h.id!))).toBe(true);
    expect(search("policy", { entity_type: "system" }).every((h) => h.id === "doc-5")).toBe(true);
    expect(search("policy", { min_confidence: 0.99 })).toEqual([]);
  });

  it("is deterministic", () => {
    expect(search("expense approval")).toEqual(search("expense approval"));
  });
});

describe("logs provider", () => {
  const played = [...playedQuestion("demo-task-004", 3 * MIN)];
  const lines = (c: DemoContext, params = {}) => logsProvider.query({ since: "1h", limit: 1000, ...params }, c);

  it("lists the services", () => {
    expect(logsProvider.services(ctx())).toEqual(expect.arrayContaining(["mas", "agent", "knowledge-store"]));
  });

  it("shows a baseline before any action", () => {
    const entries = lines(ctx());
    expect(entries.length).toBeGreaterThan(10);
    expect(new Set(entries.map((e) => e.service)).size).toBeGreaterThanOrEqual(3);
  });

  it("logs a played question in order across mas, agent, knowledge-store and vllm", () => {
    const c = ctx(played);
    const mine = lines(c, { search: "demo-task-004" }).reverse(); // oldest first
    const positions = [
      mine.findIndex((e) => e.service === "mas" && e.line.includes("New task received")),
      mine.findIndex((e) => e.service === "mas" && e.line.includes("Routing decision")),
      mine.findIndex((e) => e.service === "agent" && e.line.includes("Received task")),
      mine.findIndex((e) => e.service === "agent" && e.line.includes("Retrieval finished")),
      mine.findIndex((e) => e.service === "agent" && e.line.includes("Tokens used")),
      mine.findIndex((e) => e.service === "mas" && e.line.includes("completed")),
    ];
    expect(positions.every((p) => p >= 0)).toBe(true);
    expect([...positions].sort((a, b) => a - b)).toEqual(positions);
    expect(lines(c, { service: "knowledge-store", search: "smart-search" })[0].line).toContain("hits=6");
    expect(lines(c, { service: "vllm", search: "prompt_tokens=1312" })).toHaveLength(1);
  });

  it("honours the service, text, level, time range and limit filters", () => {
    const c = ctx([...playedQuestion("demo-task-004", 3 * MIN), ...playedQuestion("demo-task-005", 2 * 60 * MIN, { hits: 0 })]);
    expect(lines(c, { service: "mas" }).every((e) => e.service === "mas")).toBe(true);
    expect(lines(c, { search: "ROUTING DECISION" }).length).toBeGreaterThan(0);
    // level filter through the text: the no-hit question logs a WARNING, but it is older than 1h
    expect(lines(c, { search: "WARNING" })).toEqual([]);
    expect(lines(c, { since: "6h", search: "WARNING" }).length).toBeGreaterThan(0);
    expect(lines(c, { since: "15m" }).every((e) => Date.parse(e.ts) >= NOW - 15 * MIN)).toBe(true);
    expect(lines(c, { limit: 5 })).toHaveLength(5);
    const all = lines(c);
    expect(all.map((e) => Date.parse(e.ts))).toEqual([...all.map((e) => Date.parse(e.ts))].sort((a, b) => b - a));
    expect(new Set(all.map((e) => e.tsNs)).size).toBe(all.length);
  });

  it("logs an upload as knowledge-store ingestion and a delete as cleanup (F12, F15)", () => {
    const doc = ALL_DOCS.find((d) => d.id === "doc-5")!;
    const c = ctx([
      upload(doc, 4 * MIN),
      { kind: "document.deleted", at: iso(NOW - 1 * MIN), actor: "horus.user", documentId: "doc-5", title: doc.title },
    ]);
    const ks = lines(c, { service: "knowledge-store" }).map((e) => e.line);
    expect(ks.some((l) => l.includes("POST /file 200") && l.includes("5_IT_Security_Policy.md"))).toBe(true);
    expect(ks.some((l) => l.includes("category=IT"))).toBe(true);
    expect(ks.some((l) => l.includes("Embedded"))).toBe(true);
    expect(ks.some((l) => l.includes("DELETE /file/doc-5 200"))).toBe(true);
    expect(ks.some((l) => l.includes("Removed all chunks of doc-5"))).toBe(true);
  });

  it("logs searches, role switches and conversations", () => {
    const c = ctx([
      { kind: "search.run", at: iso(NOW - 2 * MIN), actor: "horus.user", query: "Q4 revenue", categories: ["Finance"], hits: 2, durationMs: 88 },
      { kind: "session.role_switched", at: iso(NOW - 2 * MIN), actor: "horus.user", from: "user", to: "manager" },
      { kind: "conversation.created", at: iso(NOW - 2 * MIN), actor: "horus.user", conversationId: 7, name: "ATP-Test-01" },
    ]);
    const text = lines(c).map((e) => e.line).join("\n");
    expect(text).toContain('query="Q4 revenue" categories=Finance hits=2 duration_ms=88');
    expect(text).toContain("from=user to=manager");
    expect(text).toContain('name="ATP-Test-01"');
  });

  it("is deterministic and never leaks a token-like string", () => {
    const c = ctx(played);
    expect(lines(c)).toEqual(lines(c));
    expect(lines(c).some((e) => /bearer|token=|eyJ/i.test(e.line))).toBe(false);
  });
});

describe("metrics provider", () => {
  const sinceOf = (query: string, c: DemoContext, since = "1h") => metricsProvider.query({ query, since }, c);
  const played = ctx(playedQuestion("demo-task-004", 2 * MIN));

  it("implements every panel query of lib/metrics/panels.ts with a full series", () => {
    expect(METRIC_PANELS.length).toBeGreaterThanOrEqual(12);
    for (const panel of METRIC_PANELS) {
      const series = metricsProvider.query({ query: panel.query, since: "1h", nameLabel: panel.nameLabel }, played);
      expect(series.length, panel.title).toBeGreaterThan(0);
      for (const s of series) {
        expect(s.name).not.toBe(UNKNOWN_QUERY_SERIES);
        expect(s.points).toHaveLength(60);
        expect(s.points.every((p) => p.v !== null && Number.isFinite(p.v))).toBe(true);
        expect(s.points[s.points.length - 1].t).toBe(NOW);
      }
    }
  });

  it("names the series after the panel labels (p50/p95, methods, calls, status)", () => {
    const names = (title: string) => {
      const panel = METRIC_PANELS.find((p) => p.title === title)!;
      return sinceOf(panel.query, played).map((s) => s.name);
    };
    expect(names("MAS Task Processing Time")).toEqual(["p50", "p95"]);
    expect(names("Routing Decisions by Method")).toEqual(["llm", "skill_match", "direct"]);
    expect(names("Agent Prompt Tokens per Call")).toContain("answer");
    expect(names("Active Agents")).toEqual(["active", "inactive"]);
  });

  it("bumps the request rate, queue depth and latency for a played question", () => {
    const rate = METRIC_PANELS.find((p) => p.title === "Routing Decisions by Method")!.query;
    const skill = (c: DemoContext) => sinceOf(rate, c).find((s) => s.name === "skill_match")!.points;
    const idle = skill(ctx());
    const busy = skill(played);
    expect(Math.max(...busy.map((p) => p.v!))).toBeGreaterThan(Math.max(...idle.map((p) => p.v!)) * 3);

    const queue = sinceOf("mas_task_queue_depth", ctx(playedQuestion("demo-task-004", 30_000)), "15m")[0].points;
    expect(Math.max(...queue.map((p) => p.v!))).toBeGreaterThanOrEqual(1);
    expect(Math.max(...sinceOf("mas_task_queue_depth", ctx())[0].points.map((p) => p.v!))).toBe(0);

    const total = METRIC_PANELS.find((p) => p.title === "MAS Task Processing Time")!.query;
    const p95 = sinceOf(total, played).find((s) => s.name === "p95")!.points;
    expect(p95[p95.length - 1].v).toBeGreaterThan(5); // the played question took 5.4 s of wall time
  });

  it("reports the played prompt size and counts failures", () => {
    const tokens = METRIC_PANELS.find((p) => p.title === "Agent Prompt Tokens per Call")!.query;
    const answer = sinceOf(tokens, played).find((s) => s.name === "answer")!.points;
    expect(answer[answer.length - 1].v).toBe(1312);
    const errors = "rate(mas_task_errors_total[5m])";
    const failed = ctx(playedQuestion("demo-task-006", 2 * MIN, { status: "failed" }));
    expect(Math.max(...sinceOf(errors, failed)[0].points.map((p) => p.v!))).toBeGreaterThan(0);
    expect(Math.max(...sinceOf(errors, played)[0].points.map((p) => p.v!))).toBe(0);
  });

  it("tracks agent registrations in the agent count", () => {
    const c = ctx([{ kind: "agent.registered", at: iso(NOW - 10 * MIN), actor: "horus.admin", agentId: "a1", name: "X" }]);
    const active = sinceOf("mas_agent_count", c).find((s) => s.name === "active")!.points;
    expect(active[active.length - 1].v).toBe(active[0].v! + 1);
  });

  it("falls back to one flat zero series for an unknown query, and lists the scrape targets", () => {
    const series = metricsProvider.query({ query: "some_new_metric" }, ctx());
    expect(series).toHaveLength(1);
    expect(series[0].name).toBe(UNKNOWN_QUERY_SERIES);
    expect(series[0].points.every((p) => p.v === 0)).toBe(true);
    const targets = metricsProvider.targets(ctx());
    expect(targets.length).toBeGreaterThanOrEqual(3);
    expect(targets.every((t) => t.health === "up")).toBe(true);
  });

  it("honours the time range and is deterministic", () => {
    const a = metricsProvider.query({ query: "mas_agent_count", since: "15m" }, played)[0].points;
    const b = metricsProvider.query({ query: "mas_agent_count", since: "24h" }, played)[0].points;
    expect(NOW - a[0].t).toBeLessThan(15 * MIN + 1);
    expect(NOW - b[0].t).toBeGreaterThan(23 * 60 * MIN);
    expect(metricsProvider.query({ query: METRIC_PANELS[3].query }, played)).toEqual(
      metricsProvider.query({ query: METRIC_PANELS[3].query }, played)
    );
  });
});

describe("traces provider", () => {
  const c = ctx(playedQuestion("demo-task-004", 3 * MIN));
  const questionTrace = () => tracesProvider.search({ since: "1h", limit: 50 }, c).find((t) => t.rootName === "POST /tasks/new_task")!;

  it("has one trace per played question, with the hops gateway -> queue -> agent -> knowledge store -> model", () => {
    const summary = questionTrace();
    expect(summary).toBeDefined();
    const detail = tracesProvider.detail(summary.traceID, c)!;
    const services = new Set(detail.spans.map((s) => s.service));
    for (const s of ["mas", "rabbitmq", "agent", "knowledge-store", "vllm"]) expect(services.has(s), s).toBe(true);
    expect(detail.durationMs).toBe(summary.durationMs);
    expect(detail.spans[0].depth).toBe(0);
    expect(detail.spans[0].durationMs).toBe(detail.durationMs);
  });

  it("keeps every child span inside its parent, with consistent depths", () => {
    const traces = tracesProvider.search({ since: "1h", limit: 100 }, ctx([
      ...playedQuestion("demo-task-004", 3 * MIN),
      upload(ALL_DOCS[4], 5 * MIN),
      { kind: "search.run", at: iso(NOW - 6 * MIN), actor: "horus.user", query: "Q4 revenue", hits: 2, durationMs: 88 },
      { kind: "document.deleted", at: iso(NOW - 7 * MIN), actor: "horus.user", documentId: "doc-5", title: "5_IT_Security_Policy.md" },
    ]));
    expect(traces.length).toBeGreaterThan(4);
    const cc = ctx([
      ...playedQuestion("demo-task-004", 3 * MIN),
      upload(ALL_DOCS[4], 5 * MIN),
      { kind: "search.run", at: iso(NOW - 6 * MIN), actor: "horus.user", query: "Q4 revenue", hits: 2, durationMs: 88 },
      { kind: "document.deleted", at: iso(NOW - 7 * MIN), actor: "horus.user", documentId: "doc-5", title: "5_IT_Security_Policy.md" },
    ]);
    for (const t of traces) {
      const d = tracesProvider.detail(t.traceID, cc)!;
      expect(d, t.rootName).not.toBeNull();
      const byId = new Map(d.spans.map((s) => [s.spanId, s]));
      expect(new Set(d.spans.map((s) => s.spanId)).size).toBe(d.spans.length);
      for (const s of d.spans) {
        expect(s.durationMs).toBeGreaterThan(0);
        expect(s.offsetMs).toBeGreaterThanOrEqual(0);
        expect(s.offsetMs + s.durationMs).toBeLessThanOrEqual(d.durationMs);
        if (s.parentId) {
          const p = byId.get(s.parentId)!;
          expect(s.depth).toBe(p.depth + 1);
          expect(s.offsetMs).toBeGreaterThanOrEqual(p.offsetMs);
          expect(s.offsetMs + s.durationMs).toBeLessThanOrEqual(p.offsetMs + p.durationMs);
        }
      }
    }
  });

  it("builds an upload, a search and a delete trace on the knowledge store", () => {
    const cc = ctx([
      upload(ALL_DOCS[4], 5 * MIN),
      { kind: "search.run", at: iso(NOW - 6 * MIN), actor: "horus.user", query: "Q4 revenue", hits: 2, durationMs: 88 },
      { kind: "document.deleted", at: iso(NOW - 7 * MIN), actor: "horus.user", documentId: "doc-5", title: "x.md" },
    ]);
    const roots = tracesProvider.search({ service: "knowledge-store", since: "1h", limit: 200 }, cc).map((t) => t.rootName);
    expect(roots).toEqual(expect.arrayContaining(["POST /file", "POST /smart-search", "DELETE /file/{id}"]));
  });

  it("filters by service, window and limit, newest first, and has ambient traffic on a fresh demo", () => {
    const fresh = tracesProvider.search({ since: "1h" }, ctx());
    expect(fresh.length).toBeGreaterThan(0);
    const all = tracesProvider.search({ since: "24h", limit: 200 }, c);
    expect(all.map((t) => t.startMs)).toEqual([...all.map((t) => t.startMs)].sort((a, b) => b - a));
    expect(tracesProvider.search({ since: "24h", limit: 3 }, c)).toHaveLength(3);
    for (const svc of TRACED_SERVICES) {
      const hits = tracesProvider.search({ service: svc, since: "24h", limit: 200 }, c);
      expect(hits.length, svc).toBeGreaterThan(0);
    }
    expect(tracesProvider.search({ since: "15m", limit: 200 }, c).every((t) => t.startMs >= NOW - 15 * MIN)).toBe(true);
  });

  it("is deterministic and returns null for an unknown trace", () => {
    expect(tracesProvider.search({ since: "1h" }, c)).toEqual(tracesProvider.search({ since: "1h" }, c));
    expect(tracesProvider.detail(questionTrace().traceID, c)).toEqual(tracesProvider.detail(questionTrace().traceID, c));
    expect(tracesProvider.detail("0".repeat(32), c)).toBeNull();
    expect(questionTrace().traceID).toMatch(/^[0-9a-f]{32}$/);
  });
});

describe("seeded tasks without actions", () => {
  it("still show up in logs and traces", () => {
    const tasks = atpDataset(NOW).tasks!;
    const c: DemoContext = { actions: [], documents: ALL_DOCS, agents: AGENTS, tasks, now: NOW };
    const logs = logsProvider.query({ since: "6h", search: tasks[0].id, limit: 1000 }, c);
    expect(logs.length).toBeGreaterThan(3);
    expect(tracesProvider.search({ since: "6h", limit: 200 }, c).some((t) => t.rootName === "POST /tasks/new_task")).toBe(true);
  });
});
