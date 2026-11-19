/**
 * Plays a prepared question: turns a {@link DemoScenario} into the real task
 * frames (task_status, task_step, reasoning.delta streaming, task_complete),
 * applies them to the task on a timer, publishes them on the fake chat socket,
 * persists them for GET /tasks/{id}/events, and logs the actions the
 * monitoring providers read.
 */
import { getDemoDataset, getDemoProviders } from "@/lib/demo/registry";
import type { DemoAgent, DemoScenario, DemoStep, DemoTask } from "@/lib/demo/types";
import type { TaskEvent, TaskEventType, TaskStage } from "@/lib/types";
import { publishFrame } from "@/lib/demo/engine/socket";
import { allocateTaskId, getState, mutate, pushAction, type DemoState } from "@/lib/demo/engine/state";

interface TimedFrame {
  atMs: number;
  type: TaskEventType;
  stage: TaskStage | null;
  data: Record<string, unknown>;
}

const STREAM_WORDS_PER_CHUNK = 3;
const STREAM_CHUNK_MS = 45;
const FALLBACK_ID = "fallback";

const timers = new Map<string, ReturnType<typeof setTimeout>[]>();

export interface StartTaskInput {
  demand: string;
  conversationId: number | null;
  skills: string[];
  /** Agent chosen on /tasks/new ("specific_agent" mode). */
  agentId?: string;
}

function sourceTitle(source: DemoScenario["sources"][number]): string {
  return source.title ?? source.doc_id ?? "a document";
}

/**
 * Fit a scenario to what is in the knowledge store NOW. Sources whose
 * document is not uploaded yet (or was deleted) are dropped; the answer
 * becomes `partialAnswer` (when some sources remain) or only a hint, plus an
 * "Upload <file> to get this source" line per missing file. With every source
 * present, the scenario plays unchanged.
 */
export function withKnowledgeStore(scenario: DemoScenario): DemoScenario {
  const docs = getState().documents;
  const present = (src: DemoScenario["sources"][number]) =>
    docs.some((d) => (src.doc_id && d.id === src.doc_id) || (src.title && d.title === src.title));
  const kept = scenario.sources.filter(present);
  if (kept.length === scenario.sources.length) return scenario;
  const missing = [...new Set(scenario.sources.filter((src) => !present(src)).map(sourceTitle))];
  const hints = missing
    .map((t) => `- Upload **${t}** (Knowledge Store, Add files; again if it was deleted) to get this source.`)
    .join("\n");
  // partialAnswer is written from ONE subset of sources (partialSources, by
  // default the ones pre-loaded in the dataset). Any other subset (e.g. the
  // pre-loaded one deleted while an upload is stored) gets only the hint.
  const partialFrom = new Set(partialSourceKeys(scenario));
  const keptKeys = new Set(kept.map(sourceKey));
  const partialFits =
    Boolean(scenario.partialAnswer) &&
    partialFrom.size > 0 &&
    keptKeys.size === partialFrom.size &&
    [...keptKeys].every((k) => partialFrom.has(k));
  const answer = partialFits
    ? `${scenario.partialAnswer}\n\n**Demo:** part of this answer needs a document that is not in the knowledge store:\n\n${hints}`
    : `**Demo: the source of this answer is not in the knowledge store.**\n\n${hints}\n\nThen ask the question again to get the full answer with its source.`;
  const shown = partialFits ? kept : [];
  const tokens = partialFits
    ? scenario.tokens
    : { prompt: Math.round(scenario.tokens.prompt / 4), generated: 40 };
  const steps = scenario.steps.map((step) =>
    step.stepType === "retrieval.results"
      ? {
          ...step,
          title: kept.length ? `Found passages in ${new Set(kept.map(sourceTitle)).size} of ${new Set(scenario.sources.map(sourceTitle)).size} documents` : "No passage found in the stored documents",
          detail: `Not in the knowledge store: ${missing.join(", ")}`,
          metadata: { ...(step.metadata ?? {}), hits: shown.length, missing },
        }
      : step
  );
  return { ...scenario, steps, sources: shown, answer, tokens };
}

function sourceKey(source: DemoScenario["sources"][number]): string {
  return source.doc_id ?? source.title ?? "";
}

/** Sources the scenario's partialAnswer is written from. */
function partialSourceKeys(scenario: DemoScenario): string[] {
  if (scenario.partialSources?.length) return scenario.partialSources;
  const preloaded = getDemoDataset().documents;
  return scenario.sources
    .filter((src) => preloaded.some((d) => (src.doc_id && d.id === src.doc_id) || (src.title && d.title === src.title)))
    .map(sourceKey);
}

/** Scenario for a demand, or the "demo only" fallback dressed as a scenario. */
export function scenarioFor(demand: string): DemoScenario {
  const data = getDemoDataset();
  const matched = getDemoProviders().questionMatcher.match(demand, data.scenarios);
  if (matched) return withKnowledgeStore(matched);
  const f = data.fallback;
  return {
    id: FALLBACK_ID,
    label: "Demo only",
    question: demand,
    keywords: [],
    agentName: f.agentName,
    skill: f.skill,
    route: "agent",
    steps: [
      { stepType: "routing", title: `Router picked ${f.agentName}`, detail: "No prepared question matched (demo).", delayMs: 600, agentName: "Manager" },
      { stepType: "retrieval.start", title: "Searching the knowledge store", delayMs: 500 },
      { stepType: "retrieval.results", title: "Demo: not a prepared question", detail: "This demo only replays prepared questions.", delayMs: 600, metadata: { hits: 0 } },
    ],
    sources: [],
    tokens: { prompt: 0, generated: 0 },
    answer: f.answer,
  };
}

function agentByName(s: DemoState, name: string): DemoAgent | undefined {
  return s.agents.find((a) => a.name === name);
}

/** Create the task and start its animation. Returns the new task. */
export function startTask(input: StartTaskInput): DemoTask {
  const scenario = scenarioFor(input.demand);
  const task = mutate((s) => {
    const id = allocateTaskId(s);
    const now = new Date().toISOString();
    const chosen = input.agentId ? s.agents.find((a) => a.id === input.agentId) : undefined;
    const agent = chosen ?? agentByName(s, scenario.agentName) ?? s.agents[0];
    const created: DemoTask = {
      id,
      status: "queued",
      agent_id: agent?.id ?? "",
      conversation_id: input.conversationId,
      query: input.demand,
      skills_required: input.skills,
      created_at: now,
      updated_at: now,
      completed_at: null,
      scenarioId: scenario.id === FALLBACK_ID ? undefined : scenario.id,
      subtasks: scenario.subtasks?.map((st, i) => ({
        id: `${id}-sub-${i + 1}`,
        title: st.title,
        status: "pending",
        assignedAgent: agentByName(s, st.agentName)?.id ?? agent?.id ?? "",
        skillsRequired: [st.skill],
        createdAt: now,
        completedAt: null,
      })),
    };
    s.tasks.unshift(created);
    s.events[id] = [];
    if (input.conversationId !== null) {
      const key = String(input.conversationId);
      s.messages[key] = [
        ...(s.messages[key] ?? []),
        { id: s.next.message++, role: "user", content: input.demand, created_at: now },
      ];
      const conv = s.conversations.find((c) => c.id === input.conversationId);
      if (conv) conv.modified_at = now;
      pushAction(s, {
        kind: "question.asked",
        at: now,
        actor: s.username,
        taskId: id,
        conversationId: input.conversationId,
        question: input.demand,
        scenarioId: created.scenarioId ?? null,
      });
    } else {
      pushAction(s, { kind: "task.created", at: now, actor: s.username, taskId: id, query: input.demand, skills: input.skills });
    }
    return created;
  });
  schedule(task, scenario);
  return task;
}

/** Stop a running task (PATCH /tasks/{id}/cancel). */
export function cancelTask(taskId: string): boolean {
  timers.get(taskId)?.forEach(clearTimeout);
  timers.delete(taskId);
  return mutate((s) => {
    const task = s.tasks.find((t) => t.id === taskId);
    if (!task) return false;
    if (["completed", "failed", "cancelled"].includes(task.status)) return true;
    const now = new Date().toISOString();
    task.status = "cancelled";
    task.updated_at = now;
    task.completed_at = now;
    task.result = "This request was cancelled before it finished.";
    task.subtasks?.forEach((st) => {
      if (st.status !== "completed") st.status = "cancelled";
    });
    const agentName = s.agents.find((a) => a.id === task.agent_id)?.name ?? "agent";
    pushAction(s, {
      kind: "task.finished",
      at: now,
      actor: s.username,
      taskId,
      agentName,
      status: "cancelled",
      durationMs: Date.parse(now) - Date.parse(task.created_at),
    });
    return true;
  });
}

/**
 * After a reload, tasks that were mid-animation have lost their timers:
 * apply their remaining frames at once so they end in a consistent state.
 */
export function finishInterruptedTasks(): void {
  const s = getState();
  for (const task of s.tasks) {
    if (!["queued", "pending", "running"].includes(task.status)) continue;
    const scenario = task.scenarioId
      ? (() => {
          const found = getDemoDataset().scenarios.find((sc) => sc.id === task.scenarioId);
          return found ? withKnowledgeStore(found) : scenarioFor(task.query);
        })()
      : scenarioFor(task.query);
    const done = s.events[task.id]?.length ?? 0;
    buildFrames(task, scenario).slice(done).forEach((frame) => applyFrame(task.id, scenario, frame));
  }
}

function schedule(task: DemoTask, scenario: DemoScenario): void {
  const list = buildFrames(task, scenario).map((frame) =>
    setTimeout(() => applyFrame(task.id, scenario, frame), frame.atMs)
  );
  timers.set(task.id, list);
}

function stageFor(step: DemoStep): TaskStage | null {
  if (step.stepType === "routing") return "routing";
  if (step.stepType.startsWith("retrieval")) return "retrieval";
  if (step.stepType.startsWith("reasoning") || step.stepType === "tool.invoke") return "generation";
  return null;
}

function chunksOf(answer: string): string[] {
  const words = answer.split(/(\s+)/);
  const chunks: string[] = [];
  for (let i = 0; i < words.length; i += STREAM_WORDS_PER_CHUNK * 2) {
    chunks.push(words.slice(i, i + STREAM_WORDS_PER_CHUNK * 2).join(""));
  }
  return chunks;
}

/** Deterministic frame list for a task (timestamps are added when applied). */
export function buildFrames(task: DemoTask, scenario: DemoScenario): TimedFrame[] {
  const s = getState();
  const agent = s.agents.find((a) => a.id === task.agent_id);
  const agentName = agent?.name ?? scenario.agentName;
  const frames: TimedFrame[] = [];
  let t = 150;
  const status = (statusName: string, stage: TaskStage | null, detail?: string) =>
    frames.push({ atMs: t, type: "progress", stage, data: { type: "task_status", status: statusName, stage, detail } });

  status("queued", "queued", "Queued, waiting for the orchestrator");
  let stage: TaskStage | null = "queued";
  const withRouting = scenario.steps.some((st) => st.stepType === "routing")
    ? scenario.steps
    : [{ stepType: "routing", title: `Router picked ${agentName}`, delayMs: 600, agentName: "Manager" } as DemoStep, ...scenario.steps];
  // Exactly one reasoning.done per question (it carries the token report): a
  // scenario's own one is played after the streamed answer, in place of the default.
  const scriptedDone = withRouting.find((st) => st.stepType === "reasoning.done");
  const steps = withRouting.filter((st) => st.stepType !== "reasoning.done");

  for (const step of steps) {
    t += step.delayMs;
    const nextStage = stageFor(step);
    if (nextStage && nextStage !== stage) {
      status("running", nextStage);
      stage = nextStage;
    }
    const stepAgent = step.agentName ?? agentName;
    frames.push({
      atMs: t,
      type: "progress",
      stage,
      data: {
        type: "task_step",
        step_type: step.stepType,
        title: step.title,
        detail: step.detail ?? "",
        agent_id: step.agentName === "Manager" ? undefined : task.agent_id,
        agent_name: stepAgent,
        metadata: { ...(step.metadata ?? {}), simulated: true },
      },
    });
  }

  if (stage !== "generation") {
    t += 300;
    status("running", "generation");
  }
  chunksOf(scenario.answer).forEach((chunk, index) => {
    t += STREAM_CHUNK_MS;
    frames.push({
      atMs: t,
      type: "token",
      stage: "generation",
      data: {
        type: "task_step",
        step_type: "reasoning.delta",
        subtask_id: task.id,
        agent_name: agentName,
        metadata: { chunk, index },
      },
    });
  });

  t += 250;
  frames.push({
    atMs: t,
    type: "progress",
    stage: "generation",
    data: {
      type: "task_step",
      step_type: "reasoning.done",
      title: scriptedDone?.title ?? "Answer written",
      detail: scriptedDone?.detail ?? "Simulated: scripted answer, no model ran.",
      agent_id: task.agent_id,
      agent_name: scriptedDone?.agentName ?? agentName,
      metadata: {
        ...(scriptedDone?.metadata ?? {}),
        // The scenario's token report wins (also after withKnowledgeStore adjusts it).
        prompt_tokens: scenario.tokens.prompt,
        generated_tokens: scenario.tokens.generated,
        model: "demo (scripted, no model)",
        simulated: true,
      },
    },
  });

  t += 200;
  frames.push({
    atMs: t,
    type: "result",
    stage: null,
    data: {
      type: "task_complete",
      status: "completed",
      content: scenario.answer,
      agent_id: task.agent_id,
      agent_name: agentName === "Manager" ? "General-Assistant" : agentName,
      skill_used: scenario.skill,
      sources: scenario.sources,
      ai_provider: "mock",
      route: scenario.route === "direct_answer" ? "direct_answer" : "agent",
    },
  });
  return frames;
}

function applyFrame(taskId: string, scenario: DemoScenario, frame: TimedFrame): void {
  type Published = { conversationId: number | null; frame: Record<string, unknown> };
  const published = mutate((s): Published | null => {
    const task = s.tasks.find((t) => t.id === taskId);
    if (!task || task.status === "cancelled") return null;
    const now = new Date().toISOString();
    const events = (s.events[taskId] ??= []);
    const seq = events.length + 1;
    const data: Record<string, unknown> = { ...frame.data, timestamp: now };
    const agentName = s.agents.find((a) => a.id === task.agent_id)?.name ?? scenario.agentName;
    const actor = s.username;
    task.updated_at = now;

    if (data.type === "task_status" && data.status === "running" && task.status !== "running") {
      task.status = "running";
      task.subtasks?.forEach((st) => (st.status = "running"));
    }
    if (data.type === "task_step" && data.step_type !== "reasoning.delta") {
      const stepType = String(data.step_type);
      if (stepType === "routing") {
        pushAction(s, {
          kind: "task.routed",
          at: now,
          actor,
          taskId,
          agentName,
          skill: scenario.skill,
          method: task.skills_required.length ? "skill_match" : "llm",
          durationMs: 200 + (seq % 5) * 37,
        });
      } else if (stepType === "retrieval.results") {
        const hits = Number((data.metadata as Record<string, unknown>)?.hits ?? scenario.sources.length);
        pushAction(s, {
          kind: "retrieval.done",
          at: now,
          actor,
          taskId,
          agentName,
          sources: scenario.sources,
          hits: Number.isFinite(hits) ? hits : 0,
          durationMs: 300 + (seq % 7) * 41,
        });
      } else if (stepType === "reasoning.done") {
        pushAction(s, {
          kind: "tokens.used",
          at: now,
          actor,
          taskId,
          agentName,
          prompt: scenario.tokens.prompt,
          generated: scenario.tokens.generated,
        });
      } else {
        pushAction(s, { kind: "task.step", at: now, actor, taskId, agentName, step: stepType as DemoStep["stepType"], title: String(data.title ?? "") });
      }
    }
    if (frame.type === "result") {
      const messageId = s.next.message++;
      data.message_id = messageId;
      task.status = "completed";
      task.completed_at = now;
      task.result = scenario.answer;
      task.sources = scenario.sources;
      task.subtasks?.forEach((st) => {
        st.status = "completed";
        st.completedAt = now;
      });
      if (task.conversation_id !== null) {
        const key = String(task.conversation_id);
        s.messages[key] = [
          ...(s.messages[key] ?? []),
          {
            id: messageId,
            role: "assistant",
            content: scenario.answer,
            created_at: now,
            agent_id: task.agent_id,
            agent_name: String(data.agent_name),
            skill_used: scenario.skill,
            sources: scenario.sources,
            ai_provider: "mock",
          },
        ];
      }
      pushAction(s, {
        kind: "task.finished",
        at: now,
        actor,
        taskId,
        agentName,
        status: "completed",
        durationMs: Date.parse(now) - Date.parse(task.created_at),
      });
    }

    const event: TaskEvent = { task_id: taskId, seq, type: frame.type, stage: frame.stage, data, ts: now };
    events.push(event);
    return {
      conversationId: task.conversation_id,
      frame: { ...data, task_id: taskId, seq, event: frame.type, stage: frame.stage, ts: now },
    };
  });
  if (published) publishFrame(published.conversationId, published.frame);
  if (frame.type === "result") timers.delete(taskId);
}
