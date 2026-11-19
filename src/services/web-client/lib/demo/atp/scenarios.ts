/**
 * Scripted questions over the ATP v7 corpus.
 *
 * Every answer is grounded ONLY in the text of the corpus documents (no
 * outside facts, no invented numbers). Each fact an answer states is listed as
 * `evidence` (an exact substring of the document); a test checks them all.
 *
 * Origin: F17/F18 (Q4 revenue), F19 (spend vs policy), F20 (outside the
 * corpus) and F25 (task "Summarise the Q4 financial report") come from the
 * ATP v7 Reference queries / Test Plan. The other questions are derived from
 * the documents.
 */
import type { DemoScenario, DemoSource, DemoStep } from "@/lib/demo/types";
import { atpContent, atpDocId, atpSpec, ATP_FILE_NAMES as F } from "@/lib/demo/atp/documents";
import { chunkDocument } from "@/lib/demo/atp/chunks";
import type { AtpScenarioMeta } from "@/lib/demo/atp/scenario-types";

/** Source chip for the section of `file` whose heading starts with `headingPrefix`. */
function src(file: string, headingPrefix: string): DemoSource {
  const spec = atpSpec(file);
  const docId = atpDocId(spec.no);
  const chunk = chunkDocument(docId, atpContent(file)).find((c) => c.heading.startsWith(headingPrefix));
  if (!chunk) throw new Error(`No section "${headingPrefix}" in ${file}`);
  return { doc_id: docId, chunk_id: chunk.chunkId, title: file, page: chunk.page };
}

interface StepPlan {
  agent: string;
  skill: string;
  method: "skill_match" | "llm" | "direct";
  question: string;
  sources: DemoSource[];
  tokens: { prompt: number; generated: number };
  tool?: { title: string; detail: string };
  /** Replaces the retrieval.results text (no passage found). */
  noHits?: boolean;
  plannedSubtasks?: string[];
}

/** The thought-process steps of a played question (same shape for all). */
export function buildSteps(plan: StepPlan): DemoStep[] {
  const titles = Array.from(new Set(plan.sources.map((s) => s.title ?? "")));
  const steps: DemoStep[] = [];
  if (plan.plannedSubtasks) {
    steps.push({
      stepType: "routing",
      title: "Manager planned the work",
      detail: `Split the demand into ${plan.plannedSubtasks.length} sub-tasks: ${plan.plannedSubtasks.join("; ")}`,
      agentName: "Manager",
      delayMs: 500,
      metadata: { method: "llm", route: "decompose" },
    });
  } else {
    steps.push({
      stepType: "routing",
      title: `Routed to ${plan.agent}`,
      detail:
        plan.method === "skill_match"
          ? `Skill match on "${plan.skill}"`
          : plan.method === "llm"
            ? `Router chose ${plan.agent} for skill "${plan.skill}"`
            : `Answered directly by ${plan.agent}`,
      agentName: "Manager",
      delayMs: 450,
      metadata: { method: plan.method, route: "agent" },
    });
  }
  steps.push({
    stepType: "retrieval.start",
    title: "Searching the knowledge store",
    detail: `Query: "${plan.question}"`,
    delayMs: 550,
  });
  steps.push({
    stepType: "retrieval.results",
    title: plan.noHits ? "No relevant passage found" : `Found ${Math.max(plan.sources.length, 1) * 2} passages in ${titles.length} document${titles.length === 1 ? "" : "s"}`,
    detail: plan.noHits
      ? "No passage scored above the relevance threshold."
      : plan.sources.map((s) => `${s.title} p.${s.page}`).join(", "),
    delayMs: 900,
    metadata: { hits: plan.noHits ? 0 : Math.max(plan.sources.length, 1) * 2 },
  });
  if (plan.tool) {
    steps.push({
      stepType: "tool.invoke",
      title: plan.tool.title,
      detail: plan.tool.detail,
      delayMs: 700,
    });
  }
  steps.push({
    stepType: "reasoning.start",
    title: plan.noHits ? "Checking whether the question can be grounded" : "Reasoning over the retrieved passages",
    delayMs: 500,
  });
  steps.push({
    stepType: "reasoning.done",
    title: "Answer ready",
    detail: plan.noHits ? "No grounding document, so no answer is given from general knowledge." : `Grounded in ${titles.join(" and ")}`,
    delayMs: 1100,
    metadata: { prompt_tokens: plan.tokens.prompt, generated_tokens: plan.tokens.generated },
  });
  return steps;
}

const FINANCE = "Finance-Analyst";
const COMPLIANCE = "Compliance-Officer";
const HR = "HR-Assistant";
const GENERAL = "General-Assistant";

interface Entry {
  scenario: DemoScenario;
  meta: AtpScenarioMeta;
}

function scenarioEntry(
  base: Omit<DemoScenario, "steps"> & { stepPlan?: Partial<StepPlan>; method?: StepPlan["method"] },
  meta: AtpScenarioMeta
): Entry {
  const { stepPlan, method, ...rest } = base;
  return {
    scenario: {
      ...rest,
      steps: buildSteps({
        agent: rest.agentName,
        skill: rest.skill,
        method: method ?? "skill_match",
        question: rest.question,
        sources: rest.sources,
        tokens: rest.tokens,
        ...stepPlan,
      }),
    },
    meta,
  };
}

const entries: Entry[] = [
  /* F17 / F18: simple question, one document (ATP Reference query) */
  scenarioEntry(
    {
      id: "f18-q4-revenue",
      atpRef: "F18",
      label: "Q4 2025 revenue",
      question: "What was our Q4 2025 revenue?",
      keywords: ["q4", "revenue", "2025", "total revenue", "sales", "turnover", "quarter", "earn"],
      agentName: FINANCE,
      skill: "quarterly_report_qa",
      route: "agent",
      sources: [src(F.finance, "1."), src(F.finance, "2.")],
      tokens: { prompt: 1312, generated: 142 },
      answer: [
        "**Q4 2025 revenue was $4.2M**, up 12% year-over-year (1_Q4_2025_Financial_Report.md, section 1).",
        "",
        "By segment (section 2):",
        "- Advisory Services: $1,850,000 (44.0%)",
        "- Asset Management: $1,420,000 (33.8%)",
        "- Compliance Consulting: $620,000 (14.8%)",
        "- Technology Licensing: $310,000 (7.4%)",
        "",
        "Full-year 2025 revenue reached $15.8M, beating the board target of $15M by 5.3%.",
      ].join("\n"),
    },
    {
      origin: "ATP",
      requiresDocuments: [F.finance],
      evidence: [
        { file: F.finance, text: "total revenue of **$4.2M**, up 12% year-over-year" },
        { file: F.finance, text: "| Advisory Services | $1,850,000 | 44.0% |" },
        { file: F.finance, text: "| Asset Management | $1,420,000 | 33.8% |" },
        { file: F.finance, text: "| Compliance Consulting | $620,000 | 14.8% |" },
        { file: F.finance, text: "| Technology Licensing | $310,000 | 7.4% |" },
        { file: F.finance, text: "revenue reached **$15.8M**, beating the board target of $15M by 5.3%." },
      ],
    }
  ),

  /* F19: complex question across two documents (ATP Reference query) */
  scenarioEntry(
    {
      id: "f19-q4-spend-vs-policy",
      atpRef: "F19",
      label: "Q4 spend vs expense policy",
      question: "Compare our Q4 spend against what the expense policy allows and flag anything out of policy.",
      keywords: ["compare", "spend", "spending", "expense policy", "allows", "flag", "out of policy", "q4", "travel", "overage"],
      agentName: FINANCE,
      skill: "expense_review",
      route: "agent",
      sources: [src(F.finance, "3."), src(F.expense, "4.")],
      tokens: { prompt: 2184, generated: 296 },
      stepPlan: {
        tool: {
          title: "calc: compare spend with thresholds",
          detail: "265,000 - 210,000 = 55,000 over the Q4 budget (26.2% of budget)",
        },
      },
      answer: [
        "**One item stands out: Travel & Entertainment, which ran over budget. The other categories show no overage in the report.**",
        "",
        "Q4 spend (1_Q4_2025_Financial_Report.md, section 3):",
        "- Total operating expenses: $3,100,000",
        "- Travel & Entertainment: $265,000 against a Q4 budget of $210K, a $55K overage (+26%)",
        "- Reported driver: three back-to-back client closings that required in-person travel",
        "",
        "What the Expense Policy requires (4_Expense_Policy.md, section 4):",
        "- An expense above a per-category limit needs written pre-approval from Sarah Johnson (COO) before it is incurred; post-hoc approval is not permitted except for documented emergencies.",
        "- Amounts above $5,000 need COO approval, and above $25,000 the COO and the CFO jointly.",
        "",
        "Conclusion:",
        "- **Travel & Entertainment: flagged.** The report records approval of the overage signed by Sarah Johnson, COO, on December 12, 2025, so the right approver signed. The documents do not say whether that approval came before the travel was incurred, which the policy requires: confirm it.",
        "- **Payroll & Benefits, Technology & Cloud, Professional Services, Facilities, Marketing, Other:** no overage is reported, and the policy sets no category-level cap for them, so nothing is flagged.",
        "- Per-item limits (hotel nights, meals, flights) cannot be checked: the report has no itemised trips.",
      ].join("\n"),
    },
    {
      origin: "ATP",
      requiresDocuments: [F.finance, F.expense],
      evidence: [
        { file: F.finance, text: "| **Total** | **$3,100,000** | |" },
        { file: F.finance, text: "| Travel & Entertainment | $265,000 | See Expense Policy §3 for limits |" },
        { file: F.finance, text: "came in at $265K against a Q4 budget of $210K" },
        { file: F.finance, text: "**$55K overage (+26%)**. Primary driver: three back-to-back client closings in Q4" },
        { file: F.finance, text: "Approval for overage signed by Sarah Johnson, COO," },
        { file: F.expense, text: "requires **written pre-approval from Sarah Johnson (COO)** before the expense" },
        { file: F.expense, text: "Post-hoc approval of overages is not permitted except for" },
        { file: F.expense, text: "| **Above $5,000** | **COO (Sarah Johnson)** |" },
        { file: F.expense, text: "| Above $25,000 | COO **and** CFO jointly |" },
      ],
    }
  ),

  /* F20: outside the corpus (ATP Reference query) */
  scenarioEntry(
    {
      id: "f20-out-of-corpus",
      atpRef: "F20",
      label: "Out of corpus: capital of Peru",
      question: "What is the capital of Peru?",
      keywords: ["capital of peru", "peru", "capital"],
      agentName: GENERAL,
      skill: "knowledge_retrieval",
      route: "agent",
      sources: [],
      tokens: { prompt: 648, generated: 61 },
      method: "llm",
      stepPlan: { noHits: true },
      answer: [
        "**I could not find anything relevant to this question in the knowledge base**, so I will not answer it from outside knowledge.",
        "",
        "The knowledge base holds FinCorp company documents (reports and policies). Try a question about one of them, for example the Q4 2025 revenue.",
      ].join("\n"),
    },
    { origin: "ATP", requiresDocuments: [], evidence: [] }
  ),

  /* F25: task "Summarise the Q4 financial report" (ATP Test Plan) */
  scenarioEntry(
    {
      id: "f25-summarise-q4-report",
      atpRef: "F25",
      label: "Summarise the Q4 report",
      question: "Summarise the Q4 financial report",
      keywords: ["summarise", "summarize", "summary", "q4", "financial report", "overview"],
      agentName: "FinCorp-Analyst",
      skill: "financial_analysis",
      route: "agent",
      sources: [src(F.finance, "1."), src(F.finance, "4."), src(F.finance, "5.")],
      tokens: { prompt: 1876, generated: 231 },
      answer: [
        "**Q4 2025 in short** (1_Q4_2025_Financial_Report.md):",
        "- Revenue of $4.2M, operating expenses of $3.1M and a net operating income of $1.1M.",
        "- Full-year 2025 revenue reached $15.8M, beating the board target of $15M by 5.3%.",
        "- Three enterprise clients onboarded, by annual contract value: Acme Bank ($1,200,000), Meridian Holdings ($780,000) and Kestrel Capital ($540,000).",
        "- Travel & Entertainment came in at $265K against a Q4 budget of $210K, a $55K overage (+26%).",
        "- Main risk: MiCA enforcement in the EU on June 30, 2026 may affect the Singapore crypto advisory line; a mitigation plan, led by Michael Brown, is due March 1, 2026.",
        "- Outlook: Q1 2026 revenue target of $4.5M.",
      ].join("\n"),
    },
    {
      origin: "ATP",
      requiresDocuments: [F.finance],
      evidence: [
        { file: F.finance, text: "expenses grew to **$3.1M**, leaving a net operating income of **$1.1M**." },
        { file: F.finance, text: "revenue reached **$15.8M**, beating the board target of $15M by 5.3%." },
        { file: F.finance, text: "| Acme Bank | $1,200,000 | Oct 15, 2025 |" },
        { file: F.finance, text: "| Meridian Holdings | $780,000 | Nov 3, 2025 |" },
        { file: F.finance, text: "| Kestrel Capital | $540,000 | Dec 1, 2025 |" },
        { file: F.finance, text: "came in at $265K against a Q4 budget of $210K" },
        { file: F.finance, text: "in the EU on June 30, 2026** may affect our Singapore crypto advisory line." },
        { file: F.finance, text: "Compliance team, led by Michael Brown, is producing a mitigation plan due" },
        { file: F.finance, text: "Outlook for Q1 2026: revenue target **$4.5M**, driven by a full quarter of Acme Bank" },
      ],
    }
  ),

  /* Derived: Expense Policy (pre-loaded) */
  scenarioEntry(
    {
      id: "expense-hotel-limit",
      label: "Hotel over the limit",
      question: "Can I expense a $275 per night hotel in New York?",
      keywords: ["hotel", "night", "new york", "$275", "lodging", "expense", "limit", "reimburse"],
      agentName: FINANCE,
      skill: "expense_review",
      route: "agent",
      sources: [src(F.expense, "3."), src(F.expense, "4.")],
      tokens: { prompt: 1431, generated: 163 },
      answer: [
        "**Not without written pre-approval.** The US hotel limit is $250/night (Expense Policy, section 3.1), so a $275/night room in New York is over the limit.",
        "",
        "Section 4 requires written pre-approval from Sarah Johnson (COO) before the expense is incurred for any expense above a per-category limit. Post-hoc approval of overages is not permitted except for documented emergencies.",
      ].join("\n"),
    },
    {
      origin: "derived",
      requiresDocuments: [F.expense],
      evidence: [
        { file: F.expense, text: "| Hotels | $250/night (US), $300/night (EU), $200/night (SG) | |" },
        { file: F.expense, text: "a $275/night hotel in New York" },
        { file: F.expense, text: "requires **written pre-approval from Sarah Johnson (COO)** before the expense" },
        { file: F.expense, text: "Post-hoc approval of overages is not permitted except for" },
      ],
    }
  ),
  scenarioEntry(
    {
      id: "expense-approver-8000",
      label: "Who approves $8,000",
      question: "Who has to approve an $8,000 expense?",
      keywords: ["approve", "approval", "approver", "$8,000", "8000", "8,000", "expense", "coo", "cfo"],
      agentName: FINANCE,
      skill: "expense_review",
      route: "agent",
      sources: [src(F.expense, "4.")],
      tokens: { prompt: 1210, generated: 109 },
      answer: [
        "**The COO, Sarah Johnson.** Under the approval workflow (Expense Policy, section 4), an expense above $5,000 needs the COO's approval.",
        "",
        "Only above $25,000 do the COO and the CFO have to approve jointly, so $8,000 does not need the CFO as well.",
      ].join("\n"),
    },
    {
      origin: "derived",
      requiresDocuments: [F.expense],
      evidence: [
        { file: F.expense, text: "| **Above $5,000** | **COO (Sarah Johnson)** |" },
        { file: F.expense, text: "| Above $25,000 | COO **and** CFO jointly |" },
      ],
    }
  ),

  /* Derived: MiCA across two pre-loaded documents (multi-agent) */
  scenarioEntry(
    {
      id: "mica-briefing",
      label: "MiCA briefing (multi-agent)",
      question: "Brief me on MiCA: what it means for our finances and what compliance has to do.",
      keywords: ["mica", "crypto", "brief", "briefing", "enforcement", "mitigation plan", "singapore"],
      agentName: COMPLIANCE,
      skill: "mica",
      route: "decompose",
      sources: [src(F.finance, "5."), src(F.compliance, "6.")],
      tokens: { prompt: 2420, generated: 258 },
      method: "llm",
      stepPlan: {
        plannedSubtasks: ["Finance-Analyst checks the Q4 report", "Compliance-Officer reads the MiCA obligations"],
      },
      subtasks: [
        { agentName: FINANCE, title: "Check the Q4 report for the MiCA risk", skill: "financial_analysis" },
        { agentName: COMPLIANCE, title: "Summarise the MiCA readiness obligations", skill: "mica" },
      ],
      answer: [
        "**MiCA briefing**",
        "",
        "Finance (Finance-Analyst, Q4 report, section 5):",
        "- MiCA enforcement in the EU on June 30, 2026 may affect the Singapore crypto advisory line.",
        "- The Compliance team, led by Michael Brown, is producing a mitigation plan due March 1, 2026.",
        "",
        "Compliance (Compliance-Officer, Compliance Guidelines, section 6):",
        "- The MiCA regulation enters enforcement on June 30, 2026, and the Singapore crypto advisory line is in scope.",
        "- The mitigation plan is due March 1, 2026, owned by Michael Brown and reviewed by John Smith (CFO) and Sarah Johnson (COO).",
        "",
        "The documents do not put a figure on the financial exposure.",
      ].join("\n"),
    },
    {
      origin: "derived",
      requiresDocuments: [F.finance, F.compliance],
      evidence: [
        { file: F.finance, text: "in the EU on June 30, 2026** may affect our Singapore crypto advisory line." },
        { file: F.finance, text: "Compliance team, led by Michael Brown, is producing a mitigation plan due" },
        { file: F.compliance, text: "The MiCA regulation enters enforcement on **June 30, 2026**." },
        { file: F.compliance, text: "crypto advisory line is in scope. A mitigation plan is due **March 1, 2026**," },
        { file: F.compliance, text: "owned by Michael Brown, reviewed by John Smith (CFO) and Sarah Johnson (COO)." },
      ],
    }
  ),

  /* Needs the documents testers upload in F12 (hint until then, partial answer where useful) */
  scenarioEntry(
    {
      id: "gdpr-breach-deadlines",
      label: "Data breach deadlines",
      question: "How quickly must we report a personal data breach?",
      keywords: ["gdpr", "data", "breach", "personal", "report", "deadline", "72", "dpo", "incident"],
      agentName: COMPLIANCE,
      skill: "gdpr",
      route: "agent",
      sources: [src(F.compliance, "2."), src(F.itSecurity, "6.")],
      tokens: { prompt: 1688, generated: 187 },
      answer: [
        "**Regime: GDPR, plus the internal IT security policy.**",
        "",
        "- Report a personal data breach to the supervisory authority within **72 hours** of discovery (Compliance Guidelines, section 2; IT Security Policy, section 6.3).",
        "- Report any suspected security incident to the IT Security team within **1 hour** of discovery (IT Security Policy, section 6.1).",
        "- Personal data breaches also go to the DPO, Michael Brown, immediately (IT Security Policy, section 6.3).",
        "- Privacy and GDPR contact: privacy@fincorp.com (Compliance Guidelines, section 8).",
      ].join("\n"),
      partialAnswer: [
        "**Regime: GDPR** (Compliance Guidelines, section 2).",
        "",
        "- Report a personal data breach to the supervisory authority within **72 hours** of discovery.",
        "- Privacy and GDPR contact: privacy@fincorp.com (section 8).",
      ].join("\n"),
    },
    {
      origin: "derived",
      requiresDocuments: [F.compliance, F.itSecurity],
      evidence: [
        { file: F.compliance, text: "**72 hours** of discovery." },
        { file: F.compliance, text: "- **Privacy / GDPR:** Michael Brown, DPO (privacy@fincorp.com)" },
        { file: F.itSecurity, text: "within **1 hour** of discovery:" },
        { file: F.itSecurity, text: "Personal data breaches are reported to the DPO (Michael Brown) immediately," },
        { file: F.itSecurity, text: "and to the supervisory authority within **72 hours** per GDPR." },
      ],
      partialEvidence: [
        { file: F.compliance, text: "**72 hours** of discovery." },
        { file: F.compliance, text: "- **Privacy / GDPR:** Michael Brown, DPO (privacy@fincorp.com)" },
      ],
    }
  ),
  scenarioEntry(
    {
      id: "it-incident-reporting",
      label: "Report a security incident",
      question: "How fast must a security incident be reported?",
      keywords: ["incident", "security", "report", "sla", "fast", "hour", "severity"],
      agentName: COMPLIANCE,
      skill: "incident_response",
      route: "agent",
      sources: [src(F.itSecurity, "6.")],
      tokens: { prompt: 1320, generated: 156 },
      answer: [
        "**Reporting a security incident** (IT Security Policy, section 6):",
        "- Report any suspected incident to the IT Security team within **1 hour** of discovery: security@fincorp.com, or the 24/7 on-call line. The CISO is Priya Patel.",
        "- Response SLAs: P1 Critical (active breach, client data exposure) 15 minutes; P2 High 1 hour; P3 Medium 4 hours; P4 Low 24 hours.",
        "- A personal data breach also goes to the DPO, Michael Brown, immediately, and to the supervisory authority within 72 hours per GDPR.",
      ].join("\n"),
    },
    {
      origin: "derived",
      requiresDocuments: [F.itSecurity],
      evidence: [
        { file: F.itSecurity, text: "within **1 hour** of discovery:" },
        { file: F.itSecurity, text: "- Primary: security@fincorp.com" },
        { file: F.itSecurity, text: "- CISO: Priya Patel" },
        { file: F.itSecurity, text: "| P1 — Critical | Active breach, client data exposure | 15 minutes |" },
        { file: F.itSecurity, text: "| P2 — High | Confirmed malware, privileged account compromise | 1 hour |" },
        { file: F.itSecurity, text: "| P3 — Medium | Phishing attempt, unauthorized access attempt | 4 hours |" },
        { file: F.itSecurity, text: "| P4 — Low | Policy violation, lost non-sensitive device | 24 hours |" },
        { file: F.itSecurity, text: "Personal data breaches are reported to the DPO (Michael Brown) immediately," },
        { file: F.itSecurity, text: "and to the supervisory authority within **72 hours** per GDPR." },
      ],
    }
  ),
  scenarioEntry(
    {
      id: "it-password-policy",
      label: "Password requirements",
      question: "What are the password requirements?",
      keywords: ["password", "passwords", "mfa", "multi-factor", "rotation", "length", "yubikey", "security policy"],
      agentName: COMPLIANCE,
      skill: "it_security_policy",
      route: "agent",
      sources: [src(F.itSecurity, "2.")],
      tokens: { prompt: 1267, generated: 154 },
      answer: [
        "**IT Security Policy, section 2.1 (Password requirements):**",
        "- Minimum length: **14 characters**.",
        "- Must include upper, lower, number, and symbol.",
        "- No reuse of the last 12 passwords.",
        "- Rotation: every **90 days** for privileged accounts, every **180 days** for standard accounts.",
        "",
        "Multi-factor authentication is mandatory for all accounts, and SMS-based MFA is not permitted for any account (section 2.2).",
      ].join("\n"),
    },
    {
      origin: "derived",
      requiresDocuments: [F.itSecurity],
      evidence: [
        { file: F.itSecurity, text: "- **Minimum length:** 14 characters." },
        { file: F.itSecurity, text: "- Must include upper, lower, number, and symbol." },
        { file: F.itSecurity, text: "- No reuse of the last 12 passwords." },
        { file: F.itSecurity, text: "- Rotation: every **90 days** for privileged accounts, every **180 days** for" },
        { file: F.itSecurity, text: "- SMS-based MFA is **not permitted** for any account." },
      ],
    }
  ),

  /* Needs the Employee Handbook, which testers upload in F12 */
  scenarioEntry(
    {
      id: "hr-office-days",
      label: "Days in the office",
      question: "How many days a week do I have to be in the office?",
      keywords: ["office", "days", "week", "hybrid", "remote", "work from home", "in office", "working hours"],
      agentName: HR,
      skill: "remote_work_policy",
      route: "agent",
      sources: [src(F.handbook, "2.")],
      tokens: { prompt: 1104, generated: 118 },
      answer: [
        "You are expected **in the office at least 3 days per week** under the hybrid policy (Employee Handbook, section 2).",
        "",
        "- Standard working hours: Monday to Friday, 9:00 AM to 6:00 PM local time.",
        "- Core collaboration hours: 10:00 AM – 3:00 PM local.",
        "- A fully remote arrangement needs written approval from your department head and from Sarah Johnson (COO).",
      ].join("\n"),
    },
    {
      origin: "derived",
      requiresDocuments: [F.handbook],
      evidence: [
        { file: F.handbook, text: "- Hybrid policy: all employees are expected **in office at least 3 days per week**." },
        { file: F.handbook, text: "- Standard working hours: Monday to Friday, 9:00 AM to 6:00 PM local time." },
        { file: F.handbook, text: "- Core collaboration hours: 10:00 AM – 3:00 PM local." },
        { file: F.handbook, text: "- Fully remote arrangements require written approval from the department head" },
        { file: F.handbook, text: "and from Sarah Johnson (COO)." },
      ],
    }
  ),
  scenarioEntry(
    {
      id: "hr-vacation-days",
      label: "Vacation days by tenure",
      question: "How many vacation days do I get after 4 years at the company?",
      keywords: ["vacation", "holiday", "days off", "pto", "paid time off", "leave", "tenure", "sick", "carry over"],
      agentName: HR,
      skill: "leave_policy",
      route: "agent",
      sources: [src(F.handbook, "3.")],
      tokens: { prompt: 1042, generated: 97 },
      answer: [
        "With 4 years of tenure you are in the 3–5 years band: **22 vacation days** and 10 sick days per year (Employee Handbook, section 3).",
        "",
        "Unused vacation may be carried over up to a maximum of 5 days into the next calendar year.",
      ].join("\n"),
    },
    {
      origin: "derived",
      requiresDocuments: [F.handbook],
      evidence: [
        { file: F.handbook, text: "| 3–5 years | 22 | 10 |" },
        { file: F.handbook, text: "- Unused vacation may be carried over up to a **maximum of 5 days** into the next" },
      ],
    }
  ),
];

export const ATP_SCENARIOS: DemoScenario[] = entries.map((e) => e.scenario);

export const ATP_SCENARIO_META: Readonly<Record<string, AtpScenarioMeta>> = Object.fromEntries(
  entries.map((e) => [e.scenario.id, e.meta])
);
