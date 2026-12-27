import ast
import re
from dataclasses import dataclass

from llm_mock.call import Call
from llm_mock.document_words import best_document
from llm_mock.schemas import dumps, example
from llm_mock.settings import Settings
from llm_mock.words import plain_words, stem, word_set, words

SMALL_TALK_REPLY = "Hello! Horus is running in mock AI mode."
SMALL_TALK = re.compile(
    r"(hi|hello|hey|hiya|good (morning|afternoon|evening|day)|thanks|thank you"
    r"( (so|very) much)?|many thanks|cheers|bye|goodbye|see you( later| soon)?"
    r"|how are you( doing)?( today)?)( to you)?( there| horus| everyone| all)?"
    r"|(what can you (do|help( me)? with)|what else can you help( me)? with|how can you help( me)?"
    r"|what do you do|what are your (capabilities|skills|features))\??"
)
CONVERSATIONAL_GREETING = re.compile(
    r"(?:hi|hello|hey|hiya|good (?:morning|afternoon|evening|day|night))"
    r"(?: to you)?(?: (?:there|horus|everyone|all|how(?:'s| is) it going))*"
    r"[.!?]*",
    re.IGNORECASE,
)
COMPARISON_WORDS = frozenset(
    {"compare", "compared", "comparing", "comparison", "versus", "vs", "against"}
)
ARITHMETIC_LEAD = re.compile(
    r"^(?:(?:can|could) you )?(?:please )?"
    r"(?:what is|what's|how much is|calculate|compute|evaluate|solve|work out)\s+",
)
ARITHMETIC_WORDS = re.compile(
    r"\b(multiplied by|multiply by|divided by|divide by|to the power of|plus|minus|times|modulo|mod)\b",
)
ARITHMETIC_OPERATORS = {
    "multiplied by": "*",
    "multiply by": "*",
    "divide by": "/",
    "divided by": "/",
    "to the power of": "**",
    "plus": "+",
    "minus": "-",
    "times": "*",
    "modulo": "%",
    "mod": "%",
}
SQUARE_ROOT = re.compile(r"\b(?:the\s+)?square\s+root\s+of\s+(\d+(?:\.\d+)?)\b")
NUMBER_GROUPS = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])")
ADDITIONAL_SMALL_TALK = re.compile(
    r"(?:ok(?:ay)?|nice to meet you|(?:that(?:'s| is) all)(?: for (?:now|today))?"
    r"|got it|great|perfect|awesome|cool|sounds good|understood|noted|(?:that )?makes sense"
    r"|(?:that|this|it)(?:'s| is| was| has been)? (?:really |very |super )?(?:helpful|useful|clear)"
    r"|(?:that|this|it) (?:really )?(?:helped|helps)(?: (?:a lot|me))?)",
)
STOP_WORDS = frozenset(
    {
        "the",
        "a",
        "an",
        "is",
        "are",
        "was",
        "were",
        "and",
        "or",
        "but",
        "in",
        "on",
        "at",
        "to",
        "for",
        "of",
        "with",
        "by",
        "about",
        "as",
        "this",
        "that",
        "it",
        "from",
        "be",
        "have",
        "has",
        "do",
        "does",
        "did",
        "what",
        "how",
        "who",
        "when",
        "where",
        "why",
        "which",
        "can",
        "could",
        "will",
        "would",
        "should",
        "i",
        "you",
        "he",
        "she",
        "they",
        "we",
        "me",
        "my",
        "your",
        "their",
        "our",
        "us",
    }
)

DOMAINS = {
    "finance": frozenset(
        {
            "revenue",
            "profit",
            "margin",
            "earning",
            "income",
            "ebitda",
            "budget",
            "financial",
            "finance",
            "quarter",
            "quarterly",
            "q1",
            "q2",
            "q3",
            "q4",
            "sale",
            "spend",
            "spent",
            "cost",
            "cash",
            "forecast",
            "segment",
            "fiscal",
            "opex",
            "payroll",
            "statement",
            "infrastructure",
            "purchase",
            "airfare",
        }
    ),
    "hr": frozenset(
        {
            "hr",
            "leave",
            "vacation",
            "holiday",
            "benefit",
            "handbook",
            "employee",
            "remote",
            "onboard",
            "pto",
            "conduct",
            "parental",
            "sick",
            "recruit",
            "salary",
            "overtime",
            "probation",
            "staff",
            "workplace",
            "harassment",
            "office",
            "hour",
            "pension",
            "bonus",
            "bonuse",
            "pay",
            "insurance",
            "grievance",
            "resign",
            "home",
        }
    ),
    "compliance": frozenset(
        {
            "compliance",
            "sox",
            "gdpr",
            "mica",
            "finra",
            "audit",
            "regulatory",
            "regulation",
            "aml",
            "kyc",
            "sanction",
            "diligence",
            "transaction",
            "confidential",
            "protection",
            "processing",
            "restricted",
        }
    ),
    "it_security": frozenset(
        {
            "password",
            "security",
            "mfa",
            "encryption",
            "phish",
            "incident",
            "vpn",
            "classification",
            "breach",
            "malware",
            "access",
            "laptop",
            "device",
            "authentication",
            "authenticator",
        }
    ),
    "expenses": frozenset(
        {
            "expense",
            "reimbursement",
            "reimburse",
            "hotel",
            "travel",
            "diem",
            "meal",
            "mileage",
            "receipt",
            "allowance",
            "corporate",
            "flight",
            "fly",
        }
    ),
}
DOMAIN_WORDS = {
    domain: frozenset(stem(word) for word in keywords) for domain, keywords in DOMAINS.items()
}
DOMAIN_PRIORITY = {"it_security": 0, "compliance": 1, "expenses": 2, "finance": 3, "hr": 4}
RESEARCH_REQUEST = re.compile(
    r"\b(?:sources?|citations?|passages?|quotes?|references?|knowledge (?:base|store)|"
    r"document collection|(?:all|every|across)\b.{0,30}\b(?:files?|documents?|policies)|"
    r"which\s+(?:of\s+(?:our|the|these|those)\s+)?(?:files?|documents?|policies)|"
    r"where\b.{0,30}\b(?:our|the)\s+(?:files?|documents?|policies))\b",
    re.IGNORECASE,
)
RESEARCH_SYNTHESIS = re.compile(
    r"\b(?:across\b.{0,60}\b(?:reports?|papers?|materials?|documents?)|"
    r"(?:reports?|papers?|materials?|documents?)\b.{0,60}\bacross|"
    r"(?:these|those|multiple|several)\s+documents?\b.{0,60}\b(?:claims?|conflicts?))\b",
    re.IGNORECASE,
)
DOMAIN_RELATION = re.compile(
    r"\b(?:alongside|depend(?:s|ing)? on|relat(?:e|es|ing)\b.{1,100}\bto)\b",
    re.IGNORECASE,
)
UNANSWERED_QUESTIONS = re.compile(r"\bleaves?\s+unanswered\b", re.IGNORECASE)

DOMAIN_HINTS = {
    "finance": frozenset({"finance", "financial"}),
    "hr": frozenset({"hr", "human", "handbook"}),
    "compliance": frozenset({"compliance"}),
    "it_security": frozenset({"security"}),
    "expenses": frozenset({"expense"}),
}

ROSTER_LINE = re.compile(r"^[-\s]*(?P<name>[a-zA-Z0-9_-]+)(?:: (?P<description>.*))?$")
PLAN_ROSTER_LINE = re.compile(
    r"^[-\s]*Type: [^\n]*? \(Name: (?P<name>[^)\n]+)\)(?:: (?P<description>.*))?$"
)
TYPE_SUFFIX = re.compile(r" \(Type: [^)]*\)$")
DOCUMENTS_OF = re.compile(r"From the (.+?) documents:")
PLANNED_STEP = re.compile(r"^ {2}\d+\. ([^:\n]+):", re.MULTILINE)

SOURCE_TAG = re.compile(r"\[(?:Source:\s*)?([a-zA-Z0-9_.-]+\.[a-zA-Z0-9]+)\]")

NO_STEP_LEFT = "(none"
RETRY_KEYS = frozenset({"status", "reason", "attempt"})
MANAGER = "manager"


@dataclass(frozen=True)
class Agent:
    name: str
    description: str = ""

    @property
    def words(self) -> frozenset[str]:
        return word_set(f"{self.name.replace('-', ' ')} {self.description}")


def after(text: str, marker: str) -> str:
    at = text.find(marker)
    return text[at + len(marker) :] if at >= 0 else text


def question_of(call: Call) -> str:
    text = call.user
    for marker in ["ORIGINAL USER REQUEST:\n", "USER DEMAND:\n", "USER INPUT:\n"]:
        if marker in text:
            text = after(text, marker)
            break
    return text.strip()


def is_comparison(question: str) -> bool:
    return bool(plain_words(question) & COMPARISON_WORDS)


def roster_from(system: str, line_pattern: re.Pattern = ROSTER_LINE) -> list[Agent]:
    agents = []
    for line in system.splitlines():
        match = line_pattern.match(line.strip())
        if match is None:
            continue
        description = TYPE_SUFFIX.sub("", match.group("description") or "")
        agent = Agent(match.group("name").strip(), description.strip())
        if agent.name.lower() != MANAGER and agent.name not in {a.name for a in agents}:
            agents.append(agent)
    return agents


def domains_in(question: str) -> list[str]:
    scores = {}
    clean_q = UNANSWERED_QUESTIONS.sub("", question).replace("-", " ").replace("'", " ")
    for word in words(clean_q):
        for domain, keywords in DOMAIN_WORDS.items():
            if word in keywords:
                scores[domain] = scores.get(domain, 0) + 1
    phrase_domains = {
        r"personal data|sensitive data": "compliance",
        r"retention (?:periods?|polic(?:y|ies))": "compliance",
        r"exceptions? to (?:a |the |this )?control": "compliance",
        r"performance reviews?": "hr",
        r"time off": "hr",
        r"business class": "expenses",
        r"invoices?|payment amounts?": "finance",
    }
    for phrase, domain in phrase_domains.items():
        if re.search(rf"\b(?:{phrase})\b", clean_q, re.IGNORECASE):
            scores[domain] = scores.get(domain, 0) + 2
    return sorted(scores, key=lambda domain: (-scores[domain], DOMAIN_PRIORITY[domain]))


def document_domains(question: str) -> list[str]:
    """The domain of the demo document the question's words point to, when the keywords found none.

    The document's title gives the domain through the same hints that match a
    domain to an agent's description ("Grounded in the Employee Handbook").
    """
    title = best_document(question)
    if title is None:
        return []
    title_words = word_set(title)
    return [domain for domain, hints in DOMAIN_HINTS.items() if title_words & hints][:1]


def agent_for(
    domain: str, roster: list[Agent], question: frozenset[str], taken: list[str]
) -> Agent | None:
    hinted = [agent for agent in roster if agent.words & DOMAIN_HINTS[domain]]
    fresh = [agent for agent in hinted if agent.name not in taken] or hinted
    if not fresh:
        return None
    return max(fresh, key=lambda agent: len(agent.words & question))


def general_agent(roster: list[Agent]) -> Agent | None:
    return next((agent for agent in roster if "general" in agent.words), None)


def choose_agents(question: str, roster: list[Agent]) -> list[str]:
    if not roster:
        return []

    clean_q = question.replace("-", " ").replace("'", " ")
    asked = word_set(clean_q)

    domain_order = domains_in(question) or document_domains(question)
    related_domains = bool(DOMAIN_RELATION.search(question) and len(domain_order) > 1)
    researcher = next((agent for agent in roster if agent.words & {"research", "researcher"}), None)
    if (
        researcher
        and not related_domains
        and (RESEARCH_REQUEST.search(question) or RESEARCH_SYNTHESIS.search(question))
    ):
        return [researcher.name]

    is_multi = multiple_question(question) or is_comparison(question) or related_domains
    chosen: list[str] = []

    if " and " in question.lower() or related_domains:
        first_part = re.split(
            r"\band\b|\balongside\b|\bdepends? on\b|\bto\b",
            question,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]
        first_domains = domains_in(first_part)
        domain_order = first_domains + [
            domain for domain in domain_order if domain not in first_domains
        ]
    for domain in domain_order:
        agent = agent_for(domain, roster, asked, chosen)
        if agent is not None and agent.name not in chosen:
            chosen.append(agent.name)

    if (is_multi or " and " in question.lower()) and len(chosen) >= 2:
        return chosen

    if chosen:
        return [chosen[0]]

    asked_clean = asked - STOP_WORDS - {"document", "file"}
    best = max(roster, key=lambda agent: len(agent.words & asked_clean))
    if len(best.words & asked_clean) > 0:
        return [best.name]
    return [(general_agent(roster) or roster[0]).name]


def multiple_question(question: str) -> bool:
    q_lower = question.lower()
    if question.count("?") >= 2 or ";" in question:
        return True

    complex_phrases = [
        "and also",
        "as well as",
        "in addition to",
        "and how",
        "and what",
        "and when",
        "and who",
        "and which",
        "and why",
    ]
    if any(phrase in q_lower for phrase in complex_phrases):
        return True

    wh_words = {"who", "what", "when", "where", "why", "how", "which"}
    words_in_q = set(re.findall(r"\b[a-z]+\b", q_lower))
    if len(words_in_q & wh_words) >= 2 and " and " in q_lower:
        return True

    return False


def is_complex(question: str, agents: list[str]) -> bool:
    return len(agents) > 1 or is_comparison(question) or multiple_question(question)


def is_arithmetic(question: str) -> bool:
    if len(question) > 200:
        return False
    expression = ARITHMETIC_LEAD.sub("", question)
    expression = re.sub(r"\s*(?:=|\?|please)\s*$", "", expression).strip()
    expression = NUMBER_GROUPS.sub(lambda match: match.group().replace(",", ""), expression)
    expression = SQUARE_ROOT.sub(r"sqrt(\1)", expression)
    expression = re.sub(r"%\s+of\s+", "%", expression)
    expression = ARITHMETIC_WORDS.sub(lambda match: ARITHMETIC_OPERATORS[match.group()], expression)
    try:
        node = ast.parse(expression, mode="eval").body
    except (SyntaxError, ValueError):
        return False

    def valid(node: ast.AST) -> bool:
        if isinstance(node, ast.Constant):
            return type(node.value) in (int, float)
        if isinstance(node, ast.UnaryOp):
            return isinstance(node.op, (ast.UAdd, ast.USub)) and valid(node.operand)
        if isinstance(node, ast.BinOp):
            return isinstance(
                node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow)
            ) and (valid(node.left) and valid(node.right))
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "sqrt"
            and len(node.args) == 1
            and not node.keywords
            and valid(node.args[0])
        )

    return isinstance(node, (ast.BinOp, ast.Call)) and valid(node)


def is_direct(question: str) -> bool:
    q_lower = question.lower().strip()

    if is_arithmetic(q_lower):
        return True

    clean_q = " ".join(re.sub(r"[^a-z ]+", " ", q_lower).split())
    if (
        SMALL_TALK.fullmatch(q_lower)
        or SMALL_TALK.fullmatch(clean_q)
        or SMALL_TALK.fullmatch(clean_q + "?")
        or CONVERSATIONAL_GREETING.fullmatch(q_lower)
    ):
        return True

    clauses = [clause.strip() for clause in re.split(r"[,!?;.]+", q_lower) if clause.strip()]
    return bool(clauses) and all(
        SMALL_TALK.fullmatch(clause)
        or SMALL_TALK.fullmatch(clause + "?")
        or CONVERSATIONAL_GREETING.fullmatch(clause)
        or ADDITIONAL_SMALL_TALK.fullmatch(clause)
        or re.fullmatch(r"how(?:'s| is) it going", clause)
        for clause in clauses
    )


def task_route(call: Call, settings: Settings) -> str:
    properties = call.schema.get("properties") or {}
    allowed = list((properties.get("agent") or {}).get("enum") or [])
    routes = list((properties.get("route") or {}).get("enum") or [])

    question = question_of(call)

    if is_direct(question):
        wanted_route = "DIRECT_ANSWER" if "DIRECT_ANSWER" in routes else "SINGLE_AGENT"
        agent_name = "General-Assistant"
        if allowed:
            described = {a.name: a for a in roster_from(call.system)}
            roster = [described.get(n, Agent(n)) for n in allowed if n.lower() != MANAGER]
            agent_name = (general_agent(roster) or roster[0]).name if roster else allowed[0]

        return dumps(
            {
                "route": wanted_route
                if wanted_route in routes
                else (routes[0] if routes else "SINGLE_AGENT"),
                "agent": agent_name,
            }
        )

    if not allowed or not routes:
        return dumps(example(call.schema, SMALL_TALK_REPLY))

    described = {agent.name: agent for agent in roster_from(call.system)}
    roster = [described.get(name, Agent(name)) for name in allowed if name.lower() != MANAGER]

    agents = choose_agents(question, roster) or allowed[:1]
    wanted = "COMPLEX_TASK" if is_complex(question, agents) else "SINGLE_AGENT"

    return dumps({"route": wanted if wanted in routes else routes[0], "agent": agents[0]})


def plan(call: Call, settings: Settings) -> str:
    question = question_of(call)
    roster = roster_from(after(call.system, "AVAILABLE AGENT TYPES:"), PLAN_ROSTER_LINE)
    sub_tasks = []
    for number, name in enumerate(choose_agents(question, roster), start=1):
        sub_tasks.append(
            {
                "id": str(number),
                "agent_type": name,
                "description": f"From the {name} documents: {question}",
                "depends_on": [str(number - 1)] if number > 1 else [],
                "status": "pending",
            }
        )
    return dumps({"sub_tasks": sub_tasks})


def announce(call: Call, settings: Settings) -> str:
    steps = call.user
    at = steps.rfind("\n\nUSER DEMAND:\n")
    steps = steps[:at] if at >= 0 else steps
    names = DOCUMENTS_OF.findall(steps) or PLANNED_STEP.findall(steps)
    ordered = list(dict.fromkeys(name.strip() for name in names))
    if not ordered:
        return "I'm asking a specialist to work on this."
    return f"I'm asking {' then '.join(ordered)} to work on this."


def review(call: Call, settings: Settings) -> str:
    text = call.user
    start = text.rfind("REMAINING PLANNED STEPS:\n")
    remaining = text[start + len("REMAINING PLANNED STEPS:\n") :] if start >= 0 else ""
    remaining = remaining.split("\n\nAVAILABLE AGENT TYPES", 1)[0].strip()
    if not remaining or remaining.startswith(NO_STEP_LEFT):
        return dumps(
            {
                "decision": "DONE",
                "next_agent_type": None,
                "next_action": None,
                "reasoning": "No planned step remains.",
            }
        )
    return dumps(
        {
            "decision": "CONTINUE",
            "next_agent_type": None,
            "next_action": None,
            "reasoning": "The next planned step can start.",
        }
    )


def aggregate(call: Call, settings: Settings) -> str:
    text = after(call.user, "FINAL AGENT OUTPUT (Containing cumulative results):\n")
    final_output, _, history = text.rpartition("\n\nORIGINAL USER REQUEST:\n")
    results = step_results(history) or [final_output.strip() or text.strip()]
    lines = ["## Answer", ""]
    for number, result in enumerate(results, start=1):
        lines += [f"### Step {number}", "", result, ""]
    sources = list(
        dict.fromkeys(source.strip() for result in results for source in SOURCE_TAG.findall(result))
    )
    if sources:
        lines += [f"**Sources:** {', '.join(sources)}", ""]
    return "\n".join(lines).strip()


def step_results(history: str) -> list[str]:
    try:
        entries = ast.literal_eval(history.strip())
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return []
    if not isinstance(entries, list):
        return []
    results = [
        str(entry.get("message", "")).strip()
        for entry in entries
        if isinstance(entry, dict)
        and entry.get("role") == "assistant"
        and not RETRY_KEYS & set(entry)
    ]
    return list(dict.fromkeys(result for result in results if result))
