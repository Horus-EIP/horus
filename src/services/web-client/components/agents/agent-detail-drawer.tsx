"use client";

import { Drawer } from "@mantine/core";
import type { Agent } from "@/lib/agents/api";
import { AgentTypeBadge, getRole } from "@/components/agents/agent-type-badge";

type AgentDetailDrawerProps = {
  agent: Agent | null;
  onClose: () => void;
  formatRelative: (dateString: string) => string;
};

const formatAbsolute = (dateString: string) => {
  if (!dateString) return "";
  const date = new Date(dateString);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleString();
};

const Field = ({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) => (
  <div className="flex flex-col gap-1">
    <dt className="text-xs uppercase tracking-wide text-[var(--textSoft)]">
      {label}
    </dt>
    <dd className="text-sm text-[var(--text)] wrap-anywhere">{children}</dd>
  </div>
);

/** Side panel with everything known about one agent (issue #141). */
export function AgentDetailDrawer({
  agent,
  onClose,
  formatRelative,
}: AgentDetailDrawerProps) {
  const online = agent?.status === "active";
  const skills = agent?.skills ?? [];
  const heartbeatAt = formatAbsolute(agent?.last_heartbeat ?? "");
  const registeredAt = formatAbsolute(agent?.created_at ?? "");

  return (
    <Drawer
      opened={agent !== null}
      onClose={onClose}
      position="right"
      size="md"
      title={
        <span className="font-semibold text-[var(--text)] text-lg">
          {agent?.name ?? ""}
        </span>
      }
      styles={{
        content: { backgroundColor: "var(--bgSoft)" },
        header: { backgroundColor: "var(--bgSoft)" },
        body: { backgroundColor: "var(--bgSoft)" },
      }}
      overlayProps={{ backgroundOpacity: 0.55, blur: 3 }}
    >
      {agent && (
        <dl className="flex flex-col gap-4" aria-label="Agent details">
          <Field label="ID">
            <code className="text-xs">{agent.id}</code>
          </Field>
          <Field label="Name">{agent.name}</Field>
          <Field label="Role">
            <AgentTypeBadge role={getRole(skills)} />
          </Field>
          <Field label="Description">{agent.description || "-"}</Field>
          <Field label="Skills">
            {skills.length === 0 ? (
              "-"
            ) : (
              <ul className="flex flex-wrap gap-1.5" aria-label="Skills">
                {skills.map((skill) => (
                  <li
                    key={skill}
                    className="rounded-full bg-white/10 px-2.5 py-0.5 text-xs text-[var(--text)]"
                  >
                    {skill}
                  </li>
                ))}
              </ul>
            )}
          </Field>
          <Field label="Status">
            <span
              className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-medium ${
                online
                  ? "bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/30"
                  : "bg-red-500/20 text-red-400 ring-1 ring-red-500/30"
              }`}
            >
              {online ? "Online" : "Offline"}
            </span>
          </Field>
          <Field label="Last heartbeat">
            {formatRelative(agent.last_heartbeat)}
            {heartbeatAt && (
              <span className="ml-2 text-xs text-[var(--textSoft)]">
                ({heartbeatAt})
              </span>
            )}
          </Field>
          {registeredAt && <Field label="Registered">{registeredAt}</Field>}
        </dl>
      )}
    </Drawer>
  );
}
