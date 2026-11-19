# Horus demo mode (`lib/demo/`)

A static, backend-free build of the real web client for public testers.
Build flag: `NEXT_PUBLIC_HORUS_DEMO=1` (optional `NEXT_PUBLIC_HORUS_BASE_PATH=/<sub-path>`).
With the flag off nothing here runs and the app is unchanged.

## Run, build, host (PowerShell, from `src/services/web-client`)

```powershell
npm ci
# dev mode (hot reload): http://localhost:3000/
$env:NEXT_PUBLIC_HORUS_DEMO="1"; npm run dev
# static build -> out/
$env:NEXT_PUBLIC_HORUS_DEMO="1"; npx next build
python -m http.server 8765 --bind 127.0.0.1 --directory out   # http://127.0.0.1:8765/
```

- Site root (Cloudflare Pages, a NAS, a custom domain): no base path. Upload the content of `out/`.
- GitHub Pages project page (`https://<owner>.github.io/<repo>/`): build with
  `$env:NEXT_PUBLIC_HORUS_BASE_PATH="/<repo>"` as well; every asset and link then starts with `/<repo>/`.
  Also add an empty `.nojekyll` file next to `index.html`, or Pages hides the `_next/` folder.
- `trailingSlash` is on: pages are `<route>/index.html`, which any static host serves.
- Clear `NEXT_PUBLIC_HORUS_DEMO` (and the base path) before a normal build: `Remove-Item Env:NEXT_PUBLIC_HORUS_DEMO`.
- In Git Bash, do not pass `/<repo>` as an env value: MSYS rewrites it into a Windows path. Use PowerShell.
- The demo keeps its state in the browser's localStorage (`horus-demo-state-v1`); "Reset demo" clears it.

## How it works

1. `next.config.ts` switches to `output: "export"` (static site in `out/`),
   `trailingSlash: true`, and `pageExtensions: ["demo.tsx", "tsx"]`: the
   `app/api/**/route.ts` handlers are not part of a demo build, and demo-only
   `*.demo.tsx` route files are (e.g. `app/(protected)/tasks/[id]/layout.demo.tsx`
   lists the static task ids from `task-ids.ts`).
2. The root layout wraps the app in `components/demo/demo-gate.tsx` (demo builds only).
   It loads `lib/demo/setup.ts` with a dynamic import, which:
   - registers the placeholders (`lib/demo/placeholder/*`) and pc1's engine defaults,
   - then calls `registerDemoPlugins()` from `lib/demo/plugins/index.ts` (pc2's data and providers win),
   - loads the demo state (localStorage key `horus-demo-state-v1`, built from the dataset on first run or "Reset demo"),
   - installs the browser fakes: `fetch` (MAS via `/api/orchestrator/*`, the knowledge store,
     `/api/logs|metrics|traces|monitoring|health`), `XMLHttpRequest` (knowledge-store upload) and
     `WebSocket` (`/ws/chat/...` only; other sockets pass through).
   Only then does the app render, so the real pages and lib clients talk to the fakes unchanged.
3. Nothing leaves the browser. No request reaches a real backend.

## The contract (`types.ts`, `registry.ts`)

- `DemoDataset`: documents, knownUploads, agents, users, conversations (+messages), tasks, scenarios, fallback.
  - `documents` = what is pre-loaded when the demo opens. Loup's decision: 3 of the 5 ATP files
    (1_Q4_2025_Financial_Report, 3_Compliance_Guidelines, 4_Expense_Policy).
  - `knownUploads` (`DemoKnownUpload`, keyed by lowercase file name) = the 2 files testers upload in F12
    (2_Employee_Handbook, 5_IT_Security_Policy): category, summary, entities, `content`, and `id` = the document id
    the file gets once uploaded (so scenario sources with that `doc_id` light up). No duplicate-name warning for them.
- `DemoScenario`: one prepared question: `question`, `label`, `keywords`, `agentName`, `skill`, `route`,
  `steps` (`DemoStep`: stepType routing | retrieval.start | retrieval.results | reasoning.start | reasoning.done | tool.invoke | error,
  `title`, `detail`, `delayMs`, `metadata`), `sources`, `tokens`, `answer`, optional `subtasks`, `atpRef`.
  Optional `partialAnswer`: played while some of `sources` are not uploaded yet (the engine adds an
  "Upload <file> to get this source" hint per missing file); with no source present, only the hint plays;
  once the files are uploaded, `answer` plays with all its sources.
  `partialAnswer` plays only when EXACTLY the sources it was written from are stored (`partialSources`, default:
  the scenario sources the dataset pre-loads); any other subset gets only the hint, with no source chip.
  The engine turns it into the real WebSocket frames (task_status, task_step, reasoning.delta streaming, task_complete)
  and the task record, so the chat page's thought-process card, token chip, sources and "Simulated" chip all render.
- `DemoAction`: the action log (question.asked, task.routed, task.step, retrieval.done, tokens.used, task.finished,
  document.uploaded / deleted, search.run, conversation.*, agent.*, session.*). Appended by the engine as things happen;
  persisted with the state.
- `DemoProviders`: pure functions of a `DemoContext` (`actions`, `documents`, `agents`, `tasks`, `now`):
  - `logs` → `/api/logs` (`services`, `query`) returning the real `LogEntry` shape,
  - `metrics` → `/api/metrics` (`query` gets the PromQL string from `lib/metrics/panels.ts`, `targets`),
  - `traces` → `/api/traces` (`search`, `detail`),
  - `search` → knowledge-store `POST /smart-search` (`SmartSearchHit[]`, set `id` to the document id). Read
    `ctx.documents`, the LIVE store (pre-loaded + uploaded in this browser with their text in `content`, minus deleted),
    never the dataset: uploads must be found after F12 and a deleted file must vanish (F15),
  - `uploadAnalyzer` → category / summary / entities for an uploaded file not in `knownUploads`,
  - `questionMatcher` → typed text to the closest scenario, or `null` for the "demo only" fallback.

## Plugging in (pc2)

Add NEW files under `lib/demo/**` (e.g. `lib/demo/data/*.ts`, `lib/demo/observability/*.ts`, `lib/demo/search/*.ts`),
then register them in `lib/demo/plugins/index.ts` (the one existing file pc2 edits; pc1 never touches it after the contract commit):

```ts
import { registerDemoDataset, registerDemoProvider } from "@/lib/demo/registry";
export function registerDemoPlugins(): void {
  registerDemoDataset((now) => atpDataset(now)); // each key returned replaces the placeholder's
  registerDemoProvider("logs", logsProvider);
  registerDemoProvider("metrics", metricsProvider);
  registerDemoProvider("traces", tracesProvider);
  registerDemoProvider("search", searchProvider);
}
```

Seed times must be relative to `now`: register a factory, `registerDemoDataset((now) => ({ tasks: makeTasks(now) }))`
(see `ago()` in `placeholder/dataset.ts`). Testers open the demo days after the build; fixed dates would push the seeded
tasks, logs and traces out of the 15m / 1h / 24h windows.
Factories must be pure functions of `now`: no `Date.now()`, `new Date()` or `Math.random()` inside. The engine
fingerprints the dataset (built at `now = 0`) to detect a new build; a clock-dependent factory would wipe the
tester's state on every reload (`__tests__/demo-engine.test.ts` checks this).

Answers render with the chat's `react-markdown` WITHOUT GFM: bold, lists and paragraphs work, **tables do not**
(they show as raw `|` text). Use numbered or bulleted lists.

Rules for data: facts come from the ATP v7 corpus (`demo_assets/`, 5 documents) and the ATP reference queries;
task ids from `task-ids.ts`; agent names in scenarios must exist in `agents`; everything is labelled as simulated by the UI.

## Files

| File | Owner | Role |
|------|-------|------|
| `types.ts`, `registry.ts`, `task-ids.ts`, `README.md` | pc1 | contract |
| `placeholder/*` | pc1 | minimal data/providers so the demo runs before pc2's land |
| `engine/*`, `setup.ts`, `flag.ts` | pc1 | state, fake backend, playback, browser fakes |
| `plugins/index.ts` | pc2 (after the contract commit) | registers pc2's data and providers |
| `data/**`, `observability/**`, `search/**` (new) | pc2 | dataset, parts 4 and 5 |
