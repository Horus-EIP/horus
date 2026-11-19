/**
 * Default upload analyzer: the "automatic analysis" of a file the tester
 * uploads in the demo. It runs in the browser on the file's own text (simple
 * keyword rules, no model) and nothing is sent anywhere.
 */
import type { DemoEntity, DemoUploadAnalyzer } from "@/lib/demo/types";

const CATEGORY_RULES: { category: string; type: string; words: string[] }[] = [
  { category: "Finance", type: "financial_report", words: ["revenue", "expense", "budget", "invoice", "profit", "quarter", "q1", "q2", "q3", "q4", "cfo", "reimbursement", "payment"] },
  { category: "HR", type: "handbook", words: ["employee", "vacation", "leave", "handbook", "hiring", "salary", "benefits", "onboarding", "hr"] },
  { category: "Compliance", type: "policy", words: ["compliance", "gdpr", "regulation", "aml", "sox", "mica", "audit", "dpo", "kyc"] },
  { category: "IT", type: "policy", words: ["password", "security", "mfa", "vpn", "incident", "encryption", "firewall", "ciso", "laptop"] },
];

const TEXT_EXTENSIONS = /\.(md|txt|csv|json|ya?ml|env|ini|cfg|conf|log|xml|html?)$/i;
const MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December";

export function isTextFile(name: string): boolean {
  return TEXT_EXTENSIONS.test(name);
}

function entitiesOf(text: string): DemoEntity[] {
  const found: DemoEntity[] = [];
  const add = (type: string, value: string) => {
    if (found.length < 12 && !found.some((e) => e.type === type && e.value === value)) found.push({ type, value });
  };
  for (const m of text.matchAll(/(?:\$|EUR\s?|€)\s?\d[\d,.]*\s?[KMB]?/g)) add("amount", m[0].trim());
  for (const m of text.matchAll(new RegExp(`(?:${MONTHS}) \\d{1,2}, \\d{4}`, "g"))) add("date", m[0]);
  for (const m of text.matchAll(/\bQ[1-4] \d{4}\b/g)) add("date", m[0]);
  for (const m of text.matchAll(/\b([A-Z][a-z]+ [A-Z][a-z]+)(?=,| \()/g)) add("person", m[1]);
  return found;
}

function summaryOf(text: string): string {
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.replace(/^#+\s*|\*\*/g, "").trim())
    .filter((l) => l.length > 0 && !/^[-|=]+$/.test(l));
  const summary = lines.slice(0, 3).join(" · ");
  return summary.length > 220 ? `${summary.slice(0, 217)}…` : summary;
}

export const defaultUploadAnalyzer: DemoUploadAnalyzer = {
  analyze(file) {
    if (!isTextFile(file.name)) {
      return {
        category: "General",
        document_type: file.name.split(".").pop()?.toLowerCase() ?? "file",
        summary: "Demo: this file stays in your browser. Only text files are analysed in the demo.",
        excerpt: "",
        content: "",
        entities: [],
        confidence_score: 0.3,
      };
    }
    const haystack = `${file.name} ${file.text}`.toLowerCase();
    let best = { category: "General", type: "document" };
    let bestScore = 0;
    for (const rule of CATEGORY_RULES) {
      const score = rule.words.reduce((n, w) => n + (haystack.split(w).length - 1), 0);
      if (score > bestScore) {
        best = { category: rule.category, type: rule.type };
        bestScore = score;
      }
    }
    const content = file.text.slice(0, 20000);
    return {
      category: best.category,
      document_type: best.type,
      summary: summaryOf(content) || "Empty document.",
      excerpt: content.replace(/\s+/g, " ").slice(0, 300),
      content,
      entities: entitiesOf(content),
      confidence_score: bestScore > 0 ? Math.min(0.95, 0.5 + bestScore * 0.05) : 0.4,
    };
  },
};
