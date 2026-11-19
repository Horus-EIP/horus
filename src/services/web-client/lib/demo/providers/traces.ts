/**
 * Simulated traces (page /admin/traces), derived from the demo action log.
 *
 * One trace per played question (gateway/MAS -> RabbitMQ -> agent ->
 * knowledge-store -> model), per upload, per delete and per search, plus an
 * agent heartbeat trace every 10 minutes as ambient traffic. Trace and span
 * ids are seeded hashes; durations come from the actions themselves (the
 * same timeline as the logs), and every child span lies inside its parent.
 * All traces are error-free. Pure and deterministic.
 */
import type {
  DemoContext,
  DemoTracesProvider,
  TraceDetail,
  TraceSummary,
} from "@/lib/demo/types";
import type { TraceSpan } from "@/lib/traces/api";
import { chunkDocument } from "@/lib/demo/atp/chunks";
import {
  DAY,
  MINUTE,
  PUBLISH_MS,
  actionMs,
  collectRuns,
  hexId,
  parseSince,
  pick,
  runTimeline,
  type Run,
} from "@/lib/demo/providers/shared";

interface SpanDef {
  key: string;
  parent: string | null;
  name: string;
  service: string;
  offsetMs: number;
  durationMs: number;
}

interface BuiltTrace {
  summary: TraceSummary;
  detail: TraceDetail;
  services: Set<string>;
}

function build(seed: string, startMs: number, rootName: string, defs: SpanDef[]): BuiltTrace {
  const traceID = hexId(`trace|${seed}`, 32);
  const ids = new Map(defs.map((d) => [d.key, hexId(`span|${seed}|${d.key}`, 16)]));
  const depthOf = (d: SpanDef): number => (d.parent === null ? 0 : 1 + depthOf(defs.find((x) => x.key === d.parent)!));
  const spans: TraceSpan[] = defs.map((d) => ({
    spanId: ids.get(d.key)!,
    parentId: d.parent === null ? "" : ids.get(d.parent)!,
    name: d.name,
    service: d.service,
    offsetMs: d.offsetMs,
    durationMs: d.durationMs,
    depth: depthOf(d),
  }));
  const root = defs[0];
  return {
    summary: { traceID, rootService: root.service, rootName, startMs, durationMs: root.durationMs },
    detail: { spans, durationMs: root.durationMs },
    services: new Set(defs.map((d) => d.service)),
  };
}

/** gateway/MAS -> RabbitMQ -> agent -> knowledge-store -> model. */
function questionTrace(run: Run): BuiltTrace {
  const t = runTimeline(run);
  const R = run.routingMs;
  const rt = run.retrievalMs;
  const model = run.modelMs;
  const T = t.total;
  const retrieveStart = R + 10;
  const defs: SpanDef[] = [
    { key: "root", parent: null, name: "POST /tasks/new_task", service: "mas", offsetMs: 0, durationMs: T },
    { key: "route", parent: "root", name: `route_task (${run.method})`, service: "mas", offsetMs: 1, durationMs: R - 1 },
    { key: "pub", parent: "root", name: "publish agent.tasks", service: "rabbitmq", offsetMs: R, durationMs: PUBLISH_MS },
    { key: "proc", parent: "root", name: `process_task ${run.agentName}`, service: "agent", offsetMs: R + PUBLISH_MS + 2, durationMs: T - 8 - (R + PUBLISH_MS + 2) },
    { key: "retr", parent: "proc", name: "retrieve_context", service: "agent", offsetMs: retrieveStart - 1, durationMs: rt + 3 },
    { key: "ks", parent: "retr", name: "POST /smart-search", service: "knowledge-store", offsetMs: retrieveStart, durationMs: rt },
    { key: "chroma", parent: "ks", name: "chroma.query", service: "knowledge-store", offsetMs: retrieveStart + 2, durationMs: Math.round(rt * 0.7) },
    { key: "llm", parent: "proc", name: "llm.generate", service: "agent", offsetMs: retrieveStart + rt + 2, durationMs: model },
    { key: "vllm", parent: "llm", name: "POST /v1/chat/completions", service: "vllm", offsetMs: retrieveStart + rt + 4, durationMs: model - 4 },
    { key: "done", parent: "root", name: "task_complete (websocket push)", service: "mas", offsetMs: T - 8, durationMs: 7 },
  ];
  return build(`q|${run.taskId}|${run.startMs}`, run.startMs, "POST /tasks/new_task", defs);
}

function uploadTrace(ctx: DemoContext, a: Extract<DemoContext["actions"][number], { kind: "document.uploaded" }>): BuiltTrace {
  const ms = actionMs(a);
  const doc = ctx.documents.find((d) => d.id === a.documentId);
  const chunks = doc?.content ? chunkDocument(doc.id, doc.content).length : Math.max(1, Math.ceil(a.size / 700));
  const seed = `up|${a.documentId}|${ms}`;
  const analyze = 150 + pick(`${seed}|a`, 0, 80);
  const split = 20 + Math.min(60, Math.round(a.size / 400));
  const embed = 300 + chunks * 40;
  const store = 60 + pick(`${seed}|s`, 0, 40);
  const total = 2 + analyze + 1 + split + 1 + embed + 1 + store + 2;
  let at = 2;
  const defs: SpanDef[] = [
    { key: "root", parent: null, name: "POST /file", service: "knowledge-store", offsetMs: 0, durationMs: total },
    { key: "an", parent: "root", name: "content_analyzer.analyze", service: "knowledge-store", offsetMs: at, durationMs: analyze },
  ];
  at += analyze + 1;
  defs.push({ key: "sp", parent: "root", name: "chunk_document", service: "knowledge-store", offsetMs: at, durationMs: split });
  at += split + 1;
  defs.push({ key: "em", parent: "root", name: "embed_chunks", service: "knowledge-store", offsetMs: at, durationMs: embed });
  at += embed + 1;
  defs.push({ key: "st", parent: "root", name: "chroma.add", service: "knowledge-store", offsetMs: at, durationMs: store });
  return build(seed, ms, "POST /file", defs);
}

function deleteTrace(a: Extract<DemoContext["actions"][number], { kind: "document.deleted" }>): BuiltTrace {
  const ms = actionMs(a);
  const seed = `del|${a.documentId}|${ms}`;
  const total = 60 + pick(seed, 0, 40);
  return build(seed, ms, "DELETE /file/{id}", [
    { key: "root", parent: null, name: "DELETE /file/{id}", service: "knowledge-store", offsetMs: 0, durationMs: total },
    { key: "del", parent: "root", name: "chroma.delete", service: "knowledge-store", offsetMs: 2, durationMs: total - 6 },
  ]);
}

function searchTrace(a: Extract<DemoContext["actions"][number], { kind: "search.run" }>): BuiltTrace {
  const ms = actionMs(a);
  const seed = `search|${a.query}|${ms}`;
  const total = Math.max(40, a.durationMs);
  const embed = Math.round(total * 0.35);
  const query = Math.round(total * 0.5);
  return build(seed, ms, "POST /smart-search", [
    { key: "root", parent: null, name: "POST /smart-search", service: "knowledge-store", offsetMs: 0, durationMs: total },
    { key: "emb", parent: "root", name: "embed_query", service: "knowledge-store", offsetMs: 1, durationMs: embed },
    { key: "q", parent: "root", name: "chroma.query", service: "knowledge-store", offsetMs: embed + 2, durationMs: query },
  ]);
}

function heartbeatTrace(slotMs: number): BuiltTrace {
  const seed = `hb|${slotMs}`;
  const d = 16 + pick(seed, 0, 8);
  return build(seed, slotMs + pick(`${seed}|j`, 0, 9 * 60_000), "POST /agents/heartbeat", [
    { key: "root", parent: null, name: "POST /agents/heartbeat", service: "agent", offsetMs: 0, durationMs: d },
    { key: "mas", parent: "root", name: "POST /agents/heartbeat", service: "mas", offsetMs: 2, durationMs: d - 4 },
    { key: "db", parent: "mas", name: "db.update_agent_heartbeat", service: "mas", offsetMs: 4, durationMs: d - 8 },
  ]);
}

function allTraces(ctx: DemoContext, fromMs: number): BuiltTrace[] {
  const out: BuiltTrace[] = [];
  for (const run of collectRuns(ctx)) out.push(questionTrace(run));
  for (const a of ctx.actions) {
    if (a.kind === "document.uploaded") out.push(uploadTrace(ctx, a));
    else if (a.kind === "document.deleted") out.push(deleteTrace(a));
    else if (a.kind === "search.run") out.push(searchTrace(a));
  }
  const grid = 10 * MINUTE;
  for (let slot = Math.ceil(fromMs / grid) * grid; slot <= ctx.now; slot += grid) {
    out.push(heartbeatTrace(slot));
  }
  return out.filter((t) => t.summary.startMs >= fromMs && t.summary.startMs <= ctx.now);
}

export const tracesProvider: DemoTracesProvider = {
  search(params, ctx): TraceSummary[] {
    const fromMs = ctx.now - parseSince(params.since);
    const limit = Math.min(200, Math.max(1, params.limit ?? 20));
    return allTraces(ctx, fromMs)
      .filter((t) => !params.service || t.services.has(params.service))
      .map((t) => t.summary)
      .sort((a, b) => b.startMs - a.startMs || a.traceID.localeCompare(b.traceID))
      .slice(0, limit);
  },
  detail(traceID, ctx): TraceDetail | null {
    const found = allTraces(ctx, ctx.now - 2 * DAY).find((t) => t.summary.traceID === traceID);
    return found ? found.detail : null;
  },
};
