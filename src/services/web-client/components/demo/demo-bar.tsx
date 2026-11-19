'use client';

import { Suspense, useSyncExternalStore } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/components/auth/auth-provider";
import { DEMO_LABEL } from "@/lib/demo/flag";
import { getState, subscribe } from "@/lib/demo/engine/state";
import { PERSONA_FOR_ROLE, resetDemo, switchPersona } from "@/lib/demo/engine/session";
import type { DemoRole } from "@/lib/demo/types";
import { TOURS } from "@/lib/demo/tours";
import DemoTour, { beginTour, useDemoTour } from "@/components/demo/demo-tour";

const ROLES: { role: DemoRole; label: string }[] = [
  { role: "user", label: "User" },
  { role: "manager", label: "Manager" },
  { role: "admin", label: "Admin" },
];

function useDemoSession() {
  return useSyncExternalStore(
    subscribe,
    () => {
      const s = getState();
      return `${s.loggedIn ? 1 : 0}|${s.username}|${s.users.find((u) => u.username === s.username)?.role ?? ""}`;
    },
    () => "0||"
  );
}

/** Top banner on every page of the demo: label, role switch, reset. */
export default function DemoBar() {
  const { refresh } = useAuth();
  const router = useRouter();
  const pathname = usePathname() ?? "";
  const [loggedIn, username, role] = useDemoSession().split("|");
  const [tour, setTour] = useDemoTour();

  const onRole = async (next: DemoRole) => {
    if (loggedIn === "1" && next === role) return;
    if (next !== "admin" && pathname.startsWith("/admin")) router.push("/dashboard");
    switchPersona(next);
    await refresh();
    if (pathname.startsWith("/auth")) router.push("/dashboard");
  };

  const onReset = () => {
    if (!window.confirm("Reset the demo? Your uploads, chats and tasks in this browser are cleared.")) return;
    setTour(null);
    resetDemo();
    window.location.reload();
  };

  return (
    <div
      role="status"
      data-testid="demo-bar"
      className="sticky top-0 z-[60] flex flex-wrap items-center justify-center gap-x-3 gap-y-1 border-b border-amber-500/40 bg-amber-500/15 px-3 py-1 text-xs text-amber-800 dark:text-amber-200"
    >
      <span className="rounded-full border border-amber-500/50 bg-amber-500/20 px-2 py-0.5 font-semibold uppercase tracking-wide">
        {DEMO_LABEL}
      </span>
      <span className="hidden md:inline">
        No backend, no AI model: data and answers are scripted and everything stays in your browser.
      </span>
      <span className="flex items-center gap-1" aria-label="Demo role">
        <span className="opacity-80">{loggedIn === "1" ? `Signed in as ${username} · role:` : "Sign in as:"}</span>
        {ROLES.map(({ role: r, label }) => (
          <button
            key={r}
            type="button"
            data-demo-role={r}
            title={`Switch to ${PERSONA_FOR_ROLE[r]}`}
            onClick={() => void onRole(r)}
            aria-pressed={loggedIn === "1" && role === r}
            className={`rounded-md border px-2 py-0.5 font-medium transition ${
              loggedIn === "1" && role === r
                ? "border-amber-500 bg-amber-500 text-black"
                : "border-amber-500/40 hover:bg-amber-500/20"
            }`}
          >
            {label}
          </button>
        ))}
      </span>
      <span className="flex items-center gap-1" aria-label="Guided scenarios">
        <span className="opacity-80">Guided scenario:</span>
        {TOURS.map((t) => (
          <button
            key={t.id}
            type="button"
            data-demo-tour={t.id}
            title={`Scenario ${t.number}: ${t.label}`}
            onClick={() => {
              if (t.id !== "admin" && pathname.startsWith("/admin")) router.push("/dashboard");
              void beginTour(t.id, refresh, setTour);
            }}
            aria-pressed={tour?.tourId === t.id}
            className={`rounded-md border px-1.5 py-0.5 font-medium transition ${
              tour?.tourId === t.id ? "border-amber-500 bg-amber-500 text-black" : "border-amber-500/40 hover:bg-amber-500/20"
            }`}
          >
            {t.number}
          </button>
        ))}
      </span>
      <button
        type="button"
        onClick={onReset}
        className="rounded-md border border-amber-500/40 px-2 py-0.5 hover:bg-amber-500/20"
      >
        Reset demo
      </button>
      <Suspense fallback={null}>
        <DemoTour state={tour} setState={setTour} />
      </Suspense>
    </div>
  );
}
