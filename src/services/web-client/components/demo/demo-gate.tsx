'use client';

import { useEffect, useState, type ReactNode } from "react";
import dynamic from "next/dynamic";

/**
 * Demo builds only (rendered by app/layout.tsx when NEXT_PUBLIC_HORUS_DEMO=1).
 * Loads lib/demo/setup.ts, which installs the in-browser fake backend, before
 * any page code runs, so no request can reach a real server.
 */
export function DemoGate({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    import("@/lib/demo/setup")
      .then(({ setupDemo }) => {
        setupDemo();
        if (!cancelled) setReady(true);
      })
      .catch((error: unknown) => {
        if (!cancelled) setFailed(error instanceof Error ? error.message : String(error));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (ready) return <>{children}</>;
  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg)] text-[var(--textSoft)]">
      {failed ? `The demo could not start: ${failed}` : "Starting the Horus demo…"}
    </div>
  );
}

/** The demo bar (banner, role switch, reset), loaded lazily. */
export const DemoChrome = dynamic(() => import("@/components/demo/demo-bar"), { ssr: false });
