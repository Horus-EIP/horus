"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { SubtaskTree } from "@/components/tasks/subtask-tree";
import { MessageFlow } from "@/components/tasks/message-flow";
import { DelegationChain } from "@/components/tasks/delegation-chain";
import { CollaborationView } from "@/components/agents/collaboration-view";
import { TaskFacts } from "@/components/tasks/task-facts";
import { AnswerSources } from "@/components/chat/answer-sources";
import type { AnswerSource } from "@/lib/types";
import type {
  TaskDetail,
  TaskStatus,
  Subtask,
  AgentMessage,
  DelegationStep,
} from "@/lib/tasks/types";
import {
  isTaskInProgress,
  taskStatusByAgentId,
} from "@/lib/tasks/agent-activity";
import { chatApi, type TaskDetails } from "@/lib/chat/api";
import { agentApi, type Agent } from "@/lib/agents/api";
import { useNotification } from "@/contexts/notification-context";
import { confirmDanger } from "@/lib/ui/confirm";
import { useAuth } from "@/components/auth/auth-provider";

const STATUS_COLORS: Record<string, string> = {
  completed: "bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/30",
  running: "bg-amber-500/20 text-amber-300 ring-1 ring-amber-500/30",
  pending: "bg-white/10 text-[var(--textSoft)] ring-1 ring-white/10",
  queued: "bg-white/10 text-[var(--textSoft)] ring-1 ring-white/10",
  failed: "bg-red-500/20 text-red-300 ring-1 ring-red-500/30",
  cancelled: "bg-gray-500/20 text-gray-300 ring-1 ring-gray-500/30",
};

function normalizeStatus(s: string): TaskStatus {
  if (s === "canceled") return "cancelled";
  const allowed: TaskStatus[] = [
    "queued",
    "pending",
    "running",
    "completed",
    "failed",
    "cancelled",
  ];
  return (allowed.includes(s as TaskStatus) ? s : "pending") as TaskStatus;
}

function historyToMessages(history: unknown[] | undefined): AgentMessage[] {
  if (!Array.isArray(history)) return [];
  return history.map((raw, i) => {
    const h = raw as Record<string, unknown>;
    const role = String(h.role ?? "assistant");
    const content = String(h.message ?? h.content ?? "");
    return {
      id: `h-${i}`,
      fromAgent: role === "user" ? "User" : "Assistant",
      toAgent: "—",
      type: "result",
      content,
      timestamp:
        typeof h.timestamp === "string"
          ? h.timestamp
          : new Date().toISOString(),
    };
  });
}

type TaskDetailView = TaskDetail & {
  result?: string;
  query: string;
  sources?: AnswerSource[];
};

function buildTaskDetail(data: TaskDetails): TaskDetailView {
  const subtasks: Subtask[] = (data.subtasks ?? []).map((st) => ({
    id: st.id,
    title: st.title,
    status: normalizeStatus(st.status),
    assignedAgent: st.assignedAgent,
    skillsRequired: st.skillsRequired ?? [],
    createdAt: st.createdAt ?? null,
    completedAt: st.completedAt ?? null,
  }));
  const skills = Array.from(
    new Set([
      ...(data.skills_required ?? []),
      ...subtasks.flatMap((s) => s.skillsRequired ?? []),
    ]),
  );
  const agents = new Set<string>([data.agent_id]);
  subtasks.forEach((s) => agents.add(s.assignedAgent));

  const messages = historyToMessages(data.history as unknown[] | undefined);
  const delegationChain: DelegationStep[] =
    subtasks.length > 0
      ? subtasks.map((s) => ({
          agentName: s.assignedAgent,
          action: s.title,
          timestamp: s.createdAt ?? data.created_at,
        }))
      : [
          {
            agentName: data.agent_id,
            action:
              data.query.slice(0, 120) + (data.query.length > 120 ? "…" : ""),
            timestamp: data.created_at,
          },
        ];

  return {
    id: data.task_id,
    title:
      data.query.length > 120 ? `${data.query.slice(0, 120)}…` : data.query,
    status: normalizeStatus(data.status),
    agentId: data.agent_id,
    skills,
    createdAt: data.created_at,
    completedAt: data.completed_at ?? null,
    approvedBy: data.approved_by ?? null,
    approvedAt: data.approved_at ?? null,
    collaboratingAgents: Array.from(agents),
    subtasks,
    messages,
    delegationChain,
    // Keep these so the page can render the final answer + original query.
    result: data.result,
    query: data.query,
    sources: data.sources,
  };
}

export default function TaskDetailPage() {
  const params = useParams();
  const taskId = typeof params.id === "string" ? params.id : "";
  const { error: notifyError, success: notifySuccess } = useNotification();
  const { user } = useAuth();
  const mayApprove = user?.role === "admin" || user?.role === "manager";
  const [isApproving, setIsApproving] = useState(false);
  const [task, setTask] = useState<TaskDetail | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [loadedTaskId, setLoadedTaskId] = useState<string | null>(null);
  const [isCancelling, setIsCancelling] = useState(false);

  const loading = Boolean(taskId) && loadedTaskId !== taskId;

  useEffect(() => {
    if (!taskId) {
      return;
    }
    let cancelled = false;
    let pollId: number | null = null;
    // One controller for the effect's lifetime: cleanup aborts every in-flight
    // request (and the shared signal is OR'd with a per-request timeout in the
    // api client) so navigating away can't leave doomed fetches hanging.
    const ac = new AbortController();

    const fetchOnce = async (isInitial: boolean) => {
      const taskRes = await chatApi.getTask(taskId, { signal: ac.signal });
      if (cancelled || ac.signal.aborted) return;
      if (!taskRes.ok || !taskRes.data) {
        if (isInitial) {
          notifyError(
            taskRes.aborted
              ? "Timed out loading task. Retrying…"
              : taskRes.error || "Failed to load task",
          );
          setTask(null);
          setLoadedTaskId(taskId);
        }
      } else {
        setTask(buildTaskDetail(taskRes.data));
        // Stop polling once the task reaches a terminal state.
        const status = normalizeStatus(taskRes.data.status);
        if (
          (status === "completed" ||
            status === "failed" ||
            status === "cancelled") &&
          pollId !== null
        ) {
          window.clearInterval(pollId);
          pollId = null;
        }
        if (isInitial) {
          setLoadedTaskId(taskId);
        }
      }

      const agentsRes = await agentApi.getAgents({ signal: ac.signal });
      if (cancelled || ac.signal.aborted) return;
      if (agentsRes.ok && agentsRes.data) {
        setAgents(agentsRes.data);
      }
    };

    void fetchOnce(true);
    // Poll every 3 s while the task is still active — the worker posts
    // results asynchronously, so the page would otherwise sit on "running"
    // forever without manual refresh.
    pollId = window.setInterval(() => void fetchOnce(false), 3000);

    return () => {
      cancelled = true;
      ac.abort();
      if (pollId !== null) window.clearInterval(pollId);
    };
  }, [taskId, notifyError]);

  const collaborating = useMemo(() => {
    if (!task) return [];
    const ids = new Set(task.collaboratingAgents);
    return agents.filter((a: Agent) => ids.has(a.id));
  }, [task, agents]);

  const handleApprove = async () => {
    if (!task || isApproving) return;
    setIsApproving(true);
    const res = await chatApi.approveTask(task.id);
    setIsApproving(false);
    if (!res.ok || !res.data) {
      notifyError(res.error || "Failed to approve task");
      return;
    }
    const { approved_by, approved_at } = res.data;
    setTask((prev) =>
      prev
        ? { ...prev, approvedBy: approved_by, approvedAt: approved_at }
        : prev,
    );
    notifySuccess("Answer approved.");
  };

  const handleCancel = () => {
    if (!task || isCancelling) return;
    confirmDanger({
      title: "Cancel Task",
      message: `Cancel "${task.title}"? Its agents stop working on it.`,
      confirmLabel: "Cancel Task",
      cancelLabel: "Keep Task",
      onConfirm: cancelTask,
    });
  };

  const cancelTask = async () => {
    if (!task || isCancelling) return;
    setIsCancelling(true);
    const res = await chatApi.cancelTask(task.id, "Cancelled from task view");
    setIsCancelling(false);
    if (!res.ok) {
      notifyError(res.error || "Failed to cancel task");
      return;
    }
    // Optimistic — the 3s poll confirms and stops itself on the terminal state.
    setTask((prev) => (prev ? { ...prev, status: "cancelled" } : prev));
  };

  if (!taskId) {
    return (
      <div className="p-4 md:p-6 text-[var(--textSoft)] text-sm">
        Invalid task id.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-4 md:p-6 text-[var(--textSoft)] text-sm">
        Loading task…
      </div>
    );
  }

  if (!task) {
    return (
      <div className="p-4 md:p-6 text-[var(--textSoft)] text-sm">
        Task not found or could not be loaded.
      </div>
    );
  }

  const statusClass = STATUS_COLORS[task.status] ?? STATUS_COLORS.pending;

  const taskWithExtras = task as Partial<TaskDetailView> & TaskDetail;
  const finalAnswer = taskWithExtras.result ?? "";
  const originalQuery = taskWithExtras.query ?? task.title;

  return (
    <div className="space-y-6 p-4 md:p-6">
      <div className="flex flex-col gap-1">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-semibold text-[var(--text)]">
            {task.title}
          </h1>
          <span
            className={`text-xs px-2.5 py-1 rounded-full font-medium ${statusClass}`}
          >
            {task.status}
          </span>
          {isTaskInProgress(task.status) && (
            <button
              type="button"
              onClick={handleCancel}
              disabled={isCancelling}
              className="text-xs px-2.5 py-1 rounded-full font-medium bg-red-500/20 text-red-300 ring-1 ring-red-500/30 hover:bg-red-500/30 disabled:opacity-50 cursor-pointer transition"
            >
              {isCancelling ? "Cancelling…" : "Cancel task"}
            </button>
          )}
          {task.approvedBy ? (
            <span
              className="text-xs px-2.5 py-1 rounded-full font-medium bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/30"
              title={
                task.approvedAt
                  ? new Date(task.approvedAt).toLocaleString()
                  : undefined
              }
            >
              Approved by {task.approvedBy}
            </span>
          ) : (
            mayApprove &&
            task.status === "completed" && (
              <button
                type="button"
                onClick={handleApprove}
                disabled={isApproving}
                className="text-xs px-2.5 py-1 rounded-full font-medium bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/30 hover:bg-emerald-500/30 disabled:opacity-50 cursor-pointer transition"
              >
                {isApproving ? "Approving…" : "Approve answer"}
              </button>
            )
          )}
        </div>
        <span className="text-xs text-[var(--textSoft)]">
          Task ID: {task.id}
        </span>
      </div>

      <TaskFacts
        skills={task.skills}
        createdAt={task.createdAt}
        completedAt={task.completedAt}
      />

      {/* Original request */}
      <div className="rounded-2xl border border-white/10 bg-[var(--bgSoft)]/70 p-4">
        <p className="mb-1 text-xs font-medium uppercase tracking-wide text-[var(--textSoft)]">
          Request
        </p>
        <p className="whitespace-pre-wrap text-sm text-[var(--text)]">
          {originalQuery}
        </p>
      </div>

      {/* Final answer — only when completed. */}
      {task.status === "completed" && (
        <div className="rounded-2xl border border-emerald-500/30 bg-emerald-500/5 p-4">
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-emerald-300">
            Result
          </p>
          {finalAnswer ? (
            <>
              <pre className="whitespace-pre-wrap font-sans text-sm text-[var(--text)]">
                {finalAnswer}
              </pre>
              <AnswerSources sources={taskWithExtras.sources} />
            </>
          ) : (
            <p className="text-sm text-[var(--textSoft)]">
              Task is marked completed but no result body was returned by the
              agent. Check the message history below or the agent logs.
            </p>
          )}
        </div>
      )}

      {isTaskInProgress(task.status) && (
        <div className="rounded-2xl border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-amber-200">
          {task.status === "queued"
            ? "Task is queued: the orchestrator is choosing the agents. "
            : `Task is still ${task.status}. `}
          The page auto-refreshes every few seconds — the result will appear
          here once the agent finishes.
        </div>
      )}

      {task.status === "failed" && (
        <div className="rounded-2xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-200">
          {finalAnswer
            ? `Task failed: ${finalAnswer}`
            : "Task failed. See the agent logs for details."}
        </div>
      )}

      {task.status === "cancelled" && (
        <div className="rounded-2xl border border-gray-500/30 bg-gray-500/5 p-4 text-sm text-gray-200">
          {finalAnswer || "Task was cancelled before it finished."}
        </div>
      )}

      <CollaborationView
        title="Collaborating agents"
        agents={collaborating}
        isLoading={false}
        taskStatusByAgentId={taskStatusByAgentId(task)}
      />

      {task.subtasks.length > 0 || task.messages.length > 0 ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <SubtaskTree subtasks={task.subtasks} />
          <MessageFlow messages={task.messages} />
        </div>
      ) : (
        <div className="rounded-2xl border border-white/10 bg-[var(--bgSoft)]/70 p-4 text-sm text-[var(--textSoft)]">
          No subtasks or message history recorded for this task yet. When the
          agent finishes, refresh this page to see updates.
        </div>
      )}

      <DelegationChain steps={task.delegationChain} />
    </div>
  );
}
