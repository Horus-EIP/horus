/**
 * Horus demo mode: the fake-layer CONTRACT.
 *
 * Everything the in-browser fake backend serves comes from a {@link DemoDataset}
 * plus a few {@link DemoProviders}. pc1 owns the engine (lib/demo/engine/*,
 * the seams in the existing lib clients); data and providers plug in through
 * lib/demo/registry.ts. See lib/demo/README.md.
 *
 * Shapes reuse the web client's own API types so the real pages render the
 * fake data unchanged.
 */
import type { LogEntry, LogQueryParams } from "@/lib/logs/api";
import type { MetricQuery, MetricSeries, ScrapeTarget } from "@/lib/metrics/api";
import type { TraceDetail, TraceSearchParams, TraceSummary } from "@/lib/traces/api";
import type { SmartSearchHit, SmartSearchRequest } from "@/lib/knowledge-store/api";
import type { AnswerSource } from "@/lib/types";

export type { LogEntry, LogQueryParams, MetricQuery, MetricSeries, ScrapeTarget };
export type { TraceDetail, TraceSearchParams, TraceSummary, SmartSearchHit, SmartSearchRequest };

/* ------------------------------------------------------------------ */
/* Base records                                                         */
/* ------------------------------------------------------------------ */

export type DemoRole = "user" | "manager" | "admin";

/** A source chip under an answer. Same shape as the real `AnswerSource`. */
export type DemoSource = AnswerSource;

export interface DemoEntity {
  /** "person" | "amount" | "date" | "organization" | "regulation" | "system" | … */
  type: string;
  value: string;
}

/** One document in the knowledge store (seeded corpus or a browser upload). */
export interface DemoDocument {
  /** Stable id, e.g. "doc-1". Used by source chips (`/knowledge-store?doc=<id>`). */
  id: string;
  /** File name as listed, e.g. "1_Q4_2025_Financial_Report.md". */
  title: string;
  /** Auto-detected category shown in the list and the filter, e.g. "Finance". */
  category: string;
  /** e.g. "financial_report", "policy", "handbook". */
  document_type: string;
  /** ISO date (YYYY-MM-DD) shown in the list. */
  date: string;
  /** Bytes. */
  size: number;
  summary: string;
  excerpt: string;
  /** Full text when known (used by search and the detail panel). May be "". */
  content: string;
  entities?: DemoEntity[];
  confidence_score?: number;
  /** True for a file the tester "uploaded": it never left the browser. */
  uploadedInBrowser?: boolean;
}

export interface DemoAgent {
  id: string;
  name: string;
  skills: string[];
  status: "active" | "inactive";
  description: string;
  created_at: string;
  last_heartbeat: string;
}

export interface DemoUser {
  id: number;
  username: string;
  role: DemoRole;
  is_active: boolean;
}

export interface DemoConversation {
  id: number;
  name: string;
  owner_username: string;
  created_at: string;
  modified_at: string;
}

/** A persisted chat turn (what GET /conversations/get_history returns). */
export interface DemoHistoryMessage {
  role: "user" | "assistant";
  content: string;
  created_at: string;
  agent_id?: string;
  agent_name?: string;
  skill_used?: string;
  sources?: DemoSource[];
  /** "mock" makes the real UI show its "Simulated" chip. The engine sets it. */
  ai_provider?: string;
}

export type DemoTaskStatus = "pending" | "queued" | "running" | "completed" | "failed" | "cancelled";

export interface DemoSubtask {
  id: string;
  title: string;
  status: DemoTaskStatus;
  /** Agent id. */
  assignedAgent: string;
  skillsRequired?: string[];
  createdAt?: string | null;
  completedAt?: string | null;
}

export interface DemoTask {
  /** Must come from lib/demo/task-ids.ts (`demoTaskId(n)`), static export needs it. */
  id: string;
  status: DemoTaskStatus;
  /** Agent id. */
  agent_id: string;
  conversation_id: number | null;
  query: string;
  skills_required: string[];
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  result?: string;
  sources?: DemoSource[];
  subtasks?: DemoSubtask[];
  /** Scenario that produced it (played questions). */
  scenarioId?: string;
}

/* ------------------------------------------------------------------ */
/* Scripted questions: what a played question animates                  */
/* ------------------------------------------------------------------ */

/**
 * Step kinds. They map to the real `task_step` WebSocket frames the
 * thought-process card renders. "routing" is shown as the router's decision.
 */
export type DemoStepType =
  | "routing"
  | "retrieval.start"
  | "retrieval.results"
  | "reasoning.start"
  | "reasoning.done"
  | "tool.invoke"
  | "error";

export interface DemoStep {
  stepType: DemoStepType;
  title: string;
  detail?: string;
  /** Agent shown on the step chip. Defaults to the scenario's agent. */
  agentName?: string;
  /** Pause before this step appears, in ms (the animation pace). */
  delayMs: number;
  /** Free-form; `prompt_tokens` / `generated_tokens` here feed the token chip. */
  metadata?: Record<string, unknown>;
}

/** One prepared question and everything its playback shows. */
export interface DemoScenario {
  /** Stable id, e.g. "f18-q4-revenue". */
  id: string;
  /** ATP v7 reference, e.g. "F18". */
  atpRef?: string;
  /** Short label for the clickable chip. */
  label: string;
  /** Exact wording typed into the chat box when the chip is clicked. */
  question: string;
  /** Extra words for free-text matching (lowercase). */
  keywords: string[];
  /** Name of the agent that answers; must exist in `DemoDataset.agents`. */
  agentName: string;
  /** Skill shown on the answer chip, e.g. "quarterly_report_qa". */
  skill: string;
  /** How MAS handled it: routed to an agent, answered directly, or decomposed. */
  route: "agent" | "direct_answer" | "decompose";
  /** Routing / retrieval / reasoning steps, in order. */
  steps: DemoStep[];
  /** Source chips under the answer (empty for an out-of-corpus question). */
  sources: DemoSource[];
  tokens: { prompt: number; generated: number };
  /** Final answer (markdown allowed). Facts must come from the demo corpus. */
  answer: string;
  /**
   * Answer to play while SOME of `sources` are not in the knowledge store yet
   * (e.g. a file testers upload in F12): built only from the sources present.
   * The engine appends an "Upload <file> to get this source" hint for each
   * missing one. Without it, or when NO source is present, the engine plays
   * only the upload hint. Once the files are uploaded, `answer` plays.
   */
  partialAnswer?: string;
  /**
   * The sources (`doc_id`, else `title`) `partialAnswer` is written from.
   * Default: the scenario's sources that the dataset pre-loads. The partial
   * answer plays only when EXACTLY these are stored; any other subset (e.g.
   * the pre-loaded file deleted while the upload is stored) gets only the hint.
   */
  partialSources?: string[];
  /** Optional sub-tasks shown in the task view (multi-agent questions). */
  subtasks?: { agentName: string; title: string; skill: string }[];
  /** Roles that see the chip; default all. */
  roles?: DemoRole[];
}

/**
 * Analysis of a known file a tester uploads (keyed by lowercase file name in
 * `DemoDataset.knownUploads`). `id` is the document id it gets once uploaded,
 * so scenario sources that point at it (`doc_id`) light up; the engine uses it
 * when free. Size and date come from the uploaded file.
 */
export type DemoKnownUpload = Omit<DemoDocument, "id" | "size" | "date" | "uploadedInBrowser"> & { id?: string };

/** Answer used when free text matches no scenario. */
export interface DemoFallback {
  agentName: string;
  skill: string;
  /** Shown as the answer. Should say it is a demo and list what to try. */
  answer: string;
}

/* ------------------------------------------------------------------ */
/* Dataset                                                              */
/* ------------------------------------------------------------------ */

export interface DemoSeedConversation {
  conversation: DemoConversation;
  messages: DemoHistoryMessage[];
}

/** The whole scripted world the demo starts from (and "Reset demo" returns to). */
export interface DemoDataset {
  /** Documents already in the knowledge store when the demo opens. */
  documents: DemoDocument[];
  /**
   * Analysis results for files a tester may upload, keyed by lowercase file
   * name (the ATP corpus files that are not pre-loaded). Unknown names use the
   * upload analyzer.
   */
  knownUploads: Record<string, DemoKnownUpload>;
  agents: DemoAgent[];
  /** Includes the 3 demo personas horus.user / horus.manager / horus.admin. */
  users: DemoUser[];
  conversations: DemoSeedConversation[];
  tasks: DemoTask[];
  scenarios: DemoScenario[];
  fallback: DemoFallback;
}

/* ------------------------------------------------------------------ */
/* Action log: what happened in this demo session                       */
/* ------------------------------------------------------------------ */

interface ActionBase {
  /** ISO timestamp. */
  at: string;
  /** Username of the demo persona who acted. */
  actor: string;
}

/**
 * Everything the tester does is appended to the action log (persisted with
 * the demo state). The observability providers derive logs, metrics and
 * traces from it, so the monitoring pages reflect what was just played.
 * Seeded history is expressed as actions too (dataset tasks are replayed
 * into the log at reset with their own timestamps).
 */
export type DemoAction =
  | (ActionBase & { kind: "session.login"; role: DemoRole })
  | (ActionBase & { kind: "session.role_switched"; from: DemoRole; to: DemoRole })
  | (ActionBase & { kind: "conversation.created"; conversationId: number; name: string })
  | (ActionBase & { kind: "conversation.deleted"; conversationId: number; name: string })
  | (ActionBase & {
      kind: "question.asked";
      taskId: string;
      conversationId: number | null;
      question: string;
      /** null when free text matched nothing (fallback answer). */
      scenarioId: string | null;
    })
  | (ActionBase & {
      kind: "task.routed";
      taskId: string;
      agentName: string;
      skill: string;
      /** How the router decided: "llm" | "skill_match" | "direct". */
      method: "llm" | "skill_match" | "direct";
      durationMs: number;
    })
  | (ActionBase & { kind: "task.step"; taskId: string; agentName: string; step: DemoStepType; title: string })
  | (ActionBase & {
      kind: "retrieval.done";
      taskId: string;
      agentName: string;
      sources: DemoSource[];
      hits: number;
      durationMs: number;
    })
  | (ActionBase & { kind: "tokens.used"; taskId: string; agentName: string; prompt: number; generated: number })
  | (ActionBase & {
      kind: "task.finished";
      taskId: string;
      agentName: string;
      status: "completed" | "failed" | "cancelled";
      /** Wall time from question.asked to finish, ms. */
      durationMs: number;
    })
  | (ActionBase & { kind: "task.created"; taskId: string; query: string; skills: string[] })
  | (ActionBase & { kind: "document.uploaded"; documentId: string; title: string; category: string; size: number })
  | (ActionBase & { kind: "document.deleted"; documentId: string; title: string })
  | (ActionBase & { kind: "search.run"; query: string; categories?: string[]; hits: number; durationMs: number })
  | (ActionBase & { kind: "agent.registered"; agentId: string; name: string })
  | (ActionBase & { kind: "agent.unregistered"; agentId: string; name: string })
  | (ActionBase & { kind: "user.changed"; username: string; change: string });

export type DemoActionKind = DemoAction["kind"];

/* ------------------------------------------------------------------ */
/* Providers (pure functions of the current demo state)                 */
/* ------------------------------------------------------------------ */

/** Read-only view of the live demo state handed to every provider. */
export interface DemoContext {
  /** Oldest first. */
  actions: readonly DemoAction[];
  /**
   * The knowledge store as it is NOW: the pre-loaded documents plus the files
   * uploaded in this browser (with their text in `content`), minus deleted
   * ones. Search must read this, never the dataset, so uploads are found and
   * deleted files disappear (ATP F12, F13, F15).
   */
  documents: readonly DemoDocument[];
  agents: readonly DemoAgent[];
  tasks: readonly DemoTask[];
  /** Epoch ms "now" (use it instead of Date.now() so tests can pin time). */
  now: number;
}

/** GET /api/logs (page: /admin/logs). Newest first, honour service/search/since/limit. */
export interface DemoLogsProvider {
  services(ctx: DemoContext): string[];
  query(params: LogQueryParams, ctx: DemoContext): LogEntry[];
}

/** GET /api/metrics (page: /admin/metrics). `query` is the PromQL string the page sends (lib/metrics/panels.ts). */
export interface DemoMetricsProvider {
  query(params: MetricQuery, ctx: DemoContext): MetricSeries[];
  targets(ctx: DemoContext): ScrapeTarget[];
}

/** GET /api/traces (page: /admin/traces). */
export interface DemoTracesProvider {
  search(params: TraceSearchParams, ctx: DemoContext): TraceSummary[];
  detail(traceID: string, ctx: DemoContext): TraceDetail | null;
}

/** POST /smart-search on the knowledge store (page: /knowledge-store search box). */
export interface DemoSearchProvider {
  search(request: SmartSearchRequest, ctx: DemoContext): SmartSearchHit[];
}

/** What an upload of an unknown file becomes (category, summary, entities…). */
export interface DemoUploadAnalyzer {
  analyze(file: { name: string; size: number; text: string }, ctx: DemoContext): Pick<
    DemoDocument,
    "category" | "document_type" | "summary" | "excerpt" | "content" | "entities" | "confidence_score"
  >;
}

/** Picks the scenario for a typed question; null means "use the fallback". */
export interface DemoQuestionMatcher {
  match(question: string, scenarios: readonly DemoScenario[]): DemoScenario | null;
}

export interface DemoProviders {
  logs: DemoLogsProvider;
  metrics: DemoMetricsProvider;
  traces: DemoTracesProvider;
  search: DemoSearchProvider;
  uploadAnalyzer: DemoUploadAnalyzer;
  questionMatcher: DemoQuestionMatcher;
}
