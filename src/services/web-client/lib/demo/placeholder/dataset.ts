/**
 * PLACEHOLDER dataset so the demo runs before pc2's ATP dataset lands.
 * pc2's `registerDemoDataset(...)` in lib/demo/plugins/index.ts replaces any key.
 * Facts are quoted from demo_assets/ (ATP v7 corpus); nothing is invented.
 */
import type {
  DemoAgent,
  DemoDataset,
  DemoDocument,
  DemoScenario,
  DemoSource,
  DemoTask,
  DemoUser,
} from "@/lib/demo/types";
import { demoTaskId } from "@/lib/demo/task-ids";

const DAY = 24 * 60 * 60 * 1000;

/** Seed timestamps are relative to "now" at reset, so the demo always looks recent. */
export function ago(ms: number, now: number = Date.now()): string {
  return new Date(now - ms).toISOString();
}

export const AGENT_IDS = {
  general: "6f1c2a10-0001-4a1e-9d10-000000000001",
  finance: "6f1c2a10-0002-4a1e-9d10-000000000002",
  compliance: "6f1c2a10-0003-4a1e-9d10-000000000003",
  hr: "6f1c2a10-0004-4a1e-9d10-000000000004",
  researcher: "6f1c2a10-0005-4a1e-9d10-000000000005",
  fincorp: "6f1c2a10-0006-4a1e-9d10-000000000006",
} as const;

function agents(now: number): DemoAgent[] {
  const created = ago(6 * DAY, now);
  const beat = ago(4000, now);
  return [
    {
      id: AGENT_IDS.general,
      name: "General-Assistant",
      skills: ["knowledge_retrieval", "decision_making", "rag_pipeline"],
      status: "active",
      description: "Catch-all assistant: answers from the knowledge store when no specialist matches.",
      created_at: created,
      last_heartbeat: beat,
    },
    {
      id: AGENT_IDS.finance,
      name: "Finance-Analyst",
      skills: [
        "financial_analysis",
        "quarterly_report_qa",
        "revenue_breakdown",
        "expense_review",
        "budget_summary",
        "knowledge_retrieval",
      ],
      status: "active",
      description: "Reads the financial report and the expense policy: revenue, spend, budgets.",
      created_at: created,
      last_heartbeat: beat,
    },
    {
      id: AGENT_IDS.compliance,
      name: "Compliance-Officer",
      skills: ["compliance_check", "policy_review", "gdpr", "sox", "mica", "it_security_policy", "knowledge_retrieval"],
      status: "active",
      description: "Policy and compliance reviewer grounded in the Compliance Guidelines and IT Security Policy.",
      created_at: created,
      last_heartbeat: beat,
    },
    {
      id: AGENT_IDS.hr,
      name: "HR-Assistant",
      skills: ["hr_policy", "employee_handbook", "leave_policy", "benefits_qa", "expense_review", "knowledge_retrieval"],
      status: "active",
      description: "Answers from the Employee Handbook: leave, remote work, benefits, conduct.",
      created_at: created,
      last_heartbeat: beat,
    },
    {
      id: AGENT_IDS.researcher,
      name: "Researcher",
      skills: ["research", "literature_review", "citation_lookup", "knowledge_retrieval"],
      status: "inactive",
      description: "Research and citation lookup.",
      created_at: created,
      last_heartbeat: ago(2 * DAY, now),
    },
    {
      id: AGENT_IDS.fincorp,
      name: "FinCorp-Analyst",
      skills: ["financial_analysis", "compliance", "reporting", "document_qa"],
      status: "active",
      description: "Financial analyst agent (registered in ATP scenario F8).",
      created_at: ago(2 * DAY, now),
      last_heartbeat: beat,
    },
  ];
}

const USERS: DemoUser[] = [
  { id: 1, username: "admin", role: "admin", is_active: true },
  { id: 2, username: "horus.admin", role: "admin", is_active: true },
  { id: 3, username: "horus.manager", role: "manager", is_active: true },
  { id: 4, username: "horus.user", role: "user", is_active: true },
  { id: 5, username: "horus.user2", role: "user", is_active: true },
];

function doc(
  id: string,
  title: string,
  category: string,
  document_type: string,
  size: number,
  summary: string,
  now: number
): DemoDocument {
  return {
    id,
    title,
    category,
    document_type,
    date: ago(3 * DAY, now).slice(0, 10),
    size,
    summary,
    excerpt: summary,
    content: "",
    confidence_score: 0.9,
  };
}

function documents(now: number): DemoDocument[] {
  return [
    doc("doc-1", "1_Q4_2025_Financial_Report.md", "Finance", "financial_report", 3082,
      "FinCorp Q4 2025: revenue $4.2M (+12% YoY), operating expenses $3.1M, net operating income $1.1M. Signed by John Smith, CFO, January 18, 2026.", now),
    doc("doc-2", "2_Employee_Handbook.md", "HR", "handbook", 3267,
      "FinCorp Employee Handbook v3.2 (effective January 1, 2026): hybrid work 3 days in office, paid time off by tenure, benefits, code of conduct.", now),
    doc("doc-3", "3_Compliance_Guidelines.md", "Compliance", "policy", 3474,
      "Compliance Guidelines v2.1: SEC/FINRA/SOX, GDPR (breach report within 72 hours), MiCA enforcement June 30, 2026. Compliance Officer and DPO: Michael Brown.", now),
    doc("doc-4", "4_Expense_Policy.md", "Finance", "policy", 3436,
      "Expense Reimbursement Policy v4.0: receipts from $25, limits per category, approvals from direct manager up to COO (above $5,000) and COO + CFO above $25,000.", now),
    doc("doc-5", "5_IT_Security_Policy.md", "IT", "policy", 4140,
      "IT Security Policy v5.0 (CISO Priya Patel): 14-character passwords, mandatory MFA (no SMS), incident reporting within 1 hour, Horus platform rules.", now),
  ];
}

const SRC = {
  report: { doc_id: "doc-1", chunk_id: "doc-1#2", title: "1_Q4_2025_Financial_Report.md", page: null } as DemoSource,
  reportOpex: { doc_id: "doc-1", chunk_id: "doc-1#3", title: "1_Q4_2025_Financial_Report.md", page: null } as DemoSource,
  expense: { doc_id: "doc-4", chunk_id: "doc-4#4", title: "4_Expense_Policy.md", page: null } as DemoSource,
};

const F18_ANSWER =
  "FinCorp's **Q4 2025 revenue was $4.2M**, up 12% year-over-year.\n\n" +
  "By segment:\n\n" +
  "- Advisory Services: $1,850,000 (44.0%)\n" +
  "- Asset Management: $1,420,000 (33.8%)\n" +
  "- Compliance Consulting: $620,000 (14.8%)\n" +
  "- Technology Licensing: $310,000 (7.4%)\n\n" +
  "Source: 1_Q4_2025_Financial_Report.md (sections 1 and 2).";

const F19_ANSWER =
  "**Q4 spend compared with the expense policy**\n\n" +
  "1. **Travel & Entertainment: out of budget, flagged.** Q4 spend $265K against a Q4 budget of $210K, " +
  "a **$55K overage (+26%)**. Policy: an overage above a policy limit needs **written pre-approval from the COO " +
  "(Sarah Johnson) before the expense is incurred**; post-hoc approval is not permitted except for documented " +
  "emergencies. The report says Sarah Johnson signed the overage approval on December 12, 2025: the approver is " +
  "right, but check that the approval came before the spend.\n" +
  "2. **Technology & Cloud: to verify.** $410K, including the Horus deployment ($85K). Policy: above $25,000 an " +
  "expense needs the **COO and CFO jointly**. The report does not say who approved the $85K deployment.\n" +
  "3. **Other categories: no variance reported.** Payroll & Benefits $1.82M, Professional Services $220K, " +
  "Facilities $185K, Marketing $140K, Other $60K. The report gives quarterly totals, so the per-item limits " +
  "(meals, hotels, $3,000 per conference…) cannot be checked from it.\n\n" +
  "Sources: 1_Q4_2025_Financial_Report.md (section 3) and 4_Expense_Policy.md (sections 3 and 4).";

const F20_ANSWER =
  "I could not find anything about this in the knowledge base. None of the stored documents " +
  "(financial report, employee handbook, compliance guidelines, expense policy, IT security policy) " +
  "mentions it, so I will not answer from outside your documents.";

const F25_ANSWER =
  "**Q4 2025 financial report, summary**\n\n" +
  "- Revenue **$4.2M** (+12% YoY); full-year 2025 revenue **$15.8M**, 5.3% above the $15M board target.\n" +
  "- Operating expenses **$3.1M**; net operating income **$1.1M**.\n" +
  "- Variance: Travel & Entertainment **$55K over budget (+26%)**, approved by Sarah Johnson (COO) on December 12, 2025.\n" +
  "- New clients: Acme Bank ($1.2M/yr), Meridian Holdings ($780K/yr), Kestrel Capital ($540K/yr).\n" +
  "- Main risk: **MiCA enforcement on June 30, 2026**; mitigation plan due March 1, 2026 (Michael Brown).\n" +
  "- Q1 2026 revenue target: **$4.5M**.\n\n" +
  "Source: 1_Q4_2025_Financial_Report.md.";

function scenarios(): DemoScenario[] {
  return [
    {
      id: "f18-q4-revenue",
      atpRef: "F18",
      label: "Q4 2025 revenue",
      question: "What was our Q4 2025 revenue?",
      keywords: ["revenue", "q4", "2025", "income", "sales", "turnover"],
      agentName: "Finance-Analyst",
      skill: "quarterly_report_qa",
      route: "agent",
      steps: [
        { stepType: "routing", title: "Router picked Finance-Analyst", detail: "Matched skill quarterly_report_qa (finance question about a quarter).", delayMs: 700, agentName: "Manager" },
        { stepType: "retrieval.start", title: "Searching the knowledge store", detail: "Query: Q4 2025 revenue", delayMs: 600 },
        { stepType: "retrieval.results", title: "Found 3 passages in 1 document", detail: "1_Q4_2025_Financial_Report.md: Executive Summary, Revenue Breakdown", delayMs: 900, metadata: { hits: 3 } },
        { stepType: "reasoning.start", title: "Writing the answer", delayMs: 500 },
      ],
      sources: [SRC.report],
      tokens: { prompt: 1184, generated: 142 },
      answer: F18_ANSWER,
    },
    {
      id: "f19-q4-spend-vs-policy",
      atpRef: "F19",
      label: "Q4 spend vs expense policy",
      question: "Compare our Q4 spend against what the expense policy allows and flag anything out of policy.",
      keywords: ["spend", "expense", "policy", "compare", "budget", "overage", "out", "flag"],
      agentName: "Finance-Analyst",
      skill: "expense_review",
      route: "agent",
      steps: [
        { stepType: "routing", title: "Router picked Finance-Analyst", detail: "Matched skill expense_review; needs the financial report and the expense policy.", delayMs: 800, agentName: "Manager" },
        { stepType: "retrieval.start", title: "Searching the knowledge store", detail: "Query: Q4 operating expenses; expense policy limits and approvals", delayMs: 700 },
        { stepType: "retrieval.results", title: "Found 6 passages in 2 documents", detail: "1_Q4_2025_Financial_Report.md (Operating Expenses), 4_Expense_Policy.md (limits, approval workflow)", delayMs: 1100, metadata: { hits: 6 } },
        { stepType: "tool.invoke", title: "calc: compare spend with thresholds", detail: "265,000 - 210,000 = 55,000 (+26%)", delayMs: 700 },
        { stepType: "reasoning.start", title: "Writing the answer", delayMs: 500 },
      ],
      sources: [SRC.reportOpex, SRC.expense],
      tokens: { prompt: 2310, generated: 388 },
      answer: F19_ANSWER,
    },
    {
      id: "f20-out-of-corpus",
      atpRef: "F20",
      label: "Out of corpus: capital of Peru",
      question: "What is the capital of Peru?",
      keywords: ["capital", "peru", "country", "city", "weather", "football"],
      agentName: "General-Assistant",
      skill: "knowledge_retrieval",
      route: "agent",
      steps: [
        { stepType: "routing", title: "Router picked General-Assistant", detail: "No specialist skill matched; catch-all agent.", delayMs: 700, agentName: "Manager" },
        { stepType: "retrieval.start", title: "Searching the knowledge store", detail: "Query: capital of Peru", delayMs: 600 },
        { stepType: "retrieval.results", title: "No relevant passage found", detail: "0 passages above the relevance threshold.", delayMs: 900, metadata: { hits: 0 } },
        { stepType: "reasoning.start", title: "Writing the answer", delayMs: 400 },
      ],
      sources: [],
      tokens: { prompt: 412, generated: 61 },
      answer: F20_ANSWER,
    },
    {
      id: "f25-summarise-q4-report",
      atpRef: "F25",
      label: "Summarise the Q4 report",
      question: "Summarise the Q4 financial report",
      keywords: ["summarise", "summarize", "summary", "report", "financial", "q4"],
      agentName: "FinCorp-Analyst",
      skill: "financial_analysis",
      route: "agent",
      steps: [
        { stepType: "routing", title: "Router picked FinCorp-Analyst", detail: "Required skills financial_analysis, document_qa.", delayMs: 700, agentName: "Manager" },
        { stepType: "retrieval.start", title: "Reading 1_Q4_2025_Financial_Report.md", delayMs: 600 },
        { stepType: "retrieval.results", title: "Found 6 passages in 1 document", delayMs: 900, metadata: { hits: 6 } },
        { stepType: "reasoning.start", title: "Writing the summary", delayMs: 500 },
      ],
      sources: [SRC.report],
      tokens: { prompt: 2950, generated: 301 },
      answer: F25_ANSWER,
    },
  ];
}

function tasks(now: number): DemoTask[] {
  const t1 = ago(26 * 60 * 60 * 1000, now);
  const t1done = ago(26 * 60 * 60 * 1000 - 2400, now);
  const t2 = ago(5 * 60 * 60 * 1000, now);
  return [
    {
      id: demoTaskId(1),
      status: "completed",
      agent_id: AGENT_IDS.finance,
      conversation_id: 1,
      query: "What was our Q4 2025 revenue?",
      skills_required: [],
      created_at: t1,
      updated_at: t1done,
      completed_at: t1done,
      result: F18_ANSWER,
      sources: [SRC.report],
      scenarioId: "f18-q4-revenue",
    },
    {
      id: demoTaskId(2),
      status: "completed",
      agent_id: AGENT_IDS.fincorp,
      conversation_id: null,
      query: "Summarise the Q4 financial report",
      skills_required: ["financial_analysis", "document_qa"],
      created_at: t2,
      updated_at: ago(5 * 60 * 60 * 1000 - 3100, now),
      completed_at: ago(5 * 60 * 60 * 1000 - 3100, now),
      result: F25_ANSWER,
      sources: [SRC.report],
      scenarioId: "f25-summarise-q4-report",
    },
    {
      id: demoTaskId(3),
      status: "cancelled",
      agent_id: AGENT_IDS.compliance,
      conversation_id: null,
      query: "Review the MiCA mitigation plan status",
      skills_required: ["mica"],
      created_at: ago(3 * 60 * 60 * 1000, now),
      updated_at: ago(3 * 60 * 60 * 1000 - 20000, now),
      completed_at: ago(3 * 60 * 60 * 1000 - 20000, now),
      result: "Cancelled by horus.admin.",
    },
  ];
}

/** Build the placeholder dataset with timestamps relative to `now`. */
export function placeholderDataset(now: number = Date.now()): DemoDataset {
  return {
    documents: documents(now),
    knownUploads: {},
    agents: agents(now),
    users: USERS,
    conversations: [
      {
        conversation: {
          id: 1,
          name: "ATP-Test-01",
          owner_username: "horus.user",
          created_at: ago(26 * 60 * 60 * 1000 + 60000, now),
          modified_at: ago(26 * 60 * 60 * 1000 - 2400, now),
        },
        messages: [
          { role: "user", content: "What was our Q4 2025 revenue?", created_at: ago(26 * 60 * 60 * 1000, now) },
          {
            role: "assistant",
            content: F18_ANSWER,
            created_at: ago(26 * 60 * 60 * 1000 - 2400, now),
            agent_id: AGENT_IDS.finance,
            agent_name: "Finance-Analyst",
            skill_used: "quarterly_report_qa",
            sources: [SRC.report],
            ai_provider: "mock",
          },
        ],
      },
      {
        conversation: {
          id: 2,
          name: "Expense questions",
          owner_username: "horus.manager",
          created_at: ago(2 * 60 * 60 * 1000, now),
          modified_at: ago(2 * 60 * 60 * 1000, now),
        },
        messages: [],
      },
    ],
    tasks: tasks(now),
    scenarios: scenarios(),
    fallback: {
      agentName: "General-Assistant",
      skill: "knowledge_retrieval",
      answer:
        "**Demo only.** This public demo has no AI model: it can only replay prepared questions. " +
        "Your question did not match one of them closely enough. In the real Horus, the router would pick an agent " +
        "and answer from your documents. Try one of the prepared questions above the message box.",
    },
  };
}
