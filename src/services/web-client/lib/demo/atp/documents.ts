/**
 * The five ATP v7 corpus documents as demo documents: metadata, summaries and
 * entities. Everything here is taken from the document text in `corpus.ts`;
 * categories and expected entities follow the ATP "Test corpus" table.
 *
 * Graceful degradation: only PRELOADED_FILES are in the knowledge store when
 * the demo opens; the others are uploaded by the tester (ATP F12) and are
 * listed in `knownUploads` (with their `doc-<n>` id) so the upload is analysed
 * instantly with the result the real pipeline gives. pc1's engine then
 * degrades any scenario whose sources are not stored yet (`partialAnswer`
 * or an "Upload <file> to get this source" hint).
 */
import type { DemoDocument, DemoEntity, DemoKnownUpload } from "@/lib/demo/types";
import { ATP_CORPUS } from "@/lib/demo/atp/corpus";

export interface AtpDocSpec {
  /** 1..5, the leading digit of the ATP file name. */
  no: number;
  fileName: string;
  /** Expected auto-detected category from the ATP (Info & Access tab). */
  category: string;
  document_type: string;
  /** Issue / signature date of the document (ISO). */
  date: string;
  summary: string;
  entities: DemoEntity[];
  confidence_score: number;
}

export const ATP_FILE_NAMES = {
  finance: "1_Q4_2025_Financial_Report.md",
  handbook: "2_Employee_Handbook.md",
  compliance: "3_Compliance_Guidelines.md",
  expense: "4_Expense_Policy.md",
  itSecurity: "5_IT_Security_Policy.md",
} as const;

/** In the store when the demo opens (Loup's decision). The handbook (HR) and the IT policy are uploaded in F12. */
export const PRELOADED_FILES: readonly string[] = [
  ATP_FILE_NAMES.finance,
  ATP_FILE_NAMES.compliance,
  ATP_FILE_NAMES.expense,
];

export const ATP_DOC_SPECS: readonly AtpDocSpec[] = [
  {
    no: 1,
    fileName: ATP_FILE_NAMES.finance,
    category: "Finance",
    document_type: "financial_report",
    date: "2026-01-18",
    summary:
      "FinCorp's Q4 2025 financial report: total revenue of $4.2M (up 12% year-over-year), operating expenses of $3.1M and a net operating income of $1.1M, with full-year 2025 revenue of $15.8M. It breaks revenue down by segment, lists operating expenses and the Travel & Entertainment overage, the three enterprise clients onboarded, and the MiCA risk for the Singapore crypto advisory line.",
    entities: [
      { type: "amount", value: "$4.2M" },
      { type: "amount", value: "$3.1M" },
      { type: "amount", value: "$1.1M" },
      { type: "amount", value: "$15.8M" },
      { type: "amount", value: "$265,000" },
      { type: "date", value: "Q4 2025" },
      { type: "date", value: "January 18, 2026" },
      { type: "person", value: "John Smith" },
      { type: "person", value: "Sarah Johnson" },
      { type: "person", value: "Michael Brown" },
      { type: "organization", value: "Acme Bank" },
      { type: "organization", value: "Meridian Holdings" },
      { type: "organization", value: "Kestrel Capital" },
      { type: "regulation", value: "MiCA" },
    ],
    confidence_score: 0.96,
  },
  {
    no: 2,
    fileName: ATP_FILE_NAMES.handbook,
    category: "HR",
    document_type: "handbook",
    date: "2025-12-15",
    summary:
      "FinCorp's Employee Handbook, version 3.2, effective January 1, 2026: working hours and the hybrid policy (in office at least 3 days per week), paid time off by tenure, compensation and benefits, expense reimbursement pointers, confidentiality, code of conduct, termination notice periods and grievances.",
    entities: [
      { type: "person", value: "Sarah Johnson" },
      { type: "person", value: "Rachel Garcia" },
      { type: "date", value: "January 1, 2026" },
      { type: "date", value: "December 15, 2025" },
      { type: "amount", value: "$5,000" },
    ],
    confidence_score: 0.93,
  },
  {
    no: 3,
    fileName: ATP_FILE_NAMES.compliance,
    category: "Compliance",
    document_type: "policy",
    date: "2025-12-22",
    summary:
      "FinCorp's Compliance Guidelines, version 2.1: regulatory scope (SEC, FINRA, SOX, GDPR, MiCA, MAS), GDPR obligations and upcoming deadlines, SOX controls, anti-money laundering, insider trading rules, MiCA readiness, data classification and reporting channels. Compliance Officer and DPO: Michael Brown.",
    entities: [
      { type: "regulation", value: "GDPR" },
      { type: "regulation", value: "SOX" },
      { type: "regulation", value: "MiCA" },
      { type: "regulation", value: "FINRA" },
      { type: "date", value: "June 30, 2026" },
      { type: "date", value: "March 1, 2026" },
      { type: "date", value: "March 31, 2026" },
      { type: "date", value: "December 22, 2025" },
      { type: "person", value: "Michael Brown" },
      { type: "person", value: "Priya Patel" },
      { type: "person", value: "John Smith" },
    ],
    confidence_score: 0.94,
  },
  {
    no: 4,
    fileName: ATP_FILE_NAMES.expense,
    category: "Finance",
    document_type: "policy",
    date: "2025-12-20",
    summary:
      "FinCorp's Expense Reimbursement Policy, version 4.0: general rules (receipts from $25, reports within 30 days), limits for travel, meals and other categories, the approval workflow by amount (above $5,000 the COO approves), pre-approval of overages, corporate credit cards and non-reimbursable items.",
    entities: [
      { type: "amount", value: "$25" },
      { type: "amount", value: "$500" },
      { type: "amount", value: "$2,000" },
      { type: "amount", value: "$5,000" },
      { type: "amount", value: "$25,000" },
      { type: "date", value: "January 1, 2026" },
      { type: "date", value: "December 20, 2025" },
      { type: "person", value: "Sarah Johnson" },
      { type: "person", value: "John Smith" },
    ],
    confidence_score: 0.92,
  },
  {
    no: 5,
    fileName: ATP_FILE_NAMES.itSecurity,
    category: "IT",
    document_type: "policy",
    date: "2025-12-28",
    summary:
      "FinCorp's IT Security Policy, version 5.0: identity and access (14-character passwords, mandatory MFA, least privilege), device and network security, data handling, incident response with severity SLAs, security of the Horus platform, training and enforcement. Owner: Priya Patel, CISO.",
    entities: [
      { type: "system", value: "MFA" },
      { type: "system", value: "VPN" },
      { type: "system", value: "EDR" },
      { type: "system", value: "MDM" },
      { type: "system", value: "Horus" },
      { type: "role", value: "CISO" },
      { type: "person", value: "Priya Patel" },
      { type: "person", value: "Alice Chen" },
      { type: "date", value: "January 1, 2026" },
      { type: "date", value: "December 28, 2025" },
      { type: "date", value: "March 31, 2026" },
    ],
    confidence_score: 0.91,
  },
];

export function atpContent(fileName: string): string {
  const file = ATP_CORPUS.find((f) => f.fileName === fileName);
  if (!file) throw new Error(`Unknown ATP corpus file: ${fileName}`);
  return file.content;
}

export function atpDocId(no: number): string {
  return `doc-${no}`;
}

export function atpSpec(fileName: string): AtpDocSpec {
  const spec = ATP_DOC_SPECS.find((s) => s.fileName.toLowerCase() === fileName.toLowerCase());
  if (!spec) throw new Error(`Unknown ATP document: ${fileName}`);
  return spec;
}

/** Id of an ATP file ("doc-<n>"), or null for a file outside the ATP corpus. */
export function atpDocIdForTitle(title: string): string | null {
  const spec = ATP_DOC_SPECS.find((s) => s.fileName.toLowerCase() === title.toLowerCase());
  return spec ? atpDocId(spec.no) : null;
}

function utf8Size(text: string): number {
  return new TextEncoder().encode(text).length;
}

function firstParagraph(content: string): string {
  const body = content
    .split("\n")
    .filter((l) => l.trim() && !l.startsWith("#") && !l.startsWith("**") && l.trim() !== "---")
    .join(" ");
  return body.length > 240 ? `${body.slice(0, 237)}...` : body;
}

function buildDocument(spec: AtpDocSpec): DemoDocument {
  const content = atpContent(spec.fileName);
  return {
    id: atpDocId(spec.no),
    title: spec.fileName,
    category: spec.category,
    document_type: spec.document_type,
    date: spec.date,
    size: utf8Size(content),
    summary: spec.summary,
    excerpt: firstParagraph(content),
    content,
    entities: spec.entities,
    confidence_score: spec.confidence_score,
  };
}

/** The documents in the knowledge store when the demo opens (and after Reset). */
export function preloadedDocuments(): DemoDocument[] {
  return ATP_DOC_SPECS.filter((s) => PRELOADED_FILES.includes(s.fileName)).map(buildDocument);
}

/** Every ATP document, as the knowledge store holds it once all 5 are uploaded. */
export function allAtpDocuments(): DemoDocument[] {
  return ATP_DOC_SPECS.map(buildDocument);
}

/** Analysis of the five ATP files, keyed by lowercase file name (uploads in F12, re-uploads after F15). */
export function atpKnownUploads(): Record<string, DemoKnownUpload> {
  const out: Record<string, DemoKnownUpload> = {};
  for (const spec of ATP_DOC_SPECS) {
    const doc = buildDocument(spec);
    out[spec.fileName.toLowerCase()] = {
      id: doc.id,
      title: doc.title,
      category: doc.category,
      document_type: doc.document_type,
      summary: doc.summary,
      excerpt: doc.excerpt,
      content: doc.content,
      entities: doc.entities,
      confidence_score: doc.confidence_score,
    };
  }
  return out;
}
