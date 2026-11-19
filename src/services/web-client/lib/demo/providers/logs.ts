/**
 * Simulated logs (page /admin/logs), derived from the demo action log.
 *
 * - Every played question yields, in order: mas (task created, routing
 *   decision, publish), agent (received, step lines, retrieval, tokens),
 *   knowledge-store (POST /smart-search), vllm (chat completion) and mas
 *   (task completed). Timings come from the same timeline as the traces.
 * - Uploads yield knowledge-store ingestion lines, deletes cleanup lines,
 *   searches a /smart-search line, session/conversation/agent/user actions
 *   mas lines.
 * - A baseline of health checks and heartbeats exists before (and between)
 *   the actions, so a fresh demo never shows an empty page.
 * - The level is part of the line ("INFO", "WARNING", "ERROR"): the search
 *   box filters on it. Nothing here is random: same context, same output.
 */
import type { DemoAction, DemoContext, DemoLogsProvider, LogEntry, LogQueryParams } from "@/lib/demo/types";
import { chunkDocument } from "@/lib/demo/atp/chunks";
import {
  MINUTE,
  actionMs,
  collectRuns,
  isoOf,
  parseSince,
  pick,
  runTimeline,
  truncate,
  type Run,
} from "@/lib/demo/providers/shared";

export const LOG_SERVICES = ["agent", "knowledge-store", "mas", "vllm"] as const;

interface RawLine {
  ms: number;
  service: (typeof LOG_SERVICES)[number];
  line: string;
}

function level(l: "INFO" | "WARNING" | "ERROR", logger: string, message: string): string {
  return `${l.padEnd(7)} ${logger}  ${message}`;
}

function runLines(run: Run, actions: readonly DemoAction[]): RawLine[] {
  const t = runTimeline(run);
  const s = run.startMs;
  const id = run.taskId;
  const out: RawLine[] = [
    {
      ms: s,
      service: "mas",
      line: level(
        "INFO",
        "tasks.routes",
        `New task received task_id=${id} actor=${run.actor} conversation_id=${run.conversationId ?? "none"} query="${truncate(run.question, 80)}"`
      ),
    },
    {
      ms: s + t.routeEnd,
      service: "mas",
      line: level(
        "INFO",
        "tasks.router",
        `Routing decision task_id=${id} method=${run.method} agent=${run.agentName} skill=${run.skill} duration_ms=${run.routingMs}`
      ),
    },
    {
      ms: s + t.publishAt + 3,
      service: "mas",
      line: level("INFO", "tasks.dispatch", `Task ${id} published to queue agent.tasks.${run.agentName}`),
    },
    {
      ms: s + t.processStart + 2,
      service: "agent",
      line: level("INFO", "agent_server.consumers", `Received task task_id=${id} agent=${run.agentName} skill=${run.skill}`),
    },
  ];
  for (const a of actions) {
    if (a.kind === "task.step" && a.taskId === id) {
      out.push({
        ms: actionMs(a),
        service: "agent",
        line: level("INFO", "agent_server.steps", `Step ${a.step} task_id=${id} title="${truncate(a.title, 80)}"`),
      });
    }
  }
  out.push({
    ms: s + t.retrieveEnd - Math.round(run.retrievalMs * 0.2),
    service: "knowledge-store",
    line: level("INFO", "api.routes", `POST /smart-search 200 hits=${run.hits} duration_ms=${run.retrievalMs}`),
  });
  if (run.hits === 0) {
    out.push({
      ms: s + t.retrieveEnd + 1,
      service: "agent",
      line: level("WARNING", "agent_server.rag", `No passage above the relevance threshold task_id=${id}; answering without grounding`),
    });
  } else {
    out.push({
      ms: s + t.retrieveEnd + 1,
      service: "agent",
      line: level("INFO", "agent_server.rag", `Retrieval finished task_id=${id} hits=${run.hits} sources=${run.sources.length} duration_ms=${run.retrievalMs}`),
    });
  }
  out.push({
    ms: s + t.modelEnd - 2,
    service: "vllm",
    line: level("INFO", "vllm.entrypoints", `POST /v1/chat/completions 200 prompt_tokens=${run.prompt} completion_tokens=${run.generated} duration_ms=${run.modelMs}`),
  });
  out.push({
    ms: s + t.modelEnd,
    service: "agent",
    line: level("INFO", "agent_server.llm", `Tokens used task_id=${id} prompt=${run.prompt} generated=${run.generated}`),
  });
  if (run.status !== "running") {
    const finish = s + t.total;
    const lvl = run.status === "failed" ? "ERROR" : run.status === "cancelled" ? "WARNING" : "INFO";
    out.push({
      ms: finish - 1,
      service: "agent",
      line: level(lvl, "agent_server.consumers", `Task finished task_id=${id} status=${run.status} duration_ms=${run.totalMs}`),
    });
    out.push({
      ms: finish,
      service: "mas",
      line: level(lvl, "tasks.routes", `Task ${id} ${run.status} agent=${run.agentName} duration_ms=${run.totalMs}`),
    });
  }
  return out;
}

function chunkCount(ctx: DemoContext, documentId: string, size: number): number {
  const doc = ctx.documents.find((d) => d.id === documentId);
  const n = doc?.content ? chunkDocument(doc.id, doc.content).length : 0;
  return n || Math.max(1, Math.ceil(size / 700));
}

function otherLines(ctx: DemoContext): RawLine[] {
  const out: RawLine[] = [];
  for (const a of ctx.actions) {
    const ms = actionMs(a);
    switch (a.kind) {
      case "document.uploaded": {
        const chunks = chunkCount(ctx, a.documentId, a.size);
        const doc = ctx.documents.find((d) => d.id === a.documentId);
        const conf = doc?.confidence_score ?? 0.9;
        const ingest = 600 + Math.min(900, Math.round(a.size / 10)) + pick(`up|${a.documentId}|${ms}`, 0, 300);
        out.push(
          { ms, service: "knowledge-store", line: level("INFO", "api.routes", `POST /file 200 filename="${a.title}" size=${a.size} bytes actor=${a.actor}`) },
          { ms: ms + 140, service: "knowledge-store", line: level("INFO", "services.content_analyzer", `Analysis finished document_id=${a.documentId} category=${a.category} confidence=${conf.toFixed(2)}`) },
          { ms: ms + 260, service: "knowledge-store", line: level("INFO", "chroma_db.file_service", `Split ${a.title} into ${chunks} chunks`) },
          { ms: ms + ingest - 120, service: "knowledge-store", line: level("INFO", "chroma_db.file_service", `Embedded ${chunks} chunks of ${a.documentId}`) },
          { ms: ms + ingest, service: "knowledge-store", line: level("INFO", "chroma_db.file_service", `Stored document id=${a.documentId} category=${a.category} duration_ms=${ingest}`) }
        );
        break;
      }
      case "document.deleted":
        out.push(
          { ms, service: "knowledge-store", line: level("INFO", "api.routes", `DELETE /file/${a.documentId} 200 title="${a.title}" actor=${a.actor}`) },
          { ms: ms + 40, service: "knowledge-store", line: level("INFO", "chroma_db.file_service", `Removed all chunks of ${a.documentId} from the vector store`) },
          { ms: ms + 60, service: "knowledge-store", line: level("INFO", "api.routes", "Category counts refreshed") }
        );
        break;
      case "search.run":
        out.push({
          ms,
          service: "knowledge-store",
          line: level(
            "INFO",
            "api.routes",
            `POST /smart-search 200 query="${truncate(a.query, 60)}" categories=${a.categories?.length ? a.categories.join(",") : "all"} hits=${a.hits} duration_ms=${a.durationMs}`
          ),
        });
        break;
      case "session.login":
        out.push({ ms, service: "mas", line: level("INFO", "auth.routes", `Login succeeded user=${a.actor} role=${a.role}`) });
        break;
      case "session.role_switched":
        out.push({ ms, service: "mas", line: level("INFO", "auth.routes", `Role changed user=${a.actor} from=${a.from} to=${a.to}`) });
        break;
      case "conversation.created":
        out.push({ ms, service: "mas", line: level("INFO", "conversations.routes", `Conversation created id=${a.conversationId} name="${truncate(a.name, 40)}" owner=${a.actor}`) });
        break;
      case "conversation.deleted":
        out.push({ ms, service: "mas", line: level("INFO", "conversations.routes", `Conversation deleted id=${a.conversationId} name="${truncate(a.name, 40)}" by=${a.actor}`) });
        break;
      case "agent.registered":
        out.push({ ms, service: "mas", line: level("INFO", "agents.routes", `Agent registered name=${a.name} id=${a.agentId} by=${a.actor}`) });
        break;
      case "agent.unregistered":
        out.push({ ms, service: "mas", line: level("WARNING", "agents.routes", `Agent unregistered name=${a.name} id=${a.agentId} by=${a.actor}`) });
        break;
      case "user.changed":
        out.push({ ms, service: "mas", line: level("INFO", "users.routes", `User ${a.username} changed: ${truncate(a.change, 60)} by=${a.actor}`) });
        break;
      default:
        break;
    }
  }
  return out;
}

/** Health checks and heartbeats on a fixed grid (aligned to absolute time). */
function baselineLines(ctx: DemoContext, fromMs: number): RawLine[] {
  const out: RawLine[] = [];
  const grid = 5 * MINUTE;
  const first = Math.ceil(fromMs / grid) * grid;
  const agents = ctx.agents.filter((a) => a.status === "active").length;
  for (let slot = first; slot <= ctx.now; slot += grid) {
    const jitter = (svc: string) => pick(`base|${svc}|${slot}`, 0, 55_000);
    const at = (svc: string) => Math.min(ctx.now, slot + jitter(svc));
    out.push(
      { ms: at("mas"), service: "mas", line: level("INFO", "uvicorn.access", `GET /health 200 duration_ms=${pick(`h|mas|${slot}`, 2, 6)}`) },
      { ms: at("ks"), service: "knowledge-store", line: level("INFO", "uvicorn.access", `GET /health 200 duration_ms=${pick(`h|ks|${slot}`, 2, 7)}`) },
      { ms: at("agent"), service: "agent", line: level("INFO", "agent_server.heartbeat", `Heartbeat sent to MAS agents=${agents} status=active`) }
    );
    if ((slot / grid) % 2 === 0) {
      out.push({
        ms: at("vllm"),
        service: "vllm",
        line: level("INFO", "vllm.metrics", "Avg prompt throughput: 0.0 tokens/s, Avg generation throughput: 0.0 tokens/s, Running: 0 reqs, Waiting: 0 reqs"),
      });
    }
  }
  return out;
}

export function buildLogLines(ctx: DemoContext, fromMs: number): RawLine[] {
  const lines: RawLine[] = [...baselineLines(ctx, fromMs), ...otherLines(ctx)];
  for (const run of collectRuns(ctx)) lines.push(...runLines(run, ctx.actions));
  return lines.filter((l) => l.ms >= fromMs && l.ms <= ctx.now);
}

function toEntries(lines: RawLine[]): LogEntry[] {
  // Oldest first, so lines of the same millisecond get increasing nanoseconds (unique tsNs).
  const sorted = lines
    .map((l, i) => ({ l, i }))
    .sort((a, b) => a.l.ms - b.l.ms || a.i - b.i);
  const seen = new Map<number, number>();
  return sorted.map(({ l }) => {
    const seq = seen.get(l.ms) ?? 0;
    seen.set(l.ms, seq + 1);
    return {
      tsNs: `${l.ms}${String(seq).padStart(6, "0")}`,
      ts: isoOf(l.ms),
      service: l.service,
      container: l.service,
      line: l.line,
    };
  });
}

export const logsProvider: DemoLogsProvider = {
  services() {
    return [...LOG_SERVICES];
  },
  query(params: LogQueryParams, ctx: DemoContext): LogEntry[] {
    const fromMs = ctx.now - parseSince(params.since);
    const limit = Math.min(1000, Math.max(1, params.limit ?? 200));
    const needle = params.search?.trim().toLowerCase();
    return toEntries(buildLogLines(ctx, fromMs))
      .filter((e) => !params.service || e.service === params.service)
      .filter((e) => !needle || e.line.toLowerCase().includes(needle))
      .reverse()
      .slice(0, limit);
  },
};
