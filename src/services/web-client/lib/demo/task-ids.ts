/**
 * Task ids the demo can use. A static export can only serve `/tasks/<id>/`
 * pages that exist at build time, so every task the demo shows (seeded or
 * played) takes its id from this fixed pool. Server-safe: no browser imports.
 */
export const DEMO_TASK_ID_PREFIX = "demo-task-";

/** Seeded tasks use 1..SEEDED, played tasks cycle through the rest. */
export const DEMO_TASK_POOL_SIZE = 200;

export function demoTaskId(n: number): string {
  return `${DEMO_TASK_ID_PREFIX}${String(n).padStart(3, "0")}`;
}

export function allDemoTaskIds(): string[] {
  return Array.from({ length: DEMO_TASK_POOL_SIZE }, (_, i) => demoTaskId(i + 1));
}
