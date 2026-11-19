/**
 * Demo bootstrap, loaded by components/demo/demo-gate.tsx (dynamic import, demo
 * builds only) before the app renders.
 */
import { registerDemoDataset, registerDemoProvider } from "@/lib/demo/registry";
import { placeholderDataset } from "@/lib/demo/placeholder/dataset";
import {
  placeholderLogs,
  placeholderMetrics,
  placeholderSearch,
  placeholderTraces,
} from "@/lib/demo/placeholder/providers";
import { defaultQuestionMatcher } from "@/lib/demo/engine/matcher";
import { defaultUploadAnalyzer } from "@/lib/demo/engine/analyzer";
import { registerDemoPlugins } from "@/lib/demo/plugins";
import { DEMO_SESSION_TOKEN, flushState, getState, onOtherTabSaved } from "@/lib/demo/engine/state";
import { finishInterruptedTasks } from "@/lib/demo/engine/playback";
import { installBrowserFakes } from "@/lib/demo/engine/install";

let done = false;

export function setupDemo(): void {
  if (done || typeof window === "undefined") return;
  done = true;

  registerDemoDataset((now) => placeholderDataset(now));
  registerDemoProvider("logs", placeholderLogs);
  registerDemoProvider("metrics", placeholderMetrics);
  registerDemoProvider("traces", placeholderTraces);
  registerDemoProvider("search", placeholderSearch);
  registerDemoProvider("uploadAnalyzer", defaultUploadAnalyzer);
  registerDemoProvider("questionMatcher", defaultQuestionMatcher);
  registerDemoPlugins();

  const state = getState();
  // Opens logged in: the real client only needs a token to exist (no secret).
  if (state.loggedIn && !window.localStorage.getItem("auth_token")) {
    window.localStorage.setItem("auth_token", DEMO_SESSION_TOKEN);
  }
  finishInterruptedTasks();
  window.addEventListener("pagehide", flushState);
  window.addEventListener("storage", (event) => onOtherTabSaved(event.key));
  installBrowserFakes();
}
