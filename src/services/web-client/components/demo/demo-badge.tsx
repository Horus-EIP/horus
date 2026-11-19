import { DEMO_LABEL, IS_DEMO } from "@/lib/demo/flag";

/** "Demo / Simulated" chip for simulated widgets. Renders nothing outside a demo build. */
export function DemoBadge({ text = DEMO_LABEL }: { text?: string }) {
  if (!IS_DEMO) return null;
  return (
    <span
      data-testid="demo-badge"
      className="inline-flex items-center rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[11px] font-semibold text-amber-700 dark:text-amber-300"
      title="Demo: simulated data, no backend runs"
    >
      {text}
    </span>
  );
}
