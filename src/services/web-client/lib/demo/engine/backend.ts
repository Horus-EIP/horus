/**
 * The in-browser fake backend. Each handler mirrors one real endpoint the web
 * client calls (MAS through /api/orchestrator, the knowledge store, and the
 * /api/logs|metrics|traces|monitoring|health route handlers), including the
 * RBAC answers (401 / 403) the real services give.
 */
import { getDemoDataset, getDemoProviders } from "@/lib/demo/registry";
import type { DemoDocument, DemoRole, DemoUser } from "@/lib/demo/types";
import {
  DEMO_SESSION_TOKEN,
  currentRole,
  currentUser,
  demoContext,
  getState,
  mutate,
  pushAction,
} from "@/lib/demo/engine/state";
import { cancelTask, startTask } from "@/lib/demo/engine/playback";
import { wordsOf } from "@/lib/demo/engine/matcher";

export interface DemoRequest {
  method: string;
  /** Path relative to the service, e.g. "/tasks/list" for MAS. */
  path: string;
  query: URLSearchParams;
  body: unknown;
}

export interface DemoResponse {
  status: number;
  body: unknown;
}

const ok = (body: unknown): DemoResponse => ({ status: 200, body });
const err = (status: number, detail: string): DemoResponse => ({ status, body: { detail, error: detail } });
const UNAUTHENTICATED = () => err(401, "Not authenticated");
const FORBIDDEN = () => err(403, "You do not have permission for this action. (demo: switch role in the demo bar)");

function nowIso(): string {
  return new Date().toISOString();
}

function asRecord(body: unknown): Record<string, unknown> {
  return body && typeof body === "object" ? (body as Record<string, unknown>) : {};
}

function requireRole(roles: DemoRole[]): DemoResponse | null {
  const role = currentRole();
  if (!role) return UNAUTHENTICATED();
  return roles.includes(role) ? null : FORBIDDEN();
}

function publicUser(u: DemoUser) {
  return { id: u.id, username: u.username, role: u.role, is_active: u.is_active };
}

/* ------------------------------------------------------------------ */
/* MAS (/api/orchestrator/*)                                            */
/* ------------------------------------------------------------------ */

export function handleMas(req: DemoRequest): DemoResponse {
  const { method, path } = req;
  const body = asRecord(req.body);
  const seg = path.split("/").filter(Boolean);

  // --- auth (no session needed) ---
  if (method === "POST" && path === "/auth/token") {
    const form = req.body instanceof URLSearchParams ? req.body : new URLSearchParams(String(req.body ?? ""));
    const username = (form.get("username") ?? "").trim();
    const user = getState().users.find((u) => u.username === username);
    if (!user || !user.is_active) {
      return err(401, "Demo: unknown or disabled account. Use horus.user, horus.manager or horus.admin (any password).");
    }
    mutate((s) => {
      s.loggedIn = true;
      s.username = user.username;
      pushAction(s, { kind: "session.login", at: nowIso(), actor: user.username, role: user.role });
    });
    return ok({ access_token: DEMO_SESSION_TOKEN, token_type: "bearer" });
  }
  if (method === "POST" && path === "/auth/register") {
    const username = String(body.username ?? "").trim();
    if (!username) return err(422, "Username is required.");
    if (getState().users.some((u) => u.username === username)) return err(400, "Username already registered");
    const created = mutate((s) => {
      const u: DemoUser = { id: s.next.user++, username, role: "user", is_active: true };
      s.users.push(u);
      pushAction(s, { kind: "user.changed", at: nowIso(), actor: s.loggedIn ? s.username : username, username, change: "created" });
      return u;
    });
    return ok(publicUser(created));
  }
  if (method === "POST" && path === "/auth/logout") {
    mutate((s) => {
      s.loggedIn = false;
    });
    return ok({ message: "Logged out" });
  }
  if (method === "GET" && path === "/system/ai") {
    return ok({ mode: "unknown", model: "demo (scripted, no model)", server: null, simulated: true, monitoring: "on" });
  }

  const me = currentUser();
  if (!me) return UNAUTHENTICATED();
  const isStaff = me.role === "admin" || me.role === "manager";

  // --- users ---
  if (seg[0] === "users") {
    if (method === "GET" && path === "/users/me") return ok(publicUser(me));
    if (method === "POST" && seg[1] === "me") return ok({ message: "Demo: account changes are simulated." });
    const denied = requireRole(["admin"]);
    if (denied) return denied;
    if (method === "GET" && path === "/users/users_list") return ok(getState().users.map(publicUser));
    if (method === "GET" && seg[1] === "user_details") {
      const u = getState().users.find((x) => x.id === Number(seg[2]));
      return u ? ok(publicUser(u)) : err(404, "User not found");
    }
    if (method === "POST" && path === "/users/update_role") {
      const role = String(body.new_role) as DemoRole;
      if (!["admin", "manager", "user"].includes(role)) return err(422, "Invalid role");
      return mutate((s) => {
        const u = s.users.find((x) => x.username === String(body.user_id));
        if (!u) return err(404, "User not found");
        u.role = role;
        pushAction(s, { kind: "user.changed", at: nowIso(), actor: me.username, username: u.username, change: `role=${role}` });
        return ok({ message: "Role updated" });
      });
    }
    if (method === "PATCH" && seg[2] === "active") {
      return mutate((s) => {
        const u = s.users.find((x) => x.id === Number(seg[1]));
        if (!u) return err(404, "User not found");
        u.is_active = Boolean(body.is_active);
        pushAction(s, { kind: "user.changed", at: nowIso(), actor: me.username, username: u.username, change: u.is_active ? "activated" : "deactivated" });
        return ok({ is_active: u.is_active });
      });
    }
    if (method === "DELETE" && seg.length === 2) {
      return mutate((s) => {
        const u = s.users.find((x) => x.id === Number(seg[1]));
        if (!u) return err(404, "User not found");
        if (u.username === me.username) return err(400, "Demo: you cannot delete the persona you are using.");
        s.users = s.users.filter((x) => x.id !== u.id);
        pushAction(s, { kind: "user.changed", at: nowIso(), actor: me.username, username: u.username, change: "deleted" });
        return ok({ message: "User deleted", username: u.username });
      });
    }
  }

  // --- agents ---
  if (seg[0] === "agents") {
    if (method === "GET" && path === "/agents/details") return ok(getState().agents);
    if (method === "GET" && seg[1] === "details") {
      const a = getState().agents.find((x) => x.id === seg[2]);
      return a ? ok(a) : err(404, "Agent not found");
    }
    if (method === "POST" && path === "/agents/register") {
      const denied = requireRole(["admin"]);
      if (denied) return denied;
      const name = String(body.name ?? "").trim();
      if (!name) return err(422, "Name is required.");
      return mutate((s) => {
        const id = `6f1c2a10-${String(Date.now()).slice(-4)}-4a1e-9d10-${String(s.agents.length + 1).padStart(12, "0")}`;
        s.agents.push({
          id,
          name,
          skills: Array.isArray(body.skills) ? body.skills.map(String) : [],
          status: "active",
          description: String(body.description ?? ""),
          created_at: nowIso(),
          last_heartbeat: nowIso(),
        });
        pushAction(s, { kind: "agent.registered", at: nowIso(), actor: me.username, agentId: id, name });
        return ok({ message: "Agent registered", agent_id: id, api_key: "demo-simulated-key-not-real" });
      });
    }
    if (method === "POST" && seg[1] === "regenerate-key") {
      const denied = requireRole(["admin"]);
      if (denied) return denied;
      return ok({ message: "API key regenerated", agent_id: seg[2], api_key: "demo-simulated-key-not-real" });
    }
    if (method === "DELETE" && seg[1] === "unregister") {
      const denied = requireRole(["admin", "manager"]);
      if (denied) return denied;
      return mutate((s) => {
        const a = s.agents.find((x) => x.id === seg[2]);
        if (!a) return err(404, "Agent not found");
        s.agents = s.agents.filter((x) => x.id !== a.id);
        pushAction(s, { kind: "agent.unregistered", at: nowIso(), actor: me.username, agentId: a.id, name: a.name });
        return ok({ message: "Agent unregistered" });
      });
    }
  }

  // --- conversations ---
  if (seg[0] === "conversations") {
    if (method === "GET" && path === "/conversations/get-conversations") {
      const list = getState().conversations.filter((c) => isStaff || c.owner_username === me.username);
      return ok([...list].sort((a, b) => Date.parse(b.modified_at) - Date.parse(a.modified_at)));
    }
    if (method === "POST" && path === "/conversations/create-conversation") {
      return mutate((s) => {
        const id = s.next.conversation++;
        const name = String(body.name ?? `Chat ${id}`).slice(0, 120);
        s.conversations.push({ id, name, owner_username: me.username, created_at: nowIso(), modified_at: nowIso() });
        s.messages[String(id)] = [];
        pushAction(s, { kind: "conversation.created", at: nowIso(), actor: me.username, conversationId: id, name });
        return ok({ conversation_id: String(id) });
      });
    }
    if (method === "GET" && seg[1] === "get_history") {
      const conv = getState().conversations.find((c) => c.id === Number(seg[2]));
      if (!conv) return err(404, "Conversation not found");
      if (!isStaff && conv.owner_username !== me.username) return FORBIDDEN();
      return ok(getState().messages[String(conv.id)] ?? []);
    }
    if (method === "DELETE" && seg[1] === "delete-conversation") {
      return mutate((s) => {
        const conv = s.conversations.find((c) => c.id === Number(seg[2]));
        if (!conv) return err(404, "Conversation not found");
        if (!isStaff && conv.owner_username !== me.username) return FORBIDDEN();
        s.conversations = s.conversations.filter((c) => c.id !== conv.id);
        delete s.messages[String(conv.id)];
        pushAction(s, { kind: "conversation.deleted", at: nowIso(), actor: me.username, conversationId: conv.id, name: conv.name });
        return ok({ message: "Conversation deleted" });
      });
    }
  }

  // --- tasks ---
  if (seg[0] === "tasks") {
    const s = getState();
    if (method === "POST" && path === "/tasks/new_task") {
      const demand = String(body.demand ?? "").trim();
      if (!demand) return err(422, "Demand is required.");
      const conversationId = body.conversation_id ? Number(body.conversation_id) : null;
      if (conversationId !== null && !s.conversations.some((c) => c.id === conversationId)) {
        return err(404, "Conversation not found");
      }
      const task = startTask({
        demand,
        conversationId,
        skills: Array.isArray(body.skills_required) ? body.skills_required.map(String) : [],
        agentId: typeof body.agent_id === "string" ? body.agent_id : undefined,
      });
      return ok({ task_id: task.id, status: "queued", conversation_id: conversationId });
    }
    if (method === "POST" && path === "/tasks/suggest-skills") {
      const words = new Set(wordsOf(String(body.demand ?? "")));
      const topK = Number(body.top_k ?? 3);
      const suggestions = s.agents
        .flatMap((a) =>
          a.skills.map((skill) => {
            const parts = skill.split("_");
            const hits = parts.filter((p) => words.has(p)).length;
            return { skill, score: Number((hits / parts.length).toFixed(2)), agent_id: a.id, agent_name: a.name };
          })
        )
        .filter((x) => x.score > 0)
        .sort((a, b) => b.score - a.score)
        .slice(0, topK);
      return ok({ suggestions });
    }
    if (method === "GET" && path === "/tasks/stats/queue") return ok(queueStats());
    if (method === "GET" && path === "/tasks/list") return ok(s.tasks.map(taskSummary));
    if (method === "GET" && seg[1] === "conversation" && seg[3] === "running") {
      const cid = Number(seg[2]);
      return ok(s.tasks.filter((t) => t.conversation_id === cid && ["queued", "pending", "running"].includes(t.status)).map(taskSummary));
    }
    if (method === "PATCH" && seg[2] === "cancel") {
      const denied = s.tasks.find((t) => t.id === seg[1]) ? null : err(404, "Task not found");
      if (denied) return denied;
      cancelTask(seg[1]);
      return ok({ message: "Task cancelled" });
    }
    if (method === "GET" && seg.length === 3 && seg[2] === "events") {
      const events = s.events[seg[1]];
      const task = s.tasks.find((t) => t.id === seg[1]);
      if (!task) return err(404, "Task not found");
      const since = Number(req.query.get("since") ?? 0);
      const list = (events ?? []).filter((e) => e.seq > since);
      return ok({ task_id: task.id, status: task.status, since, events: list, last_seq: list.at(-1)?.seq ?? since, has_more: false });
    }
    if (method === "GET" && seg.length === 2) {
      const task = s.tasks.find((t) => t.id === seg[1]);
      if (!task) return err(404, "Task not found");
      // The turns of this task only: from its question to its answer.
      const from = Date.parse(task.created_at) - 1000;
      const to = task.completed_at ? Date.parse(task.completed_at) + 1000 : Infinity;
      const history = (task.conversation_id !== null ? s.messages[String(task.conversation_id)] ?? [] : []).filter(
        (m) => Date.parse(m.created_at) >= from && Date.parse(m.created_at) <= to
      );
      return ok({
        task_id: task.id,
        status: task.status,
        agent_id: task.agent_id,
        conversation_id: task.conversation_id ?? 0,
        query: task.query,
        skills_required: task.skills_required,
        created_at: task.created_at,
        completed_at: task.completed_at,
        result: task.status === "completed" || task.status === "cancelled" ? task.result : undefined,
        sources: task.status === "completed" ? task.sources : undefined,
        ai_provider: "mock",
        history: history.map((m) => ({ role: m.role, message: m.content, timestamp: m.created_at })),
        subtasks: task.subtasks ?? [],
      });
    }
  }

  if (method === "GET" && path === "/analytics/overview") {
    const agents = getState().agents;
    const active = agents.filter((a) => a.status === "active").length;
    return ok({
      generated_at: nowIso(),
      agents: { total: agents.length, active, inactive: agents.length - active },
      tasks: queueStats(),
    });
  }

  if (path === "/license/status" && method === "GET") {
    const denied = requireRole(["admin"]);
    if (denied) return denied;
    const now = Date.now();
    return ok({
      site_id: "demo-site",
      state: "valid",
      reason: null,
      active_user_count: getState().users.filter((u) => u.is_active).length,
      is_capped: false,
      license: {
        license_id: "DEMO-LICENSE",
        license_type: "demo",
        customer_id: "fincorp-demo",
        customer_name: "FinCorp (demo)",
        site_ids: ["demo-site"],
        tier: "demo",
        user_cap: 25,
        issued_at: new Date(now - 30 * 864e5).toISOString(),
        valid_from: new Date(now - 30 * 864e5).toISOString(),
        valid_until: new Date(now + 335 * 864e5).toISOString(),
        grace_days: 14,
        features: ["chat", "knowledge_store", "observability"],
      },
    });
  }
  if (path === "/license/upload") return err(400, "Demo: licence upload is disabled in the public demo.");

  return err(404, `Demo: ${method} ${path} is not simulated.`);
}

function queueStats() {
  const tasks = getState().tasks;
  const count = (...statuses: string[]) => tasks.filter((t) => statuses.includes(t.status)).length;
  return {
    queued: count("queued"),
    pending: count("pending"),
    running: count("running"),
    completed: count("completed"),
    failed: count("failed"),
    cancelled: count("cancelled"),
    total: tasks.length,
  };
}

function taskSummary(t: ReturnType<typeof getState>["tasks"][number]) {
  return {
    id: t.id,
    status: t.status,
    agent_id: t.agent_id,
    conversation_id: t.conversation_id,
    query: t.query,
    skills_required: t.skills_required,
    created_at: t.created_at,
    updated_at: t.updated_at,
    completed_at: t.completed_at,
    parent_task_id: null,
  };
}

/* ------------------------------------------------------------------ */
/* Knowledge store                                                      */
/* ------------------------------------------------------------------ */

function listedDocument(d: DemoDocument) {
  return {
    id: d.id,
    title: d.title,
    date: d.date,
    size: d.size,
    summary: d.summary,
    excerpt: d.excerpt,
    category: d.category,
    document_type: d.document_type,
    confidence_score: d.confidence_score,
  };
}

export function handleKnowledgeStore(req: DemoRequest): DemoResponse {
  const { method, path } = req;
  if (!currentUser()) return UNAUTHENTICATED();
  if (method === "GET" && path === "/file") return ok({ documents: getState().documents.map(listedDocument) });
  if (method === "GET" && path === "/categories") {
    const counts = new Map<string, number>();
    getState().documents.forEach((d) => counts.set(d.category, (counts.get(d.category) ?? 0) + 1));
    return ok({ categories: [...counts].map(([category, count]) => ({ category, count })) });
  }
  if (method === "POST" && path === "/smart-search") {
    const request = asRecord(req.body);
    const started = performance.now();
    const hits = getDemoProviders().search.search(
      {
        query: String(request.query ?? ""),
        n_results: typeof request.n_results === "number" ? request.n_results : 10,
        categories: Array.isArray(request.categories) ? request.categories.map(String) : undefined,
      },
      demoContext()
    );
    mutate((s) =>
      pushAction(s, {
        kind: "search.run",
        at: nowIso(),
        actor: s.username,
        query: String(request.query ?? ""),
        categories: Array.isArray(request.categories) ? request.categories.map(String) : undefined,
        hits: hits.length,
        durationMs: Math.max(12, Math.round(performance.now() - started) + 40),
      })
    );
    return ok({
      results: {
        ids: hits.map((h) => h.id ?? ""),
        documents: hits.map((h) => h.content),
        metadatas: hits.map((h) => h.metadata),
        distances: hits.map((h) => h.distance ?? 0),
      },
    });
  }
  if (method === "DELETE") {
    const id = decodeURIComponent(path.replace(/^\//, ""));
    return mutate((s) => {
      const d = s.documents.find((x) => x.id === id);
      if (!d) return err(404, "Document not found");
      s.documents = s.documents.filter((x) => x.id !== id);
      pushAction(s, { kind: "document.deleted", at: nowIso(), actor: s.username, documentId: d.id, title: d.title });
      return ok({ message: "Deleted" });
    });
  }
  return err(404, `Demo: ${method} ${path} is not simulated.`);
}

function readText(file: File): Promise<string> {
  if (typeof file.text === "function") return file.text().catch(() => "");
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(typeof reader.result === "string" ? reader.result : "");
    reader.onerror = () => resolve("");
    reader.readAsText(file);
  });
}

/** Store files the tester "uploaded". They never leave the browser. */
export async function storeUploadedFiles(files: File[]): Promise<{ filename: string; doc_id?: string; error?: string }[]> {
  const results: { filename: string; doc_id?: string; error?: string }[] = [];
  for (const file of files) {
    const text = await readText(file);
    const known = getDemoDataset().knownUploads[file.name.toLowerCase()];
    let knownId: string | undefined;
    let analysis: Omit<DemoDocument, "id" | "title" | "size" | "date" | "uploadedInBrowser">;
    if (known) {
      const { id: preferredId, title: knownTitle, ...rest } = known;
      void knownTitle;
      knownId = preferredId;
      // The tester's own file text is what search reads; fall back to the corpus copy.
      analysis = { ...rest, content: text.trim() ? text : rest.content };
    } else {
      analysis = getDemoProviders().uploadAnalyzer.analyze({ name: file.name, size: file.size, text }, demoContext());
    }
    const id = mutate((s) => {
      // A known corpus file takes its own id (scenario sources point at it), when free.
      const docId =
        knownId && !s.documents.some((d) => d.id === knownId) ? knownId : `doc-upload-${s.next.document++}`;
      const doc: DemoDocument = {
        ...analysis,
        summary: `Demo upload, kept in this browser only. ${analysis.summary}`,
        title: file.name,
        id: docId,
        size: file.size,
        date: nowIso().slice(0, 10),
        uploadedInBrowser: true,
      };
      s.documents.push(doc);
      pushAction(s, { kind: "document.uploaded", at: nowIso(), actor: s.username, documentId: docId, title: file.name, category: doc.category, size: file.size });
      return docId;
    });
    results.push({ filename: file.name, doc_id: id });
  }
  return results;
}

/* ------------------------------------------------------------------ */
/* Same-origin route handlers (/api/logs, /api/metrics, …)              */
/* ------------------------------------------------------------------ */

export function handleRouteHandler(req: DemoRequest): DemoResponse {
  const { path, query } = req;
  if (path === "/api/health") return ok({ status: "healthy", demo: true });
  if (path === "/api/monitoring") return ok({ monitoring: "on" });
  const role = currentRole();
  if (!role) return { status: 401, body: { error: "Session expired. Please sign in again." } };
  if (role !== "admin") return { status: 403, body: { error: "Admin role required." } };
  const ctx = demoContext();
  const providers = getDemoProviders();
  if (path === "/api/logs") {
    if (query.get("resource") === "services") return ok({ services: providers.logs.services(ctx) });
    return ok({
      entries: providers.logs.query(
        {
          service: query.get("service") ?? undefined,
          search: query.get("search") ?? undefined,
          since: query.get("since") ?? undefined,
          limit: query.get("limit") ? Number(query.get("limit")) : undefined,
        },
        ctx
      ),
    });
  }
  if (path === "/api/metrics") {
    if (query.get("resource") === "targets") return ok({ targets: providers.metrics.targets(ctx) });
    return ok({
      series: providers.metrics.query(
        { query: query.get("query") ?? "", since: query.get("since") ?? undefined, nameLabel: query.get("nameLabel") ?? undefined },
        ctx
      ),
    });
  }
  if (path === "/api/traces") {
    if (query.get("resource") === "trace") {
      const detail = providers.traces.detail(query.get("id") ?? "", ctx);
      return detail ? ok(detail) : { status: 404, body: { error: "Trace not found." } };
    }
    return ok({
      traces: providers.traces.search(
        {
          service: query.get("service") ?? undefined,
          since: query.get("since") ?? undefined,
          limit: query.get("limit") ? Number(query.get("limit")) : undefined,
        },
        ctx
      ),
    });
  }
  return { status: 404, body: { error: "Not simulated in the demo." } };
}
