import json
from pathlib import Path
from unittest.mock import patch

import jsonschema
import pytest
import yaml
from clients import ROSTER, mas_prompts, route_body, text_body

from llm_mock.mas_calls import domains_in, is_direct

PROMPTS = mas_prompts()
NAMES = {name for _, name, _, _ in ROSTER}
FACTUAL = (
    "What was our Q4 2025 revenue?",
    "What is the capital of Peru?",
    "How many days of annual leave do employees get?",
    "What does the IT security policy say about passwords?",
    "Which GDPR obligations apply to client data?",
    "What is the hotel cap per night?",
    "Who signed the attestation?",
    "Compare our Q4 spend against what the expense policy allows and flag anything out of policy.",
    "Review the Q4 financials and the GDPR audit findings",
    "Summarise everything",
)
GREETINGS = ("Hello!", "hi there", "Thanks!", "Thank you very much", "good morning", "How are you?")


def route(server, question, roster=ROSTER):
    body = route_body(question, roster)
    schema = body["response_format"]["json_schema"]["schema"]
    reply = json.loads(server.content(body, "task_route"))
    jsonschema.validate(reply, schema)
    return reply


@pytest.mark.parametrize("question", FACTUAL + GREETINGS)
def test_every_route_is_valid_against_the_schema_sent(server, question):
    route(server, question)


@pytest.mark.parametrize(
    "question, agent",
    [
        ("What was our Q4 2025 revenue?", "Finance-Analyst"),
        ("How many days of annual leave do employees get?", "HR-Assistant"),
        ("What does the IT security policy say about passwords?", "Compliance-Officer"),
        ("Which GDPR obligations apply to client data?", "Compliance-Officer"),
        ("What is the hotel cap per night?", "Finance-Analyst"),
        ("What is the capital of Peru?", "General-Assistant"),
        ("Who signed the attestation?", "General-Assistant"),
    ],
)
def test_one_domain_goes_to_its_agent(server, question, agent):
    assert route(server, question) == {"route": "SINGLE_AGENT", "agent": agent}


@pytest.mark.parametrize(
    "question, agent",
    [
        ("When are salaries reviewed?", "HR-Assistant"),
        ("Who approves a purchase?", "Finance-Analyst"),
        ("Does my account require authentication?", "Compliance-Officer"),
        ("Find references in the knowledge base.", "Researcher"),
        ("When is the amount on an invoice payable?", "Finance-Analyst"),
        ("What is the retention period for records?", "Compliance-Officer"),
        ("How should sensitive data be handled?", "Compliance-Officer"),
        ("Who approves an exception to a control?", "Compliance-Officer"),
        ("What is the performance review process?", "HR-Assistant"),
        ("Summarize findings across these reports.", "Researcher"),
        ("Do these documents contain conflicting claims, and where?", "Researcher"),
    ],
)
def test_routes_general_domain_vocabulary(server, question, agent):
    assert route(server, question) == {"route": "SINGLE_AGENT", "agent": agent}


@pytest.mark.parametrize(
    "question",
    [
        "Which dates are in this document?",
        "Summarize this document.",
        "Who is this document intended for?",
        "What questions does this document leave unanswered?",
    ],
)
def test_single_document_questions_are_not_research_requests(server, question):
    roster = tuple(
        (
            agent_id,
            name,
            description + " document research" if name == "Researcher" else description,
            kind,
        )
        for agent_id, name, description, kind in ROSTER
    )
    assert route(server, question, roster) == {
        "route": "SINGLE_AGENT",
        "agent": "General-Assistant",
    }


@pytest.mark.parametrize(
    "question",
    [
        "Which documents mention the contract?",
        "Where in our documents is the contract mentioned?",
        "List the sources for the contract.",
    ],
)
def test_research_requests_are_routed_to_researcher(server, question):
    assert route(server, question) == {"route": "SINGLE_AGENT", "agent": "Researcher"}


@pytest.mark.parametrize(
    "word, domain",
    [
        ("financials", "finance"),
        ("processing", "compliance"),
        ("restricted", "compliance"),
        ("salaries", "hr"),
    ],
)
def test_domain_keywords_and_questions_use_the_same_stemming(word, domain):
    assert domain in domains_in(word)


@pytest.mark.parametrize(
    "question, first",
    [
        (
            "Compare our Q4 spend against what the expense policy allows and flag anything out of policy.",
            "Finance-Analyst",
        ),
        ("Review the Q4 financials and the GDPR audit findings", "Finance-Analyst"),
        ("How does Q4 revenue stack up versus the 2024 figures?", "Finance-Analyst"),
        ("Assess the financial forecast alongside security requirements.", "Finance-Analyst"),
        ("How do compliance obligations relate to the quarterly budget?", "Compliance-Officer"),
    ],
)
def test_two_domains_or_a_comparison_are_a_complex_task(server, question, first):
    assert route(server, question) == {"route": "COMPLEX_TASK", "agent": first}


def test_the_agent_always_comes_from_the_schema_s_list(server):
    roster = [agent for agent in ROSTER if agent[1] in ("Researcher", "HR-Assistant")]
    assert route(server, "What was our Q4 2025 revenue?", roster)["agent"] in {
        "Researcher",
        "HR-Assistant",
    }
    no_descriptions = [(agent_id, name, "", kind) for agent_id, name, _, kind in roster]
    assert route(server, "What is the capital of Peru?", no_descriptions)["agent"] == "HR-Assistant"


def test_a_route_schema_of_another_shape_still_gets_valid_json(server):
    body = route_body("What was our Q4 2025 revenue?")
    schema = {"type": "object", "properties": {"route": {"type": "string"}}, "required": ["route"]}
    body["response_format"]["json_schema"]["schema"] = schema
    jsonschema.validate(json.loads(server.content(body)), schema)


def test_route_requires_the_schema_in_the_request(server):
    with patch(__name__ + ".route_body", return_value={"response_format": {}}):
        with pytest.raises(KeyError):
            route(server, "A question")


@pytest.mark.parametrize("greeting", GREETINGS)
def test_greetings_are_answered_directly(greeting):
    assert is_direct(greeting)


@pytest.mark.parametrize("question", FACTUAL)
def test_a_factual_question_is_never_answered_directly(server, question):
    assert not is_direct(question)
    reply = route(server, question)
    assert reply["route"] in ("SINGLE_AGENT", "COMPLEX_TASK")
    assert reply["agent"] in NAMES


@pytest.mark.parametrize(
    "question",
    [
        "What % of revenue came from cloud?",
        "What was the root cause of the P1 incident?",
        "Budget for 2024-2025",
        "What is the power consumption of the office?",
        "What was revenue minus expenses?",
        "How does 2 + 2 affect the forecast?",
        "Calculate 2 + 2 and show the revenue forecast",
        "What is (3 + 4",
        "Calculate balance * 2",
    ],
)
def test_document_questions_with_math_terms_are_not_direct(question):
    assert not is_direct(question)


@pytest.mark.parametrize(
    "question",
    [
        "what is 2 plus 2?",
        "3 times 4",
        "8 - 3",
        "calculate 12 / 3",
        "5 * 2",
        "10 % 3",
        "compute 6 * (2 + 5)",
        "how much is 64 divided by 8?",
        "what's 15% of 200",
        "square root of 81",
        "2 to the power of 5",
        "2,000 - 800 =",
    ],
)
def test_complete_arithmetic_expressions_are_direct(question):
    assert is_direct(question)


@pytest.mark.parametrize(
    "greeting",
    [
        "Hello, how's it going?",
        "Okay, goodbye!",
        "Thanks, that is all for now.",
    ],
)
def test_complete_conversational_clauses_are_direct(greeting):
    assert is_direct(greeting)


def test_the_plan_chains_one_step_per_agent_named_by_agent(server):
    question = "Compare our Q4 spend against what the expense policy allows and flag anything out of policy."
    body = text_body(PROMPTS.get_decomposition_prompt(question, list(ROSTER)), 2048)
    plan = json.loads(PROMPTS.clean_json_output(server.content(body, "plan")))
    assert plan == {
        "sub_tasks": [
            {
                "id": "1",
                "agent_type": "Finance-Analyst",
                "description": f"From the Finance-Analyst documents: {question}",
                "depends_on": [],
                "status": "pending",
            },
            {
                "id": "2",
                "agent_type": "HR-Assistant",
                "description": f"From the HR-Assistant documents: {question}",
                "depends_on": ["1"],
                "status": "pending",
            },
        ]
    }


def test_a_plan_for_one_domain_has_one_step(server):
    body = text_body(PROMPTS.get_decomposition_prompt("What is the capital of Peru?", list(ROSTER)))
    steps = json.loads(server.content(body, "plan"))["sub_tasks"]
    assert [step["agent_type"] for step in steps] == ["General-Assistant"]


def wrapped(description: str) -> str:
    return (
        "You are ONE specialist in a multi-step team. Do ONLY the task assigned to you below "
        "— other specialists handle the rest and the results are combined at the end. Stay in "
        f"your lane and be concise.\n\n=== Your assigned task ===\n{description}"
    )


def test_the_announcement_names_the_agents_in_order(server):
    steps = [
        {"agent_type": "analyst", "description": wrapped("From the Finance-Analyst documents: q")},
        {"agent_type": "general", "description": wrapped("From the HR-Assistant documents: q")},
    ]
    body = text_body(PROMPTS.get_manager_announcement_prompt("q", steps))
    assert server.content(body, "announce") == (
        "I'm asking Finance-Analyst then HR-Assistant to work on this."
    )


def test_an_announcement_without_named_agents_uses_their_types(server):
    steps = [
        {"agent_type": "analyst", "description": "Handle the numbers"},
        {"agent_type": "researcher", "description": "Read around"},
    ]
    body = text_body(PROMPTS.get_manager_announcement_prompt("q", steps))
    assert server.content(body, "announce") == "I'm asking analyst then researcher to work on this."


def review(server, remaining):
    prompt = PROMPTS.get_manager_review_prompt(
        "Compare Q4 spend with the policy",
        "=== Chain transcript (in order) ===\n...",
        remaining,
        ["researcher", "analyst"],
    )
    return json.loads(PROMPTS.clean_json_output(server.content(text_body(prompt, 384), "review")))


def test_the_review_continues_while_steps_remain_and_is_done_after(server):
    remaining = [{"agent_type": "general", "description": "From the HR-Assistant documents: q"}]
    assert review(server, remaining)["decision"] == "CONTINUE"
    done = review(server, [])
    assert done["decision"] == "DONE"
    assert done["next_agent_type"] is None and done["next_action"] is None
    assert done["reasoning"]


def test_the_aggregate_has_one_section_per_step_and_the_sources(server):
    history = [
        {"role": "user", "message": "Compare Q4 spend with the policy"},
        {"role": "assistant", "message": "Q4 spend was $3.1M. [1_Q4_2025_Financial_Report.md]"},
        {
            "role": "assistant",
            "message": "first try",
            "status": "failed",
            "reason": "error",
            "attempt": 1,
        },
        {
            "role": "assistant",
            "message": "Hotels are capped at $250.\n\nMore. [4_Expense_Policy.md]",
        },
        {
            "role": "assistant",
            "message": "Hotels are capped at $250.\n\nMore. [4_Expense_Policy.md]",
        },
    ]
    body = text_body(
        PROMPTS.get_prompt_final_answer_generation(history, history[-1]["message"]), 3072
    )
    assert server.content(body, "aggregate") == (
        "## Answer\n\n"
        "### Step 1\n\nQ4 spend was $3.1M. [1_Q4_2025_Financial_Report.md]\n\n"
        "### Step 2\n\nHotels are capped at $250.\n\nMore. [4_Expense_Policy.md]\n\n"
        "**Sources:** 1_Q4_2025_Financial_Report.md, 4_Expense_Policy.md"
    )


def test_an_aggregate_with_an_unreadable_history_keeps_the_final_output(server):
    body = text_body(PROMPTS.get_prompt_final_answer_generation("not a list(", "Only this."))
    assert server.content(body, "aggregate") == "## Answer\n\n### Step 1\n\nOnly this."
    body = text_body(PROMPTS.get_prompt_final_answer_generation({"role": "user"}, "Still this."))
    assert server.content(body, "aggregate") == "## Answer\n\n### Step 1\n\nStill this."


def test_router_accuracy_on_testset(server):
    testset_path = Path(__file__).parents[2] / "tests" / "mas" / "data" / "router_testset.yaml"
    with open(testset_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    items = data["items"]
    assert items, "Router test set is empty"
    correct = 0
    total = len(items)

    for item in items:
        question = item["question"]
        expected_route = item["route"]
        expected_agents = item.get("agents", [])

        if expected_route == "DIRECT_ANSWER":
            route_ok = is_direct(question)
            agent_ok = True
        else:
            reply = route(server, question)
            route_ok = reply["route"] == expected_route
            agent_ok = True
            if expected_agents:
                agent_ok = reply["agent"] in expected_agents

        if route_ok and agent_ok:
            correct += 1

    accuracy = correct / total if total > 0 else 0
    assert accuracy >= 0.90, f"Current accuracy : {accuracy * 100:.1f}% (required threshold : 90%)"


def test_router_accuracy_on_development_set(server):
    holdout_path = Path(__file__).parents[2] / "tests" / "mas" / "data" / "router_holdout.yaml"
    assert holdout_path.exists(), "Router development dataset missing."

    with open(holdout_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    items = data["items"]
    assert items, "Router development set is empty"
    correct = 0
    total = len(items)

    for item in items:
        expected_route = item["route"]
        expected_agents = item.get("agents", [])

        if expected_route == "DIRECT_ANSWER":
            route_ok = is_direct(item["question"])
            agent_ok = True
        else:
            reply = route(server, item["question"])
            route_ok = reply["route"] == expected_route
            agent_ok = True
            if expected_agents:
                agent_ok = reply["agent"] in expected_agents

        if route_ok and agent_ok:
            correct += 1

    accuracy = correct / total if total > 0 else 0
    assert accuracy >= 0.90, (
        f"Development-set accuracy : {accuracy * 100:.1f}% (required threshold : 90%)"
    )


FRESH_HOLDOUT_TARGET = 0.90  # the 0.1.3 target; not enforced yet


def test_router_accuracy_on_the_fresh_holdout_report_only(server, capsys):
    """Report-only: prints the accuracy on the fresh holdout and never fails on it.

    router_fresh_holdout.yaml was written apart from the routing rules. The 90%
    bar on it is the 0.1.3 target, so this test only checks that every question
    gets a schema-valid route and prints the score. Do not tune the rules on it.
    """
    path = Path(__file__).parents[2] / "tests" / "mas" / "data" / "router_fresh_holdout.yaml"
    items = yaml.safe_load(path.read_text(encoding="utf-8"))["items"]
    assert items, "Router fresh holdout is empty"
    missed = []
    for item in items:
        question = item["question"]
        if item["route"] == "DIRECT_ANSWER":
            correct = is_direct(question)
        else:
            reply = route(server, question)
            correct = reply["route"] == item["route"] and (
                not item.get("agents") or reply["agent"] in item["agents"]
            )
        if not correct:
            missed.append(item["id"])
    accuracy = 1 - len(missed) / len(items)
    with capsys.disabled():
        print(
            f"\nFresh holdout (report only): {accuracy * 100:.1f}% of {len(items)}, "
            f"0.1.3 target {FRESH_HOLDOUT_TARGET * 100:.0f}%, missed {missed}"
        )


# Issue #112: general forms that replace the test-set phrase "what can you do?".
@pytest.mark.parametrize(
    "question",
    [
        "thank you, that helped",
        "thanks, that was really helpful",
        "that makes sense, thanks",
        "what can you do?",
        "what can you help me with?",
        "how can you help me?",
        "what are your capabilities",
        "good day to you horus",
        "calculate 15 multiply by 4",
    ],
)
def test_general_small_talk_capability_and_arithmetic_forms_are_direct(question):
    assert is_direct(question)


@pytest.mark.parametrize(
    "question",
    [
        "What can you tell me about the MFA rules?",
        "How can the help desk reset my password?",
        "Is the expense policy clear about alcohol?",
    ],
)
def test_questions_with_those_words_are_not_direct(question):
    assert not is_direct(question)


def test_which_of_our_documents_is_a_research_request(server):
    assert route(server, "Which of our documents mention the COO?")["agent"] == "Researcher"
