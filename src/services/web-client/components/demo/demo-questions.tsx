'use client';

import { useEffect, useRef, useState } from "react";
import { IconPlayerPlay } from "@tabler/icons-react";
import { useAuth } from "@/components/auth/auth-provider";
import { DEMO_LABEL } from "@/lib/demo/flag";
import { getDemoDataset } from "@/lib/demo/registry";
import type { DemoRole, DemoScenario } from "@/lib/demo/types";

export interface DemoQuestionsProps {
  /** Selected conversation id ("" when none). */
  conversationId: string;
  /** True while an answer is still playing. */
  busy: boolean;
  /** Put text in the chat box (used for the "typing" animation). */
  onType: (text: string) => void;
  /** Submit the chat form, exactly like clicking Send. */
  onSubmit: () => void;
  /** Open an existing conversation, or start a new one when none exists. */
  onOpenConversation: () => void;
}

const TYPE_TOTAL_MS = 1100;
const SEND_PAUSE_MS = 300;

function visibleScenarios(role: DemoRole | undefined): DemoScenario[] {
  return getDemoDataset().scenarios.filter((s) => !s.roles || (role && s.roles.includes(role)));
}

/**
 * Demo builds only: clickable prepared questions above the chat box. A click
 * types the question into the real chat box and sends it through the real
 * chat flow; the fake backend then plays the scripted answer.
 */
export default function DemoQuestions({
  conversationId,
  busy,
  onType,
  onSubmit,
  onOpenConversation,
}: DemoQuestionsProps) {
  const { user } = useAuth();
  const [playing, setPlaying] = useState<string | null>(null);
  const timers = useRef<number[]>([]);
  const scenarios = visibleScenarios(user?.role as DemoRole | undefined);

  useEffect(
    () => () => {
      timers.current.forEach((t) => window.clearTimeout(t));
    },
    []
  );

  const play = (scenario: DemoScenario) => {
    if (busy || playing) return;
    setPlaying(scenario.id);
    const text = scenario.question;
    const steps = Math.min(text.length, 60);
    const every = TYPE_TOTAL_MS / steps;
    for (let i = 1; i <= steps; i++) {
      const cut = Math.round((text.length * i) / steps);
      timers.current.push(window.setTimeout(() => onType(text.slice(0, cut)), every * i));
    }
    timers.current.push(
      window.setTimeout(() => {
        onSubmit();
        setPlaying(null);
      }, TYPE_TOTAL_MS + SEND_PAUSE_MS)
    );
  };

  return (
    <div className="mb-2" data-testid="demo-questions">
      <div className="mb-1 flex flex-wrap items-center gap-2 text-[11px] text-[var(--textSoft)]">
        <span className="rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 font-semibold text-amber-700 dark:text-amber-300">
          {DEMO_LABEL}
        </span>
        <span className="hidden sm:inline">
          Prepared questions from the test plan. Free text is matched to the closest one, or answered with a demo-only note.
        </span>
        <span className="sm:hidden">Prepared questions: swipe the row, or type your own.</span>
      </div>
      {conversationId ? (
        <div
          data-testid="demo-question-chips"
          className="flex flex-nowrap gap-1.5 overflow-x-auto pb-1 md:max-h-[4.75rem] md:flex-wrap md:overflow-x-visible md:overflow-y-auto"
        >
          {scenarios.map((scenario) => (
            <button
              key={scenario.id}
              type="button"
              data-demo-question={scenario.id}
              disabled={busy || playing !== null}
              onClick={() => play(scenario)}
              title={scenario.question}
              className="inline-flex max-w-[16rem] shrink-0 items-center gap-1 rounded-full border border-blue-500/40 bg-blue-500/10 px-2.5 py-1 text-xs text-[var(--text)] transition hover:bg-blue-500/20 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <IconPlayerPlay className="h-3 w-3 flex-none" stroke={1.5} aria-hidden />
              {scenario.atpRef && (
                <span className="rounded bg-blue-500/20 px-1 text-[10px] font-semibold">{scenario.atpRef}</span>
              )}
              <span className="truncate">{playing === scenario.id ? "Typing…" : scenario.label}</span>
            </button>
          ))}
        </div>
      ) : (
        <button
          type="button"
          onClick={onOpenConversation}
          className="rounded-full border border-blue-500/40 bg-blue-500/10 px-3 py-1 text-xs text-[var(--text)] hover:bg-blue-500/20"
        >
          Open a conversation to play the prepared questions
        </button>
      )}
    </div>
  );
}
