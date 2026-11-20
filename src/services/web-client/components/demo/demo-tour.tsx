'use client';

import { useCallback, useEffect, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/components/auth/auth-provider";
import { switchPersona } from "@/lib/demo/engine/session";
import { getDemoDataset } from "@/lib/demo/registry";
import { TOURS, tourById, type TourStep } from "@/lib/demo/tours";
import type { DemoDataset, DemoKnownUpload } from "@/lib/demo/types";

const TOUR_KEY = "horus-demo-tour";
const WELCOME_KEY = "horus-demo-welcome-seen";
const BUBBLE_WIDTH = 340;

interface TourState {
  tourId: string;
  index: number;
}

function readJson<T>(key: string): T | null {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

function writeJson(key: string, value: unknown): void {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // storage blocked: the tour still works for this page view
  }
}

function findTarget(spec: string | undefined): Element | null {
  if (!spec) return null;
  if (spec.startsWith("text=")) {
    const label = spec.slice(5).trim().toLowerCase();
    const candidates = Array.from(document.querySelectorAll("button, a"));
    return candidates.find((el) => (el.textContent ?? "").trim().toLowerCase() === label) ?? null;
  }
  try {
    return document.querySelector(spec);
  } catch {
    return null;
  }
}

function onRoute(step: TourStep, pathname: string, search: string): boolean {
  if (!step.route) return true;
  const [path, query] = step.route.split("?");
  const here = pathname.replace(/\/+$/, "") || "/";
  if (here !== (path.replace(/\/+$/, "") || "/")) return false;
  if (!query) return true;
  const want = new URLSearchParams(query);
  const have = new URLSearchParams(search);
  return [...want].every(([k, v]) => have.get(k) === v);
}

/** Forget the running scenario and the "welcome seen" flag: the next page load shows the welcome again (Reset demo). */
export function clearTourStorage(): void {
  writeJson(TOUR_KEY, null);
  writeJson(WELCOME_KEY, null);
}

/** Start a guided scenario: switch to its role, then show step 1. */
export async function beginTour(
  tourId: string,
  refresh: () => Promise<void>,
  setState: (next: TourState | null) => void
): Promise<void> {
  const chosen = tourById(tourId);
  if (!chosen) return;
  writeJson(WELCOME_KEY, true);
  switchPersona(chosen.id);
  await refresh();
  setState({ tourId: chosen.id, index: 0 });
}

/**
 * The files a tester still has to upload in F12: the dataset's `knownUploads`
 * minus the documents the demo pre-loads. `knownUploads` also lists the
 * pre-loaded files (so a re-upload after a delete is analysed), and those
 * must not be offered as "test files to upload".
 */
export function filesStillToUpload(dataset: DemoDataset): DemoKnownUpload[] {
  const preloaded = new Set(dataset.documents.map((d) => d.title.toLowerCase()));
  return Object.entries(dataset.knownUploads)
    .filter(([name, file]) => file.content && !preloaded.has(name) && !preloaded.has(file.title.toLowerCase()))
    .map(([, file]) => file);
}

/** Save the files still to upload (see `filesStillToUpload`) to the tester's disk, built in the browser. */
export function downloadTestFiles(): void {
  const files = filesStillToUpload(getDemoDataset());
  files.forEach((file, i) => {
    window.setTimeout(() => {
      const url = URL.createObjectURL(new Blob([file.content], { type: "text/markdown" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = file.title;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    }, i * 400);
  });
}

export function useDemoTour() {
  // The demo bar is client-only (no server render), so storage can be read at once.
  const [state, setState] = useState<TourState | null>(() => readJson<TourState>(TOUR_KEY));
  const update = useCallback((next: TourState | null) => {
    writeJson(TOUR_KEY, next);
    setState(next);
  }, []);
  return [state, update] as const;
}

/**
 * Demo builds only: guided scenarios (bubbles pointing at the real UI) and a
 * first-visit welcome that offers them.
 */
export default function DemoTour({
  state,
  setState,
}: {
  state: TourState | null;
  setState: (next: TourState | null) => void;
}) {
  const router = useRouter();
  const pathname = usePathname() ?? "/";
  const searchParams = useSearchParams();
  const search = searchParams?.toString() ?? "";
  const { refresh } = useAuth();
  const [rect, setRect] = useState<DOMRect | null>(null);
  const [welcome, setWelcome] = useState(
    () => !readJson<boolean>(WELCOME_KEY) && !readJson<TourState>(TOUR_KEY)
  );

  const tour = tourById(state?.tourId);
  const step = tour && state ? tour.steps[state.index] : undefined;

  // Open the step's page, then follow its target as the page renders/scrolls.
  useEffect(() => {
    if (!step) return;
    if (!onRoute(step, pathname, search)) {
      router.push(step.route ?? "/dashboard");
      return;
    }
    let scrolled = false;
    const tick = () => {
      const el = findTarget(step.target);
      if (el && !scrolled) {
        el.scrollIntoView({ block: "nearest", inline: "nearest" });
        scrolled = true;
      }
      setRect(el ? el.getBoundingClientRect() : null);
    };
    tick();
    const id = window.setInterval(tick, 300);
    return () => window.clearInterval(id);
  }, [step, pathname, search, router]);

  const start = async (tourId: string) => {
    setWelcome(false);
    await beginTour(tourId, refresh, setState);
  };

  const close = () => {
    writeJson(WELCOME_KEY, true);
    setWelcome(false);
    setState(null);
  };

  if (welcome && !step) {
    return (
      <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/50 p-4" role="dialog" aria-label="Welcome to the Horus demo">
        <div className="w-full max-w-md rounded-2xl border border-amber-500/40 bg-[var(--bgSoft)] p-5 text-sm text-[var(--text)] shadow-2xl">
          <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-amber-600 dark:text-amber-300">Demo / Simulated</p>
          <h2 className="mb-2 text-lg font-semibold">Welcome to the Horus demo</h2>
          <p className="mb-4 text-[var(--textSoft)]">
            Horus is a self-hosted multi-agent assistant that answers from your own documents. This demo runs the real web
            client with no backend and no AI model: data and answers are scripted from the test corpus and stay in your
            browser. Pick a guided scenario, or close this and explore freely.
          </p>
          <div className="flex flex-col gap-2">
            {TOURS.map((t) => (
              <button
                key={t.id}
                type="button"
                data-demo-tour={t.id}
                onClick={() => void start(t.id)}
                className="rounded-lg border border-blue-500/40 bg-blue-500/10 px-3 py-2 text-left hover:bg-blue-500/20"
              >
                Scenario {t.number}: {t.label}
              </button>
            ))}
            <button type="button" onClick={close} className="mt-1 rounded-lg px-3 py-2 text-[var(--textSoft)] hover:bg-white/5">
              Explore freely
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (!tour || !step || !state) return null;

  const last = state.index >= tour.steps.length - 1;
  const vw = typeof window === "undefined" ? 1200 : window.innerWidth;
  const vh = typeof window === "undefined" ? 800 : window.innerHeight;
  const width = Math.min(BUBBLE_WIDTH, vw - 16);
  let style: React.CSSProperties;
  if (rect) {
    const left = Math.max(8, Math.min(rect.left, vw - width - 8));
    const below = rect.bottom + 12;
    style = below + 220 < vh ? { top: below, left, width } : { bottom: Math.max(8, vh - rect.top + 12), left, width };
  } else {
    style = { top: "50%", left: "50%", width, transform: "translate(-50%, -50%)" };
  }

  return (
    <>
      {rect && (
        <div
          aria-hidden
          className="pointer-events-none fixed z-[69] rounded-lg ring-2 ring-amber-400 ring-offset-2 ring-offset-transparent transition-all"
          style={{ top: rect.top - 4, left: rect.left - 4, width: rect.width + 8, height: rect.height + 8 }}
        />
      )}
      <div
        role="dialog"
        aria-label={step.title}
        data-testid="demo-tour-bubble"
        className="fixed z-[70] rounded-xl border border-amber-500/50 bg-[var(--bgSoft)] p-4 text-sm text-[var(--text)] shadow-2xl"
        style={style}
      >
        <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-amber-600 dark:text-amber-300">
          Scenario {tour.number} · {tour.label} · step {state.index + 1}/{tour.steps.length} · Demo / Simulated
        </p>
        <h3 className="mb-1 font-semibold">{step.title}</h3>
        <p className="mb-3 text-[var(--textSoft)]">{step.body}</p>
        {step.action === "download-test-files" && (
          <button
            type="button"
            data-demo-download-files
            onClick={downloadTestFiles}
            className="mb-3 w-full rounded-md border border-blue-500/40 bg-blue-500/10 px-3 py-1.5 text-xs hover:bg-blue-500/20"
          >
            Download the 2 test files to upload
          </button>
        )}
        <div className="flex items-center justify-between gap-2">
          <button type="button" onClick={close} className="rounded-md px-2 py-1 text-xs text-[var(--textSoft)] hover:bg-white/5">
            {last ? "Close" : "Exit tour"}
          </button>
          <div className="flex gap-2">
            {state.index > 0 && (
              <button
                type="button"
                onClick={() => setState({ ...state, index: state.index - 1 })}
                className="rounded-md border border-white/15 px-3 py-1 text-xs hover:bg-white/10"
              >
                Back
              </button>
            )}
            {!last && (
              <button
                type="button"
                data-demo-tour-next
                onClick={() => setState({ ...state, index: state.index + 1 })}
                className="rounded-md bg-amber-500 px-3 py-1 text-xs font-semibold text-black hover:bg-amber-400"
              >
                Next
              </button>
            )}
          </div>
        </div>
      </div>
    </>
  );
}

