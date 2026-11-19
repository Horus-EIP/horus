import { readFileSync } from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { registerDemoDataset, registerDemoProvider, resetDemoRegistryForTests, getDemoDataset } from "@/lib/demo/registry";
import { placeholderDataset } from "@/lib/demo/placeholder/dataset";
import { defaultQuestionMatcher } from "@/lib/demo/engine/matcher";
import { defaultUploadAnalyzer } from "@/lib/demo/engine/analyzer";
import { registerDemoPlugins } from "@/lib/demo/plugins";
import { ATP_CORPUS } from "@/lib/demo/atp/corpus";
import { ATP_DOC_SPECS, PRELOADED_FILES, atpDocId } from "@/lib/demo/atp/documents";
import { chunkDocument } from "@/lib/demo/atp/chunks";
import { atpDataset } from "@/lib/demo/atp/dataset";
import { ATP_SCENARIOS, ATP_SCENARIO_META } from "@/lib/demo/atp/scenarios";
import { resetState } from "@/lib/demo/engine/state";
import { scenarioFor } from "@/lib/demo/engine/playback";
import { storeUploadedFiles } from "@/lib/demo/engine/backend";

const REPO_ROOT = path.resolve(__dirname, "../../../..");
const lf = (text: string) => text.replace(/\r\n?/g, "\n");
const corpusText = (file: string) => ATP_CORPUS.find((f) => f.fileName === file)!.content;

describe("ATP corpus copy", () => {
  it("is identical to demo_assets/ (LF line endings)", () => {
    expect(ATP_CORPUS).toHaveLength(5);
    for (const file of ATP_CORPUS) {
      const onDisk = lf(readFileSync(path.join(REPO_ROOT, "demo_assets", file.fileName), "utf8"));
      expect(file.content).toBe(onDisk);
    }
  });
});

describe("ATP documents", () => {
  const data = atpDataset(0);

  it("pre-loads the report, the compliance guidelines and the expense policy; ids are doc-1..doc-5", () => {
    expect(data.documents!.map((d) => d.title)).toEqual(PRELOADED_FILES);
    expect(data.documents!.map((d) => d.id)).toEqual(["doc-1", "doc-3", "doc-4"]);
  });

  it("uses the categories the ATP expects", () => {
    const expected: Record<string, string> = {
      "1_Q4_2025_Financial_Report.md": "Finance",
      "2_Employee_Handbook.md": "HR",
      "3_Compliance_Guidelines.md": "Compliance",
      "4_Expense_Policy.md": "Finance",
      "5_IT_Security_Policy.md": "IT",
    };
    for (const spec of ATP_DOC_SPECS) expect(spec.category).toBe(expected[spec.fileName]);
  });

  it("knows the analysis of all 5 files, with their doc ids and the full text", () => {
    const known = data.knownUploads!;
    expect(Object.keys(known).sort()).toEqual(ATP_CORPUS.map((f) => f.fileName.toLowerCase()).sort());
    for (const spec of ATP_DOC_SPECS) {
      const entry = known[spec.fileName.toLowerCase()];
      expect(entry.id).toBe(atpDocId(spec.no));
      expect(entry.content).toBe(corpusText(spec.fileName));
      expect(entry.summary.length).toBeGreaterThan(40);
      expect(entry.entities?.length).toBeGreaterThan(0);
    }
  });

  it("only states entities that appear in the document text", () => {
    for (const spec of ATP_DOC_SPECS) {
      const text = corpusText(spec.fileName);
      for (const e of spec.entities) {
        if (e.type === "role") continue;
        const variants = [e.value, e.value.replace(/K$/, "K")];
        expect(variants.some((v) => text.includes(v)), `${spec.fileName}: ${e.value}`).toBe(true);
      }
    }
  });

  it("is a pure function of now (same input, same output; seed times move with now)", () => {
    expect(atpDataset(1_000)).toEqual(atpDataset(1_000));
    const a = atpDataset(0).tasks![0].created_at;
    const b = atpDataset(86_400_000).tasks![0].created_at;
    expect(Date.parse(b) - Date.parse(a)).toBe(86_400_000);
  });

  it("seeds only task ids from the pool and agents the scenarios use", () => {
    expect(data.tasks!.map((t) => t.id)).toEqual(["demo-task-001", "demo-task-002", "demo-task-003"]);
    const names = new Set(data.agents!.map((a) => a.name));
    for (const s of ATP_SCENARIOS) expect(names.has(s.agentName), s.id).toBe(true);
    for (const s of ATP_SCENARIOS) for (const st of s.subtasks ?? []) expect(names.has(st.agentName)).toBe(true);
    for (const u of data.users!) expect(JSON.stringify(u)).not.toMatch(/pass/i);
  });
});

describe("ATP scenarios", () => {
  const titleToFile = new Map(ATP_DOC_SPECS.map((s) => [atpDocId(s.no), s.fileName]));

  it("has unique ids and questions, and every scenario has a side-table entry", () => {
    expect(new Set(ATP_SCENARIOS.map((s) => s.id)).size).toBe(ATP_SCENARIOS.length);
    expect(new Set(ATP_SCENARIOS.map((s) => s.question)).size).toBe(ATP_SCENARIOS.length);
    for (const s of ATP_SCENARIOS) expect(ATP_SCENARIO_META[s.id], s.id).toBeDefined();
  });

  it("carries the ATP reference queries verbatim (F18, F19, F20, F25)", () => {
    const q = (ref: string) => ATP_SCENARIOS.find((s) => s.atpRef === ref)!.question;
    expect(q("F18")).toBe("What was our Q4 2025 revenue?");
    expect(q("F19")).toBe("Compare our Q4 spend against what the expense policy allows and flag anything out of policy.");
    expect(q("F20")).toBe("What is the capital of Peru?");
    expect(q("F25")).toBe("Summarise the Q4 financial report");
  });

  it("references documents and sections that exist, and needs the documents it cites", () => {
    for (const s of ATP_SCENARIOS) {
      const meta = ATP_SCENARIO_META[s.id];
      for (const src of s.sources) {
        const file = titleToFile.get(src.doc_id!);
        expect(file, `${s.id}: ${src.doc_id}`).toBe(src.title);
        const chunk = chunkDocument(src.doc_id!, corpusText(file!)).find((c) => c.chunkId === src.chunk_id);
        expect(chunk, `${s.id}: ${src.chunk_id}`).toBeDefined();
        expect(chunk!.page).toBe(src.page);
        expect(meta.requiresDocuments).toContain(file);
      }
      expect(new Set(meta.requiresDocuments)).toEqual(new Set(s.sources.map((x) => x.title)));
    }
  });

  it("has plausible token usage and a complete thought process", () => {
    for (const s of ATP_SCENARIOS) {
      expect(s.tokens.prompt).toBeGreaterThan(0);
      expect(s.tokens.generated).toBeGreaterThan(0);
      const types = s.steps.map((st) => st.stepType);
      expect(types).toContain("routing");
      expect(types).toContain("retrieval.start");
      expect(types).toContain("retrieval.results");
      const done = s.steps.find((st) => st.stepType === "reasoning.done")!;
      expect(done.metadata).toMatchObject({ prompt_tokens: s.tokens.prompt, generated_tokens: s.tokens.generated });
      for (const st of s.steps) expect(st.delayMs).toBeGreaterThan(0);
    }
  });

  it("grounds every declared fact: each evidence snippet is a substring of its document", () => {
    for (const s of ATP_SCENARIOS) {
      const meta = ATP_SCENARIO_META[s.id];
      for (const ev of [...meta.evidence, ...(meta.partialEvidence ?? [])]) {
        expect(corpusText(ev.file).includes(ev.text), `${s.id}: ${ev.text}`).toBe(true);
      }
      // every cited document contributes at least one piece of evidence
      for (const title of new Set(s.sources.map((x) => x.title))) {
        expect(meta.evidence.some((e) => e.file === title), `${s.id}: no evidence from ${title}`).toBe(true);
      }
    }
  });

  it("writes no figure the documents do not contain (amounts and percentages)", () => {
    for (const s of ATP_SCENARIOS) {
      const meta = ATP_SCENARIO_META[s.id];
      const files = new Set(meta.requiresDocuments);
      const text = Array.from(files).map(corpusText).join("\n");
      for (const answer of [s.answer, s.partialAnswer].filter(Boolean) as string[]) {
        const figures = answer.match(/\$[\d,.]+[MK]?|\d+(?:\.\d+)?%/g) ?? [];
        for (const f of figures) {
          const bare = f.replace(/[.,]$/, "");
          if (s.question.includes(bare)) continue;
          expect(text.includes(bare), `${s.id}: ${bare}`).toBe(true);
        }
      }
    }
  });

  it("answers in lists, not tables (the chat renders without GFM)", () => {
    for (const s of ATP_SCENARIOS) expect(s.answer).not.toMatch(/^\s*\|.*\|\s*$/m);
  });

  it("is reachable: every prepared question matches its own scenario", () => {
    for (const s of ATP_SCENARIOS) expect(defaultQuestionMatcher.match(s.question, ATP_SCENARIOS)?.id).toBe(s.id);
    expect(defaultQuestionMatcher.match("tell me a joke about cats", ATP_SCENARIOS)).toBeNull();
  });

  it("has a partial answer for questions that mix pre-loaded and to-upload documents", () => {
    const gdpr = ATP_SCENARIOS.find((s) => s.id === "gdpr-breach-deadlines")!;
    expect(gdpr.partialAnswer).toContain("72 hours");
    expect(gdpr.partialAnswer).not.toMatch(/1 hour/);
    const toUpload = ["2_Employee_Handbook.md", "5_IT_Security_Policy.md"];
    for (const s of ATP_SCENARIOS) {
      const meta = ATP_SCENARIO_META[s.id];
      const needsUpload = meta.requiresDocuments.filter((f) => toUpload.includes(f));
      const hasPreloaded = meta.requiresDocuments.some((f) => PRELOADED_FILES.includes(f));
      if (needsUpload.length && hasPreloaded) expect(s.partialAnswer, s.id).toBeTruthy();
    }
  });
});

describe("ATP dataset in the real engine (graceful degradation)", () => {
  beforeEach(() => {
    window.localStorage.clear();
    resetDemoRegistryForTests();
    registerDemoDataset((now) => placeholderDataset(now));
    registerDemoProvider("uploadAnalyzer", defaultUploadAnalyzer);
    registerDemoProvider("questionMatcher", defaultQuestionMatcher);
    registerDemoPlugins();
    resetState();
  });
  afterEach(() => resetDemoRegistryForTests());

  it("replaces the placeholder dataset", () => {
    expect(getDemoDataset(0).scenarios.map((s) => s.id)).toEqual(ATP_SCENARIOS.map((s) => s.id));
  });

  it("plays a hint, then the full answer with its source once the file is uploaded, then a hint again after the delete", async () => {
    const question = "What are the password requirements?";
    const before = scenarioFor(question);
    expect(before.sources).toEqual([]);
    expect(before.answer).toContain("Upload **5_IT_Security_Policy.md**");
    expect(before.answer).not.toContain("14 characters");

    await storeUploadedFiles([new File([corpusText("5_IT_Security_Policy.md")], "5_IT_Security_Policy.md")]);
    const after = scenarioFor(question);
    expect(after.answer).toContain("14 characters");
    expect(after.sources.map((s) => s.title)).toEqual(["5_IT_Security_Policy.md"]);
  });

  it("answers from the pre-loaded documents only while a source is missing (partial answer)", () => {
    const partial = scenarioFor("How quickly must we report a personal data breach?");
    expect(partial.answer).toContain("72 hours");
    expect(partial.answer).toContain("Upload **5_IT_Security_Policy.md**");
    expect(partial.sources.map((s) => s.title)).toEqual(["3_Compliance_Guidelines.md"]);
  });

  it("plays the F19 answer in full with both pre-loaded sources", () => {
    const full = scenarioFor("Compare our Q4 spend against what the expense policy allows and flag anything out of policy.");
    expect(full.sources.map((s) => s.title)).toEqual(["1_Q4_2025_Financial_Report.md", "4_Expense_Policy.md"]);
    expect(full.answer).toContain("$55K overage (+26%)");
  });
});
