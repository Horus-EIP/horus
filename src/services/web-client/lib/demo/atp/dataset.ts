/**
 * The ATP v7 demo dataset: documents, known uploads, agents, users, seeded
 * conversations and tasks, scripted scenarios and the fallback answer.
 *
 * Register with `registerDemoDataset(atpDataset)`. A pure function of `now`
 * (every seed time is relative to it), as the contract requires.
 *
 * Demo data only: no passwords, no real personal data. Names are the
 * fictional FinCorp people of the ATP corpus.
 */
import type {
  DemoAgent,
  DemoDataset,
  DemoFallback,
  DemoHistoryMessage,
  DemoSeedConversation,
  DemoTask,
  DemoUser,
} from "@/lib/demo/types";
import { demoTaskId } from "@/lib/demo/task-ids";
import { atpKnownUploads, preloadedDocuments } from "@/lib/demo/atp/documents";
import { ATP_SCENARIOS } from "@/lib/demo/atp/scenarios";

const MIN = 60_000;
const HOUR = 60 * MIN;
const DAY = 24 * HOUR;

function iso(ms: number): string {
  return new Date(ms).toISOString();
}

const AGENT_DEFS: {
  id: string;
  name: string;
  skills: string[];
  description: string;
  status: "active" | "inactive";
}[] = [
  {
    id: "6f1c2a10-0001-4a1e-9d10-000000000001",
    name: "General-Assistant",
    skills: ["knowledge_retrieval", "decision_making", "rag_pipeline"],
    description: "General-purpose RAG assistant. Default fallback when no specialised agent matches the demand.",
    status: "active",
  },
  {
    id: "6f1c2a10-0002-4a1e-9d10-000000000002",
    name: "Finance-Analyst",
    skills: [
      "financial_analysis",
      "quarterly_report_qa",
      "revenue_breakdown",
      "expense_review",
      "budget_summary",
      "knowledge_retrieval",
    ],
    description: "Financial analysis specialist. Grounded in the Q4 2025 Financial Report and the Expense Policy.",
    status: "active",
  },
  {
    id: "6f1c2a10-0003-4a1e-9d10-000000000003",
    name: "Compliance-Officer",
    skills: [
      "compliance_check",
      "policy_review",
      "audit",
      "gdpr",
      "sox",
      "mica",
      "finra",
      "data_protection",
      "it_security_policy",
      "access_control",
      "incident_response",
      "knowledge_retrieval",
    ],
    description: "Policy and compliance reviewer. Grounded in the Compliance Guidelines and the IT Security Policy.",
    status: "active",
  },
  {
    id: "6f1c2a10-0004-4a1e-9d10-000000000004",
    name: "HR-Assistant",
    skills: [
      "hr_policy",
      "employee_handbook",
      "leave_policy",
      "benefits_qa",
      "remote_work_policy",
      "code_of_conduct",
      "expense_review",
      "knowledge_retrieval",
    ],
    description: "HR specialist. Grounded in the Employee Handbook and the Expense Policy.",
    status: "active",
  },
  {
    id: "6f1c2a10-0005-4a1e-9d10-000000000005",
    name: "Researcher",
    skills: ["research", "literature_review", "citation_lookup", "knowledge_retrieval"],
    description: "Multi-source researcher. Pulls and synthesises information across the knowledge store.",
    status: "inactive",
  },
  {
    id: "6f1c2a10-0006-4a1e-9d10-000000000006",
    name: "FinCorp-Analyst",
    skills: ["financial_analysis", "compliance", "reporting", "document_qa"],
    description: "Financial analyst agent (registered in ATP scenario F8).",
    status: "active",
  },
];

export function atpAgentId(name: string): string {
  const def = AGENT_DEFS.find((a) => a.name === name);
  if (!def) throw new Error(`Unknown demo agent: ${name}`);
  return def.id;
}

function agents(now: number): DemoAgent[] {
  return AGENT_DEFS.map((a, i) => ({
    ...a,
    created_at: iso(now - (a.name === "FinCorp-Analyst" ? 2 : 6) * DAY),
    last_heartbeat: a.status === "inactive" ? iso(now - 2 * DAY) : iso(now - (i + 1) * 4_000),
  }));
}

/** The three demo personas (horus.user / horus.manager / horus.admin) plus the ATP's other accounts. */
const USERS: DemoUser[] = [
  { id: 1, username: "admin", role: "admin", is_active: true },
  { id: 2, username: "horus.admin", role: "admin", is_active: true },
  { id: 3, username: "horus.manager", role: "manager", is_active: true },
  { id: 4, username: "horus.user", role: "user", is_active: true },
  { id: 5, username: "horus.user2", role: "user", is_active: true },
];

function scenario(id: string) {
  const s = ATP_SCENARIOS.find((x) => x.id === id);
  if (!s) throw new Error(`Unknown scenario ${id}`);
  return s;
}

function turn(
  question: string,
  answerScenarioId: string,
  askedAt: number
): DemoHistoryMessage[] {
  const s = scenario(answerScenarioId);
  return [
    { role: "user", content: question, created_at: iso(askedAt) },
    {
      role: "assistant",
      content: s.answer,
      created_at: iso(askedAt + 7_000),
      agent_id: atpAgentId(s.agentName),
      agent_name: s.agentName,
      skill_used: s.skill,
      sources: s.sources,
    },
  ];
}

function conversations(now: number): DemoSeedConversation[] {
  const q4 = scenario("f18-q4-revenue");
  const exp = scenario("expense-approver-8000");
  return [
    {
      conversation: {
        id: 1,
        name: "Q4 numbers (sample)",
        owner_username: "horus.user",
        created_at: iso(now - 3 * HOUR),
        modified_at: iso(now - 3 * HOUR + 10_000),
      },
      messages: turn(q4.question, q4.id, now - 3 * HOUR),
    },
    {
      conversation: {
        id: 2,
        name: "Expense questions",
        owner_username: "horus.manager",
        created_at: iso(now - 1 * DAY),
        modified_at: iso(now - 1 * DAY + 10_000),
      },
      messages: turn(exp.question, exp.id, now - 1 * DAY),
    },
  ];
}

function task(
  n: number,
  scenarioId: string,
  status: DemoTask["status"],
  conversationId: number | null,
  createdAt: number
): DemoTask {
  const s = scenario(scenarioId);
  const done = status === "completed";
  return {
    id: demoTaskId(n),
    status,
    agent_id: atpAgentId(s.agentName),
    conversation_id: conversationId,
    query: s.question,
    skills_required: [s.skill],
    created_at: iso(createdAt),
    updated_at: iso(createdAt + 9_000),
    completed_at: status === "pending" || status === "running" ? null : iso(createdAt + 9_000),
    ...(done ? { result: s.answer, sources: s.sources } : {}),
    scenarioId,
  };
}

/** Three seeded tasks (ids demo-task-001..003): two completed, one cancelled. */
function tasks(now: number): DemoTask[] {
  return [
    task(1, "f18-q4-revenue", "completed", 1, now - 3 * HOUR),
    task(2, "expense-approver-8000", "completed", 2, now - 1 * DAY),
    task(3, "mica-briefing", "cancelled", null, now - 5 * HOUR),
  ];
}

export const ATP_FALLBACK: DemoFallback = {
  agentName: "General-Assistant",
  skill: "knowledge_retrieval",
  answer: [
    "**This is a simulated demo of Horus**: no AI model runs here, so I can only play the prepared questions.",
    "",
    "Click one of the suggested questions, or type one of these:",
    "- What was our Q4 2025 revenue?",
    "- Compare our Q4 spend against what the expense policy allows and flag anything out of policy.",
    "- Can I expense a $275 per night hotel in New York?",
    "- How many vacation days do I get after 4 years at the company? (after uploading the employee handbook)",
    "",
    "Two test documents are not loaded yet: upload 2_Employee_Handbook.md and 5_IT_Security_Policy.md in the " +
      "Knowledge Store (Add files) to unlock the questions about office days, vacation, passwords and security incidents.",
  ].join("\n"),
};

/** Factory for `registerDemoDataset`. Pure function of `now`. */
export function atpDataset(now: number): Partial<DemoDataset> {
  return {
    documents: preloadedDocuments(),
    knownUploads: atpKnownUploads(),
    agents: agents(now),
    users: USERS,
    conversations: conversations(now),
    tasks: tasks(now),
    scenarios: ATP_SCENARIOS,
    fallback: ATP_FALLBACK,
  };
}
