/**
 * Side table for the scripted questions (keyed by scenario id).
 *
 * Graceful degradation itself is done by the engine (pc1's
 * `withKnowledgeStore`): it drops the sources that are not in the knowledge
 * store and plays `partialAnswer` (or only an upload hint). This table carries
 * what the contract does not: where each scenario comes from, which documents
 * it needs, and the evidence behind every fact (checked by a test).
 */

/** A fact an answer states, and the exact text in the corpus that backs it. */
export interface AtpEvidence {
  /** Corpus file name, e.g. "1_Q4_2025_Financial_Report.md". */
  file: string;
  /** Single-line substring of that file (a test checks it verbatim). */
  text: string;
}

export interface AtpScenarioMeta {
  /** "ATP" = a Reference query / Test Plan scenario; "derived" = written from the documents. */
  origin: "ATP" | "derived";
  /** Corpus files the full answer cites (the ones not pre-loaded must be uploaded first). */
  requiresDocuments: string[];
  /** Evidence for the full `answer`. */
  evidence: AtpEvidence[];
  /** Evidence for `partialAnswer` (when the scenario has one). */
  partialEvidence?: AtpEvidence[];
}
