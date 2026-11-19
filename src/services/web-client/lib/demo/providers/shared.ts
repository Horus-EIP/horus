/**
 * Helpers shared by the demo observability providers (logs, metrics, traces).
 *
 * Everything here is a pure function of a `DemoContext`: no Math.random, no
 * Date.now (time comes from `ctx.now`), no Node APIs. Pseudo-randomness is a
 * seeded hash of stable strings (action times, task and document ids).
 *
 * The three providers must agree with each other (a played question shows up
 * in the logs, as a trace and as a metrics bump with the same timings), so
 * they all read the same "runs" and "timelines" built here.
 */
import type { DemoAction, DemoContext, DemoSource } from "@/lib/demo/types";

export const SECOND = 1_000;
export const MINUTE = 60 * SECOND;
export const HOUR = 60 * MINUTE;
export const DAY = 24 * HOUR;

/* ------------------------------ determinism ------------------------------ */

/** 32-bit FNV-1a hash of a string. */
export function hashStr(text: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h >>> 0;
}

/** Small deterministic generator (mulberry32) seeded from a string. */
export function seededRandom(seed: string): () => number {
  let a = hashStr(seed);
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Deterministic integer in [min, max] for a seed. */
export function pick(seed: string, min: number, max: number): number {
  return min + Math.floor(seededRandom(seed)() * (max - min + 1));
}

/** Deterministic lowercase hex string of `len` characters for a seed. */
export function hexId(seed: string, len: number): string {
  const rnd = seededRandom(seed);
  let out = "";
  while (out.length < len) out += Math.floor(rnd() * 0xffffffff).toString(16).padStart(8, "0");
  return out.slice(0, len);
}

/* --------------------------------- windows -------------------------------- */

/** "15m" | "1h" | "6h" | "24h" (also "30s", "2d") to milliseconds; default 1h. */
export function parseSince(since: string | undefined, fallbackMs: number = HOUR): number {
  const match = /^(\d+)\s*([smhd])$/i.exec((since ?? "").trim());
  if (!match) return fallbackMs;
  const n = Number(match[1]);
  const unit = { s: SECOND, m: MINUTE, h: HOUR, d: DAY }[match[2].toLowerCase() as "s" | "m" | "h" | "d"];
  return n * unit;
}

export function isoOf(ms: number): string {
  return new Date(ms).toISOString();
}

/* ---------------------------------- runs ---------------------------------- */

/** Fixed hand-off costs between the hops of a question (ms). */
export const PUBLISH_MS = 6;
export const PICKUP_MS = 8;
export const WRAP_MS = 10;

export interface Run {
  taskId: string;
  /** Epoch ms of `question.asked` / `task.created` (or the seeded task's creation). */
  startMs: number;
  actor: string;
  question: string;
  scenarioId: string | null;
  conversationId: number | null;
  agentName: string;
  skill: string;
  method: "llm" | "skill_match" | "direct";
  routingMs: number;
  retrievalMs: number;
  modelMs: number;
  /** Total wall time: routing + hand-offs + retrieval + model + wrap-up. */
  totalMs: number;
  hits: number;
  sources: DemoSource[];
  prompt: number;
  generated: number;
  status: "completed" | "failed" | "cancelled" | "running";
  /** Seeded (from a dataset task) rather than played in this session. */
  seeded: boolean;
}

function at(action: DemoAction): number {
  const t = Date.parse(action.at);
  return Number.isFinite(t) ? t : 0;
}

function skeleton(taskId: string, startMs: number, actor: string, question: string): Run {
  return {
    taskId,
    startMs,
    actor,
    question,
    scenarioId: null,
    conversationId: null,
    agentName: "General-Assistant",
    skill: "knowledge_retrieval",
    method: "skill_match",
    routingMs: 0,
    retrievalMs: 0,
    modelMs: 0,
    totalMs: 0,
    hits: 0,
    sources: [],
    prompt: 0,
    generated: 0,
    status: "running",
    seeded: false,
  };
}

/** Derives routing / retrieval / model times and the total from what is known. */
function finishRun(run: Run, finishedMs: number | null, opts: { routing?: number; retrieval?: number }): Run {
  const seed = `${run.taskId}|${run.startMs}`;
  const routingMs = Math.max(100, opts.routing ?? pick(`${seed}|route`, 140, 380));
  const retrievalMs = Math.max(90, opts.retrieval ?? pick(`${seed}|retr`, 95, 240));
  const fixed = routingMs + PUBLISH_MS + PICKUP_MS + retrievalMs + WRAP_MS;
  const modelMs = Math.max(250, finishedMs === null ? pick(`${seed}|model`, 1600, 2600) : finishedMs - fixed);
  return { ...run, routingMs, retrievalMs, modelMs, totalMs: fixed + modelMs };
}

/**
 * One Run per question or task: built from the action log, plus the dataset
 * tasks that have no actions (so a fresh demo still shows seeded history even
 * if the engine does not replay them into the log).
 */
export function collectRuns(ctx: DemoContext): Run[] {
  const runs = new Map<string, Run>();
  const extras = new Map<string, { routing?: number; retrieval?: number; finished?: number }>();

  for (const a of ctx.actions) {
    if (a.kind === "question.asked") {
      const r = skeleton(a.taskId, at(a), a.actor, a.question);
      r.scenarioId = a.scenarioId;
      r.conversationId = a.conversationId;
      runs.set(a.taskId, r);
    } else if (a.kind === "task.created" && !runs.has(a.taskId)) {
      const r = skeleton(a.taskId, at(a), a.actor, a.query);
      r.skill = a.skills[0] ?? r.skill;
      runs.set(a.taskId, r);
    }
  }
  for (const a of ctx.actions) {
    if (!("taskId" in a)) continue;
    const run = runs.get(a.taskId);
    if (!run) continue;
    const ex = extras.get(a.taskId) ?? {};
    extras.set(a.taskId, ex);
    switch (a.kind) {
      case "task.routed":
        run.agentName = a.agentName;
        run.skill = a.skill;
        run.method = a.method;
        ex.routing = a.durationMs;
        break;
      case "retrieval.done":
        run.hits = a.hits;
        run.sources = a.sources;
        ex.retrieval = a.durationMs;
        break;
      case "tokens.used":
        // The engine can report the same call twice; the last report wins.
        run.prompt = a.prompt;
        run.generated = a.generated;
        break;
      case "task.finished":
        run.status = a.status;
        ex.finished = a.durationMs;
        break;
      default:
        break;
    }
  }
  const out: Run[] = [];
  for (const run of runs.values()) {
    const ex = extras.get(run.taskId) ?? {};
    const seed = `${run.taskId}|${run.startMs}`;
    const done = run.status !== "running";
    const sized = finishRun(run, done ? (ex.finished ?? null) : null, { routing: ex.routing, retrieval: ex.retrieval });
    if (sized.prompt === 0 && done) {
      sized.prompt = pick(`${seed}|prompt`, 900, 2100);
      sized.generated = pick(`${seed}|gen`, 60, 260);
    }
    out.push(sized);
  }

  for (const task of ctx.tasks) {
    if (runs.has(task.id)) continue;
    if (!["completed", "failed", "cancelled"].includes(task.status)) continue;
    const startMs = Date.parse(task.created_at);
    if (!Number.isFinite(startMs)) continue;
    const seed = `${task.id}|${startMs}`;
    const agent = ctx.agents.find((x) => x.id === task.agent_id);
    const base = skeleton(task.id, startMs, "horus.user", task.query);
    base.agentName = agent?.name ?? "General-Assistant";
    base.skill = task.skills_required[0] ?? base.skill;
    base.conversationId = task.conversation_id;
    base.scenarioId = task.scenarioId ?? null;
    base.status = task.status as Run["status"];
    base.sources = task.sources ?? [];
    base.hits = base.sources.length * 2;
    base.seeded = true;
    const sized = finishRun(base, null, {});
    sized.prompt = pick(`${seed}|prompt`, 900, 2100);
    sized.generated = pick(`${seed}|gen`, 60, 260);
    out.push(sized);
  }
  return out.sort((x, y) => x.startMs - y.startMs || x.taskId.localeCompare(y.taskId));
}

/* -------------------------------- timelines -------------------------------- */

/** Offsets (ms from `run.startMs`) of the hops, shared by logs and traces. */
export interface RunTimeline {
  routeEnd: number;
  publishAt: number;
  processStart: number;
  retrieveStart: number;
  retrieveEnd: number;
  modelStart: number;
  modelEnd: number;
  processEnd: number;
  total: number;
}

export function runTimeline(run: Run): RunTimeline {
  const routeEnd = run.routingMs;
  const publishAt = routeEnd;
  const processStart = routeEnd + PUBLISH_MS + 2;
  const retrieveStart = routeEnd + 10;
  const retrieveEnd = retrieveStart + run.retrievalMs;
  const modelStart = retrieveEnd + 2;
  const modelEnd = modelStart + run.modelMs;
  const total = run.totalMs;
  return {
    routeEnd,
    publishAt,
    processStart,
    retrieveStart,
    retrieveEnd,
    modelStart,
    modelEnd,
    processEnd: total - 8,
    total,
  };
}

export function truncate(text: string, max: number): string {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length > max ? `${flat.slice(0, max - 3)}...` : flat;
}

/** The latest action time, or 0. Handy for "since first action" checks. */
export function firstActionMs(ctx: DemoContext): number {
  return ctx.actions.length ? at(ctx.actions[0]) : ctx.now;
}

export function actionMs(action: DemoAction): number {
  return at(action);
}
