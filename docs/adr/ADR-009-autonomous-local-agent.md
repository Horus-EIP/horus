# ADR-009: A personal autonomous agent stays inside Horus

**Date:** 2026-11-25
**Status:** Accepted
**Deciders:** Loup Marquez-Luttringer, Noah Gibelli
**Related:**

- [ADR-004](ADR-004-closed-source-licence.md) (Horus runs offline and keeps documents private)
- [Security and compliance](../security.md#who-can-see-what) (ownership, access and telemetry)
- [Architecture](../architecture.md) (MAS tasks and agent dispatch)
- Acceptance test plan v8, F39 (scheduled agent task) and F41 (results and errors)

---

## Context

The roadmap's agent automation work starts with a personal agent. It prepares a short morning briefing about unfinished and failed tasks and new results in Horus. A user should be able to leave it to run without granting it access to the rest of their computer or to online services.

In ATP v8, F39 is an Admin-configured scheduled task: its example schedule runs every five minutes, with one task per tick and no duplicates; pausing or deleting it stops runs. This personal agent is different: each user sets it up for themselves and chooses their own schedule.

F41 says finished or failed automatic tasks notify the user, with success and failure notifications arriving without opening Tasks. That notification requirement conflicts with this agent's no-send boundary. For this personal agent, the result or error is reported on its user-owned task and is visible in Tasks; it does not send a notification. F41's notification behavior is not part of this decision and must not be inferred for this agent.

## Decision

The agent is **off by default for each user**. Each user enables and configures their own agent, its schedule and which permitted sources it may read. An admin does not set it up on their behalf. Enabling it does not grant access beyond the user's existing permissions.

### What it may read

Only the sources the user has selected, within their existing Horus access:

- their own tasks, including unfinished and failed tasks and new task results;
- their own conversations;
- documents in the Horus knowledge store that they are allowed to access.

The agent must not use a worker or administrator identity to expand the user's access. If a selected source cannot be read, the run reports the error rather than silently treating it as empty.

### What it may do

Its only user-facing action is to **write its own short briefing**, stored as the result of its task for the user to read in Horus. The normal task lifecycle and internal service communication needed to run it and record its result or failure are not additional user-facing actions.

Each run is a normal MAS task owned by the user. It uses the existing dispatch, ownership, task status, retry and failure rules, and appears on the Tasks page with its result or error. This task record is how the result or failure is reported; the agent does not notify the user separately. In particular, a task interrupted by an agent restart follows the existing failure rules; a missed schedule is not a retry of an interrupted task.

### What the agent never does

- Watch the desktop, inspect other applications or access an online account.
- Read another user's tasks or conversations, or documents outside the user's access or chosen sources.
- Create, change or delete anything other than its own briefing, except for the normal records and status changes required by the MAS task lifecycle.
- Send a message, notification, email or any other content to a recipient.
- Call any host outside the local Horus stack, including a cloud model or telemetry service. Data, results and telemetry for the agent stay on the machine; there is no external fallback.

### Who can see it

The user can read their briefing and its task status and errors in Horus. Existing access rules still apply: an admin can read every task and its events and any conversation, so an admin can see the briefing and any conversation where it is stored. Managers can read every task and its result, but not another user's conversation history. The briefing is a task result, so a manager can read it, including what it takes from the user's own conversations: a user who selects their conversations as a source shares that content with managers through the briefing. The agent does not change the roles or their permissions. Logs and telemetry must follow the existing data-minimization rules, not copy briefing or source content into telemetry.

### When Horus was off

If one or more scheduled runs are missed while Horus is off, create **one catch-up task** when the stack next starts, provided the user still has the agent enabled. Do not replay each missed run. The catch-up produces a current briefing, and the regular schedule continues afterwards; it must not also create a duplicate for the same scheduled occurrence. A catch-up task that starts and then fails follows the normal MAS failure and retry rules.

## Out of scope for now

- Mail and calendars, including reading accounts or sending mail.
- Triggers other than the user's schedule.
- Chained steps or workflows that perform further actions.

## Options we did not take

- **Admin-configured automation:** F39's Admin setup is useful for system-wide automation, but would not give each user control over this personal agent's sources or activation.
- **F41 notifications for this agent:** a notification without opening Tasks would be an additional send action. The existing task result and error are sufficient for this agent's reporting boundary.
- **Replay every missed run:** a long shutdown could produce a backlog of stale briefings. One current catch-up is enough.
- **External integrations or model services:** these would broaden both the agent's authority and the data leaving Horus, contrary to its local-only boundary.

## Consequences

- Future implementation must enforce the selected sources and the user's access on every run, not rely on the agent's prompt alone.
- Scheduling must retain enough state across shutdowns to coalesce missed occurrences and avoid duplicate tasks. Disabling the agent prevents a catch-up.
- The briefing and failures use the existing task visibility and reporting model, including administrator and manager oversight; this is not a private diary.
- ATP v8 F41's separate notification behavior is not included for this agent; the acceptance criteria for the personal agent must check the visible task result and error instead.
- The local-only rule applies to the whole briefing path, including model calls and telemetry. A deployment that cannot satisfy it must not run this agent.
- F39 needs a personal-agent acceptance case with user setup. Acceptance coverage derived from F41 must check that the task result and error are visible, not require a separate notification.
