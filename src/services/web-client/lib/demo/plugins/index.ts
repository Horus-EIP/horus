/**
 * Demo extension point. pc2 OWNS this file from the contract commit on and
 * replaces its body: import your dataset / providers and register them here.
 * pc1 never edits it again, so a merge takes pc2's version without conflict.
 *
 *   import { registerDemoDataset, registerDemoProvider } from "@/lib/demo/registry";
 *   import { atpDataset } from "@/lib/demo/data/atp-dataset";
 *   import { logsProvider } from "@/lib/demo/observability/logs";
 *
 *   export function registerDemoPlugins(): void {
 *     registerDemoDataset(atpDataset);
 *     registerDemoProvider("logs", logsProvider);
 *   }
 *
 * Runs after the placeholders, so whatever it registers wins.
 */
export function registerDemoPlugins(): void {
  // Placeholders only until pc2's data lands.
}
