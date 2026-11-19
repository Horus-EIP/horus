/**
 * Demo extension point, owned by pc2 (pc1 never edits this file).
 *
 * Registers the ATP v7 dataset and the four observability / search providers.
 * Runs after the placeholders, so everything registered here wins.
 *
 * - dataset: lib/demo/atp/** (documents, known uploads, agents, users,
 *   conversations, tasks, scripted scenarios, fallback), a pure function of `now`;
 * - providers: lib/demo/providers/** (logs, metrics, traces, search), pure
 *   functions of the DemoContext, derived from the action log.
 *
 * `uploadAnalyzer` and `questionMatcher` stay pc1's defaults.
 */
import { registerDemoDataset, registerDemoProvider } from "@/lib/demo/registry";
import { atpDataset } from "@/lib/demo/atp/dataset";
import { logsProvider } from "@/lib/demo/providers/logs";
import { metricsProvider } from "@/lib/demo/providers/metrics";
import { searchProvider } from "@/lib/demo/providers/search";
import { tracesProvider } from "@/lib/demo/providers/traces";

export function registerDemoPlugins(): void {
  registerDemoDataset((now) => atpDataset(now));
  registerDemoProvider("logs", logsProvider);
  registerDemoProvider("metrics", metricsProvider);
  registerDemoProvider("traces", tracesProvider);
  registerDemoProvider("search", searchProvider);
}
