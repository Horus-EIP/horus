/**
 * Default question matcher: maps typed free text to the closest prepared
 * question by word overlap (question words + scenario keywords), or null when
 * nothing is close enough, so the "demo only" fallback answers.
 */
import type { DemoQuestionMatcher, DemoScenario } from "@/lib/demo/types";

const STOPWORDS = new Set(
  "a an the of to in on for and or is are was were be our we you your i me my it its this that what which who whom how when where why do does did can could should would will with by at from as about any all against than then there their them they into out up so if not no".split(
    " "
  )
);

export function wordsOf(text: string): string[] {
  return text
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[^a-z0-9$€%.\s-]/g, " ")
    .split(/[\s-]+/)
    .map((w) => w.replace(/^[.]+|[.]+$/g, ""))
    .map((w) => (w.length > 4 && w.endsWith("s") ? w.slice(0, -1) : w))
    .filter((w) => w.length > 1 && !STOPWORDS.has(w));
}

/** Score in [0, 1]: share of the typed words found in the scenario's vocabulary. */
export function scoreScenario(question: string, scenario: DemoScenario): number {
  const typed = new Set(wordsOf(question));
  if (typed.size === 0) return 0;
  const vocabulary = new Set([...wordsOf(scenario.question), ...scenario.keywords.flatMap(wordsOf)]);
  let hits = 0;
  typed.forEach((w) => {
    if (vocabulary.has(w)) hits += 1;
  });
  const exact = question.trim().toLowerCase() === scenario.question.trim().toLowerCase() ? 1 : 0;
  return Math.max(exact, hits / typed.size);
}

export const MATCH_THRESHOLD = 0.45;

export const defaultQuestionMatcher: DemoQuestionMatcher = {
  match(question, scenarios) {
    let best: DemoScenario | null = null;
    let bestScore = 0;
    for (const scenario of scenarios) {
      const score = scoreScenario(question, scenario);
      if (score > bestScore) {
        best = scenario;
        bestScore = score;
      }
    }
    return bestScore >= MATCH_THRESHOLD ? best : null;
  },
};
