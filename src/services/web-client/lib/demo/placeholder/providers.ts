/**
 * PLACEHOLDER providers for logs, metrics, traces and search, so every page
 * works before pc2's parts 4 and 5 land. Deliberately simple; pc2's
 * `registerDemoProvider(...)` replaces each one.
 */
import type {
  DemoAction,
  DemoContext,
  DemoLogsProvider,
  DemoMetricsProvider,
  DemoSearchProvider,
  DemoTracesProvider,
  LogEntry,
} from "@/lib/demo/types";

const SINCE_MS: Record<string, number> = { "15m": 15 * 60e3, "1h": 60 * 60e3, "6h": 6 * 60 * 60e3, "24h": 24 * 60 * 60e3 };

function windowStart(ctx: DemoContext, since?: string): number {
  return ctx.now - (SINCE_MS[since ?? "1h"] ?? SINCE_MS["1h"]);
}

function lineOf(a: DemoAction): { service: string; line: string } {
  switch (a.kind) {
    case "question.asked":
      return { service: "mas", line: `INFO task ${a.taskId} created from chat (user=${a.actor}) [simulated]` };
    case "task.routed":
      return { service: "mas", line: `INFO routed task ${a.taskId} to ${a.agentName} (skill=${a.skill}, method=${a.method}) [simulated]` };
    case "retrieval.done":
      return { service: "knowledge-store", line: `INFO smart-search returned ${a.hits} hits in ${a.durationMs} ms [simulated]` };
    case "tokens.used":
      return { service: "agent", line: `INFO ${a.agentName} prompt_tokens=${a.prompt} generated_tokens=${a.generated} [simulated]` };
    case "task.finished":
      return { service: "agent", line: `INFO task ${a.taskId} ${a.status} in ${a.durationMs} ms [simulated]` };
    case "document.uploaded":
      return { service: "knowledge-store", line: `INFO stored ${a.title} (category=${a.category}) [simulated]` };
    case "document.deleted":
      return { service: "knowledge-store", line: `INFO deleted ${a.title} [simulated]` };
    default:
      return { service: "mas", line: `INFO ${a.kind} by ${a.actor} [simulated]` };
  }
}

export const placeholderLogs: DemoLogsProvider = {
  services: () => ["agent", "knowledge-store", "mas"],
  query(params, ctx) {
    const from = windowStart(ctx, params.since);
    const out: LogEntry[] = [];
    ctx.actions.forEach((a, i) => {
      const ms = Date.parse(a.at);
      if (ms < from) return;
      const { service, line } = lineOf(a);
      if (params.service && params.service !== service) return;
      if (params.search && !line.toLowerCase().includes(params.search.toLowerCase())) return;
      out.push({ tsNs: `${ms}${String(i).padStart(6, "0")}`, ts: a.at, service, container: service, line });
    });
    return out.reverse().slice(0, params.limit ?? 200);
  },
};

export const placeholderMetrics: DemoMetricsProvider = {
  query(params, ctx) {
    const from = windowStart(ctx, params.since);
    const step = (ctx.now - from) / 30;
    const points = Array.from({ length: 31 }, (_, i) => {
      const t = from + i * step;
      const v = ctx.actions.filter((a) => a.kind === "task.finished" && Math.abs(Date.parse(a.at) - t) < step).length;
      return { t, v };
    });
    return [{ name: params.nameLabel ? "simulated" : params.query.slice(0, 40), points }];
  },
  targets: () => [
    { job: "mas", instance: "mas:8000", health: "up", lastError: "" },
    { job: "agent", instance: "agent:8001", health: "up", lastError: "" },
    { job: "knowledge-store", instance: "knowledge_store:8080", health: "up", lastError: "" },
  ],
};

export const placeholderTraces: DemoTracesProvider = {
  search(params, ctx) {
    const from = windowStart(ctx, params.since);
    return ctx.actions
      .filter((a): a is Extract<DemoAction, { kind: "task.finished" }> => a.kind === "task.finished" && Date.parse(a.at) >= from)
      .map((a) => ({
        traceID: `trace-${a.taskId}`,
        rootService: "mas",
        rootName: "POST /tasks/new_task",
        startMs: Date.parse(a.at) - a.durationMs,
        durationMs: a.durationMs,
      }))
      .reverse()
      .slice(0, params.limit ?? 20);
  },
  detail(traceID, ctx) {
    const done = ctx.actions.find((a) => a.kind === "task.finished" && `trace-${a.taskId}` === traceID);
    if (!done || done.kind !== "task.finished") return null;
    const d = done.durationMs;
    return {
      durationMs: d,
      spans: [
        { spanId: "1", parentId: "", name: "POST /tasks/new_task", service: "mas", offsetMs: 0, durationMs: d, depth: 0 },
        { spanId: "2", parentId: "1", name: "route task", service: "mas", offsetMs: 20, durationMs: Math.round(d * 0.15), depth: 1 },
        { spanId: "3", parentId: "1", name: "smart-search", service: "knowledge-store", offsetMs: Math.round(d * 0.2), durationMs: Math.round(d * 0.2), depth: 1 },
        { spanId: "4", parentId: "1", name: `generate (${done.agentName})`, service: "agent", offsetMs: Math.round(d * 0.45), durationMs: Math.round(d * 0.5), depth: 1 },
      ],
    };
  },
};

export const placeholderSearch: DemoSearchProvider = {
  search(request, ctx) {
    const terms = request.query.toLowerCase().split(/\s+/).filter((t) => t.length > 1);
    return ctx.documents
      .filter((d) => !request.categories?.length || request.categories.includes(d.category))
      .map((d) => {
        const text = `${d.title} ${d.summary} ${d.content}`.toLowerCase();
        const score = terms.filter((t) => text.includes(t)).length / Math.max(1, terms.length);
        return { d, score };
      })
      .filter(({ score }) => score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, request.n_results ?? 10)
      .map(({ d, score }) => ({
        id: d.id,
        content: d.excerpt || d.summary,
        metadata: { title: d.title, date: d.date, size: d.size, auto_category: d.category, auto_summary: d.summary },
        distance: Number((1 - score).toFixed(3)),
      }));
  },
};
