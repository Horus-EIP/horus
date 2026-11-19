/**
 * Horus demo mode: where data and providers plug in.
 *
 * - The engine reads {@link getDemoDataset} and {@link getDemoProviders}.
 * - Placeholders (lib/demo/placeholder/*) are registered first; anything
 *   registered later (lib/demo/plugins/index.ts) replaces them.
 * - Registration happens once, when lib/demo/setup.ts runs (before the app
 *   renders in a demo build). Never at module load of a page.
 */
import type { DemoDataset, DemoProviders } from "@/lib/demo/types";

/** Dataset parts, or a factory that builds them with timestamps relative to `now`. */
export type DemoDatasetParts = Partial<DemoDataset> | ((now: number) => Partial<DemoDataset>);

const datasetParts: DemoDatasetParts[] = [];
const providers: Partial<DemoProviders> = {};

/**
 * Register (or replace) dataset parts. Each key you pass replaces that whole
 * key (no deep merge): e.g. `registerDemoDataset({ scenarios })` swaps every
 * scenario and keeps the documents, agents and the rest.
 *
 * Seed times must be relative to `now`: pass a factory `(now) => ({ tasks: … })`
 * so a demo opened days later still shows recent tasks, logs and traces. The
 * engine calls it when it builds the state (first run and "Reset demo").
 */
export function registerDemoDataset(parts: DemoDatasetParts): void {
  datasetParts.push(parts);
  datasetVersion += 1;
}

let datasetVersion = 0;

/** Changes whenever dataset parts are registered (engine cache key). */
export function demoDatasetVersion(): number {
  return datasetVersion;
}

/** Register (or replace) one provider, e.g. `registerDemoProvider("logs", myLogs)`. */
export function registerDemoProvider<K extends keyof DemoProviders>(
  kind: K,
  provider: DemoProviders[K]
): void {
  providers[kind] = provider;
}

/** The merged dataset, seed times computed against `now`. */
export function getDemoDataset(now: number = Date.now()): DemoDataset {
  return datasetParts.reduce<DemoDataset>(
    (acc, parts) => ({ ...acc, ...(typeof parts === "function" ? parts(now) : parts) }),
    emptyDataset()
  );
}

export function getDemoProviders(): DemoProviders {
  const missing = PROVIDER_KINDS.filter((kind) => !providers[kind]);
  if (missing.length) {
    throw new Error(`Demo providers not registered: ${missing.join(", ")}`);
  }
  return providers as DemoProviders;
}

const PROVIDER_KINDS: (keyof DemoProviders)[] = [
  "logs",
  "metrics",
  "traces",
  "search",
  "uploadAnalyzer",
  "questionMatcher",
];

function emptyDataset(): DemoDataset {
  return {
    documents: [],
    knownUploads: {},
    agents: [],
    users: [],
    conversations: [],
    tasks: [],
    scenarios: [],
    fallback: { agentName: "General-Assistant", skill: "knowledge_retrieval", answer: "" },
  };
}

/** Tests only. */
export function resetDemoRegistryForTests(): void {
  datasetParts.length = 0;
  datasetVersion += 1;
  for (const kind of PROVIDER_KINDS) delete providers[kind];
}
