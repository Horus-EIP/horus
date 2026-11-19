/**
 * Demo state: the whole fake backend's data, in memory and mirrored to
 * localStorage so a reload keeps what the tester did. "Reset demo" rebuilds it
 * from the registered dataset.
 */
import { demoDatasetVersion, getDemoDataset } from "@/lib/demo/registry";
import { DEMO_TASK_POOL_SIZE, demoTaskId } from "@/lib/demo/task-ids";
import type {
  DemoAction,
  DemoAgent,
  DemoContext,
  DemoConversation,
  DemoDocument,
  DemoHistoryMessage,
  DemoRole,
  DemoTask,
  DemoUser,
} from "@/lib/demo/types";
import type { TaskEvent } from "@/lib/types";

export const DEMO_STATE_KEY = "horus-demo-state-v1";
/** Non-secret marker the real client stores as its "token" in demo mode. */
export const DEMO_SESSION_TOKEN = "demo-session";
export const DEFAULT_PERSONA = "horus.user";

export interface StoredMessage extends DemoHistoryMessage {
  id: number;
}

export interface DemoState {
  version: 1;
  /** Fingerprint of the registered dataset; a new build with other data resets the state. */
  datasetHash: string;
  /** Epoch ms of the last reset. */
  resetAt: number;
  loggedIn: boolean;
  username: string;
  users: DemoUser[];
  agents: DemoAgent[];
  documents: DemoDocument[];
  conversations: DemoConversation[];
  messages: Record<string, StoredMessage[]>;
  tasks: DemoTask[];
  /** Persisted task frames, served by GET /tasks/{id}/events and replayed after a reload. */
  events: Record<string, TaskEvent[]>;
  actions: DemoAction[];
  next: { conversation: number; message: number; task: number; document: number; user: number };
}

const MAX_ACTIONS = 2000;

/**
 * Revision of the stored state, written next to it on every save. Several tabs
 * share one localStorage: before reading or changing its in-memory copy, a tab
 * adopts the stored state when another tab saved since (the revision differs),
 * and every change is saved at once. So a tab never writes a stale copy over
 * another tab's work.
 */
export const DEMO_STATE_REV_KEY = "horus-demo-state-v1-rev";

let state: DemoState | null = null;
const listeners = new Set<() => void>();
let knownRev: string | null = null;
let saves = 0;
const TAB_ID = Math.random().toString(36).slice(2, 8);

function storedRev(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(DEMO_STATE_REV_KEY);
  } catch {
    return null;
  }
}

/** Adopt the state another tab saved, if any. True when the state changed. */
export function syncFromOtherTabs(): boolean {
  const rev = storedRev();
  if (rev === null || rev === knownRev) return false;
  knownRev = rev;
  const loaded = loadState();
  if (!loaded) return false;
  state = loaded;
  return true;
}

export function getState(): DemoState {
  if (!state) {
    state = loadState() ?? buildInitialState(Date.now());
    knownRev = storedRev();
  } else {
    syncFromOtherTabs();
  }
  return state;
}

/** Apply a change on the latest state (this tab's or another tab's), save it, notify listeners. */
export function mutate<T>(change: (s: DemoState) => T): T {
  const result = change(getState());
  saveNow();
  listeners.forEach((listener) => listener());
  return result;
}

/** Called on the window `storage` event: refresh listeners when another tab saved. */
export function onOtherTabSaved(key: string | null): void {
  if (key !== DEMO_STATE_REV_KEY && key !== null) return;
  if (syncFromOtherTabs()) listeners.forEach((listener) => listener());
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function resetState(): DemoState {
  state = buildInitialState(Date.now());
  saveNow();
  listeners.forEach((listener) => listener());
  return state;
}

export function currentUser(s: DemoState = getState()): DemoUser | null {
  if (!s.loggedIn) return null;
  return s.users.find((u) => u.username === s.username) ?? null;
}

export function currentRole(s: DemoState = getState()): DemoRole | null {
  return currentUser(s)?.role ?? null;
}

export function pushAction(s: DemoState, action: DemoAction): void {
  s.actions.push(action);
  if (s.actions.length > MAX_ACTIONS) s.actions.splice(0, s.actions.length - MAX_ACTIONS);
}

export function demoContext(s: DemoState = getState()): DemoContext {
  return {
    actions: s.actions,
    documents: s.documents,
    agents: s.agents,
    tasks: s.tasks,
    now: Date.now(),
  };
}

export function allocateTaskId(s: DemoState): string {
  const n = s.next.task;
  s.next.task = n >= DEMO_TASK_POOL_SIZE ? 1 : n + 1;
  const id = demoTaskId(n);
  // The pool is finite (static pages); a recycled id replaces its old task.
  s.tasks = s.tasks.filter((t) => t.id !== id);
  delete s.events[id];
  return id;
}

function buildInitialState(now: number): DemoState {
  const data = getDemoDataset(now);
  const messages: Record<string, StoredMessage[]> = {};
  let messageId = 1;
  for (const seed of data.conversations) {
    messages[String(seed.conversation.id)] = seed.messages.map((m) => ({
      ...m,
      id: messageId++,
    }));
  }
  const maxTaskNumber = data.tasks.reduce((max, t) => {
    const n = Number(t.id.replace(/\D/g, ""));
    return Number.isFinite(n) ? Math.max(max, n) : max;
  }, 0);
  const s: DemoState = {
    version: 1,
    datasetHash: datasetFingerprint(),
    resetAt: now,
    loggedIn: true,
    username: data.users.some((u) => u.username === DEFAULT_PERSONA)
      ? DEFAULT_PERSONA
      : data.users[0]?.username ?? DEFAULT_PERSONA,
    users: data.users.map((u) => ({ ...u })),
    agents: data.agents.map((a) => ({ ...a })),
    documents: data.documents.map((d) => ({ ...d })),
    conversations: data.conversations.map((c) => ({ ...c.conversation })),
    messages,
    tasks: data.tasks.map((t) => ({ ...t })),
    events: {},
    actions: [],
    next: {
      conversation: Math.max(0, ...data.conversations.map((c) => c.conversation.id)) + 1,
      message: messageId,
      task: Math.min(maxTaskNumber + 1, DEMO_TASK_POOL_SIZE),
      document: data.documents.length + 1,
      user: Math.max(0, ...data.users.map((u) => u.id)) + 1,
    },
  };
  seedActions(s);
  return s;
}

/** Express the seeded history as actions so logs, metrics and traces show it too. */
function seedActions(s: DemoState): void {
  const data = getDemoDataset(s.resetAt);
  const byName = new Map(s.agents.map((a) => [a.id, a.name]));
  const seeded: DemoAction[] = [];
  for (const doc of s.documents) {
    seeded.push({
      kind: "document.uploaded",
      at: new Date(Date.parse(`${doc.date}T09:00:00Z`) || s.resetAt).toISOString(),
      actor: "horus.admin",
      documentId: doc.id,
      title: doc.title,
      category: doc.category,
      size: doc.size,
    });
  }
  for (const task of s.tasks) {
    const agentName = byName.get(task.agent_id) ?? "General-Assistant";
    const scenario = data.scenarios.find((sc) => sc.id === task.scenarioId);
    const start = Date.parse(task.created_at);
    const end = task.completed_at ? Date.parse(task.completed_at) : start + 2000;
    const at = (ms: number) => new Date(ms).toISOString();
    const actor = "horus.user";
    if (task.conversation_id !== null) {
      seeded.push({ kind: "question.asked", at: at(start), actor, taskId: task.id, conversationId: task.conversation_id, question: task.query, scenarioId: task.scenarioId ?? null });
    } else {
      seeded.push({ kind: "task.created", at: at(start), actor, taskId: task.id, query: task.query, skills: task.skills_required });
    }
    if (task.status === "cancelled") {
      seeded.push({ kind: "task.finished", at: at(end), actor, taskId: task.id, agentName, status: "cancelled", durationMs: end - start });
      continue;
    }
    seeded.push({ kind: "task.routed", at: at(start + 300), actor, taskId: task.id, agentName, skill: scenario?.skill ?? task.skills_required[0] ?? "knowledge_retrieval", method: task.skills_required.length ? "skill_match" : "llm", durationMs: 280 });
    seeded.push({ kind: "retrieval.done", at: at(start + 900), actor, taskId: task.id, agentName, sources: task.sources ?? [], hits: (task.sources ?? []).length * 3, durationMs: 420 });
    if (scenario) {
      seeded.push({ kind: "tokens.used", at: at(end - 100), actor, taskId: task.id, agentName, prompt: scenario.tokens.prompt, generated: scenario.tokens.generated });
    }
    seeded.push({ kind: "task.finished", at: at(end), actor, taskId: task.id, agentName, status: task.status === "failed" ? "failed" : "completed", durationMs: end - start });
  }
  seeded.push({ kind: "session.login", at: new Date(s.resetAt).toISOString(), actor: s.username, role: currentRole(s) ?? "user" });
  seeded.sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  s.actions = seeded;
}

function loadState(): DemoState | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(DEMO_STATE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as DemoState;
    return parsed && parsed.version === 1 && parsed.datasetHash === datasetFingerprint() ? parsed : null;
  } catch {
    return null;
  }
}

/** Cheap stable hash of the dataset (seed times computed at a fixed epoch). */
export function datasetFingerprint(): string {
  if (fingerprintCache !== null && fingerprintVersion === demoDatasetVersion()) return fingerprintCache;
  const text = JSON.stringify(getDemoDataset(0));
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  fingerprintCache = (h >>> 0).toString(16);
  fingerprintVersion = demoDatasetVersion();
  return fingerprintCache;
}

let fingerprintCache: string | null = null;
let fingerprintVersion = -1;

/** Tests only: forget the in-memory copy (as a fresh tab would) and the cached fingerprint. */
export function forgetInMemoryStateForTests(): void {
  state = null;
  knownRev = null;
  fingerprintCache = null;
}

/** Kept for callers (role switch, page hide): every change is already saved at once. */
export function flushState(): void {
  saveNow();
}

function saveNow(): void {
  if (typeof window === "undefined" || !state) return;
  try {
    window.localStorage.setItem(DEMO_STATE_KEY, JSON.stringify(state));
    saves += 1;
    const rev = `${Date.now().toString(36)}-${TAB_ID}-${saves}`;
    window.localStorage.setItem(DEMO_STATE_REV_KEY, rev);
    knownRev = rev;
  } catch {
    // Storage full or blocked (private window): the demo still works in memory.
  }
}
