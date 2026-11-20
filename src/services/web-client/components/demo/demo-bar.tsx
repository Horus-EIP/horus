'use client';

import { Suspense, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Button, Group, Modal, Text } from "@mantine/core";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/components/auth/auth-provider";
import { DEMO_LABEL } from "@/lib/demo/flag";
import { getState, subscribe } from "@/lib/demo/engine/state";
import { PERSONA_FOR_ROLE, resetDemo, switchPersona } from "@/lib/demo/engine/session";
import { withBasePath } from "@/utils/base-path";
import type { DemoRole } from "@/lib/demo/types";
import { TOURS } from "@/lib/demo/tours";
import DemoTour, { beginTour, clearTourStorage, useDemoTour } from "@/components/demo/demo-tour";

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

const DEMO_LAYOUT_CSS = [".h-screen{height", ".min-h-screen{min-height", ".max-h-screen{max-height"]
  .map((rule) => `html[data-horus-demo] ${rule}:calc(100vh - var(--demo-bar-h, 0px))}`)
  .join("");

/** Top banner on every page of the demo: label, role switch, reset. */
export default function DemoBar() {
  const { refresh } = useAuth();
  const router = useRouter();
  const pathname = usePathname() ?? "";
  const [loggedIn, username, role] = useDemoSession().split("|");
  const [tour, setTour] = useDemoTour();
  const barRef = useRef<HTMLDivElement | null>(null);

  // The app's full-height layouts (h-screen, min-h-screen, max-h-screen) assume
  // the whole viewport; the sticky bar would push them under it. Publish the
  // bar's height so the demo-only CSS below makes them fit beneath it.
  useEffect(() => {
    const root = document.documentElement;
    root.dataset.horusDemo = "1";
    const bar = barRef.current;
    if (!bar || typeof ResizeObserver === "undefined") return;
    const update = () => root.style.setProperty("--demo-bar-h", `${bar.offsetHeight}px`);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(bar);
    return () => observer.disconnect();
  }, []);

  const onRole = async (next: DemoRole) => {
    if (loggedIn === "1" && next === role) return;
    if (next !== "admin" && pathname.startsWith("/admin")) router.push("/dashboard");
    switchPersona(next);
    await refresh();
    if (pathname.startsWith("/auth")) router.push("/dashboard");
  };

  // In-page confirmation (Mantine modal): browsers and test tools that block
  // native dialogs made a window.confirm() Reset look like it did nothing.
  const [confirmReset, setConfirmReset] = useState(false);

  const onReset = () => {
    setConfirmReset(false);
    setTour(null);
    // Back to the first visit: the welcome with the 3 scenarios shows after the reload.
    clearTourStorage();
    resetDemo();
    // The dashboard always exists after a reset (a stale ?conversation= may not).
    window.location.replace(withBasePath("/dashboard/"));
  };

  return (
    <div
      ref={barRef}
      role="status"
      data-testid="demo-bar"
      className="sticky top-0 z-[60] flex flex-wrap items-center justify-center gap-x-1.5 gap-y-0.5 border-b border-amber-500/40 bg-amber-500/15 px-1.5 py-0.5 text-[11px] text-amber-800 sm:gap-x-3 sm:gap-y-1 sm:px-3 sm:py-1 sm:text-xs dark:text-amber-200"
    >
      <style>{DEMO_LAYOUT_CSS}</style>
      <span className="rounded-full border border-amber-500/50 bg-amber-500/20 px-2 py-0.5 font-semibold uppercase tracking-wide">
        {DEMO_LABEL}
      </span>
      <span className="hidden md:inline">
        No backend, no AI model: data and answers are scripted and everything stays in your browser.
      </span>
      <span className="flex items-center gap-1" aria-label="Demo role">
        <span className="hidden opacity-80 sm:inline">{loggedIn === "1" ? `Signed in as ${username} · role:` : "Sign in as:"}</span>
        {loggedIn !== "1" && <span className="sm:hidden">Sign in:</span>}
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
        <span className="hidden opacity-80 sm:inline">Guided scenario:</span>
        <span className="sm:hidden">Tour</span>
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
        data-demo-reset
        onClick={() => setConfirmReset(true)}
        className="rounded-md border border-amber-500/40 px-2 py-0.5 hover:bg-amber-500/20"
      >
        <span className="sm:hidden">Reset</span>
        <span className="hidden sm:inline">Reset demo</span>
      </button>
      <Modal
        opened={confirmReset}
        onClose={() => setConfirmReset(false)}
        title="Reset the demo?"
        centered
        zIndex={300}
      >
        <Text size="sm" mb="md">
          Your uploads, chats and tasks in this browser are cleared, and the demo starts again with the welcome screen.
        </Text>
        <Group justify="flex-end" gap="sm">
          <Button variant="default" data-testid="demo-reset-cancel" onClick={() => setConfirmReset(false)}>
            Cancel
          </Button>
          <Button color="red" data-testid="demo-reset-confirm" onClick={onReset}>
            Reset demo
          </Button>
        </Group>
      </Modal>
      <Suspense fallback={null}>
        <DemoTour state={tour} setState={setTour} />
      </Suspense>
    </div>
  );
}
