/**
 * Simulated metrics (page /admin/metrics), derived from the demo action log.
 *
 * Every panel query of `lib/metrics/panels.ts` is implemented, keyed by the
 * exact PromQL string the page sends (the strings are imported from the
 * panels module, never retyped). Each series is a smooth, deterministic
 * baseline; played questions bump it: request and routing rates rise for the
 * 5 minutes after a question (like `rate(...[5m])`), the queue depth counts
 * tasks in flight, and latency and token panels switch to the real numbers of
 * the questions in the window.
 *
 * Unknown query: one flat series named "demo (no simulation for this query)"
 * with value 0, so a page that sends a new query still renders.
 */
import {
  LATENCY_PANELS,
  PROMPT_TOKEN_PANELS,
  ROUTING_PANELS,
} from "@/lib/metrics/panels";
import type {
  DemoContext,
  DemoMetricsProvider,
  MetricQuery,
  MetricSeries,
  ScrapeTarget,
} from "@/lib/demo/types";
import { MINUTE, collectRuns, hashStr, parseSince, pick, type Run } from "@/lib/demo/providers/shared";

const POINTS = 60;
const RATE_WINDOW = 5 * MINUTE;

type Sampler = (t: number) => number | null;

interface SeriesDef {
  name: string;
  at: Sampler;
}

/** Smooth, bounded wobble in [-1, 1], deterministic in (seed, t). */
function wobble(seed: string, t: number): number {
  const phase = (hashStr(seed) % 628) / 100;
  return Math.sin(t / (11 * MINUTE) + phase) * 0.6 + Math.sin(t / (3.7 * MINUTE) + phase * 2) * 0.4;
}

function round(v: number, digits: number): number {
  const f = 10 ** digits;
  return Math.round(v * f) / f;
}

function inWindow(runs: Run[], t: number, endOf: (r: Run) => number): Run[] {
  return runs.filter((r) => {
    const e = endOf(r);
    return e <= t && e > t - RATE_WINDOW;
  });
}

const finishMs = (r: Run) => r.startMs + r.totalMs;

function quantile(values: number[], q: number): number {
  const sorted = [...values].sort((a, b) => a - b);
  const idx = Math.min(sorted.length - 1, Math.max(0, Math.ceil(q * sorted.length) - 1));
  return sorted[idx];
}

/* ------------------------------ baselines -------------------------------- */

const LATENCY_BASE: Record<string, { p50: number; p95: number; of: (r: Run) => number }> = {
  mas_task_processing_seconds: { p50: 4.1, p95: 8.9, of: (r) => r.totalMs / 1000 },
  agent_task_processing_duration_seconds: { p50: 3.6, p95: 7.8, of: (r) => (r.totalMs - r.routingMs) / 1000 },
  agent_model_inference_duration_seconds: { p50: 2.2, p95: 5.1, of: (r) => r.modelMs / 1000 },
  agent_knowledge_store_request_duration_seconds: { p50: 0.14, p95: 0.38, of: (r) => r.retrievalMs / 1000 },
  knowledge_store_query_duration_seconds: { p50: 0.09, p95: 0.27, of: (r) => (r.retrievalMs * 0.7) / 1000 },
};

function latencySeries(histogram: string, ctx: DemoContext, runs: Run[]): SeriesDef[] {
  const spec = LATENCY_BASE[histogram];
  const searches = histogram === "knowledge_store_query_duration_seconds";
  const searchActions = ctx.actions.filter((a) => a.kind === "search.run");
  const make = (name: "p50" | "p95", base: number): SeriesDef => ({
    name,
    at(t) {
      const played = inWindow(runs, t, finishMs).map(spec.of);
      if (searches) {
        for (const a of searchActions) {
          const ms = Date.parse(a.at);
          if (a.kind === "search.run" && ms <= t && ms > t - RATE_WINDOW) played.push(a.durationMs / 1000);
        }
      }
      if (played.length) return round(name === "p50" ? quantile(played, 0.5) : quantile(played, 0.95), 3);
      return round(base * (1 + 0.08 * wobble(`${histogram}|${name}`, t)), 3);
    },
  });
  return [make("p50", spec.p50), make("p95", spec.p95)];
}

function ratePerSecond(runs: Run[], t: number, pred: (r: Run) => boolean): number {
  return inWindow(runs, t, (r) => r.startMs).filter(pred).length / (RATE_WINDOW / 1000);
}

function routingRate(ctx: DemoContext, runs: Run[]): SeriesDef[] {
  const base = { llm: 0.0004, skill_match: 0.0009, direct: 0.0002 } as const;
  void ctx;
  return (["llm", "skill_match", "direct"] as const).map((method) => ({
    name: method,
    at: (t) => round((base[method] * (1 + 0.15 * wobble(`routing|${method}`, t))) + ratePerSecond(runs, t, (r) => r.method === method), 5),
  }));
}

function routingP95(runs: Run[]): SeriesDef[] {
  const base = { llm: 0.9, skill_match: 0.014, direct: 0.004 } as const;
  return (["llm", "skill_match", "direct"] as const).map((method) => ({
    name: method,
    at(t) {
      const played = inWindow(runs, t, (r) => r.startMs).filter((r) => r.method === method);
      if (played.length) return round(Math.max(...played.map((r) => r.routingMs / 1000)), 3);
      return round(base[method] * (1 + 0.1 * wobble(`routingp95|${method}`, t)), 4);
    },
  }));
}

function promptTokens(histogram: string, runs: Run[]): SeriesDef[] {
  const isMas = histogram.startsWith("mas_");
  const calls = isMas ? (["route", "decompose"] as const) : (["answer", "query_rewrite"] as const);
  const base: Record<string, number> = { route: 640, decompose: 1480, answer: 1450, query_rewrite: 210 };
  return calls.map((call) => ({
    name: call,
    at(t) {
      const inRange = inWindow(runs, t, (r) => r.startMs);
      let values: number[] = [];
      if (call === "answer") values = inRange.map((r) => r.prompt);
      if (call === "query_rewrite") values = inRange.map((r) => 180 + pick(`qr|${r.taskId}`, 0, 90));
      if (call === "route") values = inRange.filter((r) => r.method === "llm").map((r) => 380 + pick(`rt|${r.taskId}`, 0, 260));
      if (call === "decompose") values = inRange.filter((r) => r.agentName === "Manager").map((r) => Math.round(r.prompt * 0.4));
      if (values.length) return Math.round(values.reduce((a, b) => a + b, 0) / values.length);
      return Math.round(base[call] * (1 + 0.06 * wobble(`${histogram}|${call}`, t)));
    },
  }));
}

function agentCount(ctx: DemoContext): SeriesDef[] {
  const active = ctx.agents.filter((a) => a.status === "active").length;
  const inactive = ctx.agents.length - active;
  const delta = (t: number, kind: "registered" | "unregistered") =>
    ctx.actions.filter((a) => a.kind === `agent.${kind}` && Date.parse(a.at) > t).length;
  return [
    { name: "active", at: (t) => Math.max(0, active - delta(t, "registered") + delta(t, "unregistered")) },
    { name: "inactive", at: () => inactive },
  ];
}

function queueDepth(runs: Run[], stepMs: number): SeriesDef[] {
  return [
    {
      name: "mas_task_queue_depth",
      at: (t) => runs.filter((r) => r.startMs <= t && t < r.startMs + Math.max(r.totalMs, stepMs)).length,
    },
  ];
}

function errorRate(runs: Run[]): SeriesDef[] {
  return [
    {
      name: "mas_task_errors_total",
      at: (t) => round(inWindow(runs, t, finishMs).filter((r) => r.status === "failed").length / (RATE_WINDOW / 1000), 5),
    },
  ];
}

/** PromQL string (from lib/metrics/panels.ts) -> series definitions. */
function definitionFor(query: string, ctx: DemoContext, runs: Run[], stepMs: number): SeriesDef[] | null {
  if (query === "mas_task_queue_depth") return queueDepth(runs, stepMs);
  if (query === "rate(mas_task_errors_total[5m])") return errorRate(runs);
  if (query === "mas_agent_count") return agentCount(ctx);
  for (const panel of LATENCY_PANELS) {
    if (query === panel.query) return latencySeries(panel.histogram, ctx, runs);
  }
  if (query === ROUTING_PANELS[0].query) return routingRate(ctx, runs);
  if (query === ROUTING_PANELS[1].query) return routingP95(runs);
  for (const panel of PROMPT_TOKEN_PANELS) {
    if (query === panel.query) return promptTokens(panel.histogram, runs);
  }
  return null;
}

export const UNKNOWN_QUERY_SERIES = "demo (no simulation for this query)";

export const metricsProvider: DemoMetricsProvider = {
  query(params: MetricQuery, ctx: DemoContext): MetricSeries[] {
    const windowMs = parseSince(params.since);
    const stepMs = Math.round(windowMs / POINTS);
    const runs = collectRuns(ctx);
    const defs = definitionFor(params.query, ctx, runs, stepMs) ?? [{ name: UNKNOWN_QUERY_SERIES, at: () => 0 }];
    const times = Array.from({ length: POINTS }, (_, i) => ctx.now - (POINTS - 1 - i) * stepMs);
    return defs.map((def) => ({ name: def.name, points: times.map((t) => ({ t, v: def.at(t) })) }));
  },
  targets(): ScrapeTarget[] {
    return [
      { job: "prometheus", instance: "localhost:9090", health: "up", lastError: "" },
      { job: "mas-api", instance: "mas:8000", health: "up", lastError: "" },
      { job: "agent-api", instance: "agent:8001", health: "up", lastError: "" },
      { job: "knowledge-store", instance: "knowledge_store:8080", health: "up", lastError: "" },
    ];
  },
};
