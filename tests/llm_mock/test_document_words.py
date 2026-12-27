"""The document-vocabulary fallback of the llm-mock router (issue #112)."""

import json
from pathlib import Path

import pytest
from clients import ROSTER, route_body

from llm_mock.document_words import DATA_FILE, GENERIC, best_document, build, topic_words
from llm_mock.mas_calls import document_domains

REPO = Path(__file__).parents[2]
DEMO = REPO / "demo_assets"
PACKAGE = REPO / "src" / "services" / "llm-mock" / "llm_mock"


def test_the_shipped_words_match_the_demo_documents():
    shipped = json.loads((PACKAGE / DATA_FILE).read_text(encoding="utf-8"))
    assert shipped == build(DEMO), (
        "llm_mock/document_words.json is out of date: run "
        "`python -m llm_mock.document_words ../../../demo_assets` in src/services/llm-mock"
    )


def test_one_entry_per_demo_document_with_its_title():
    titles = [entry["title"] for entry in build(DEMO)]
    assert titles == [
        "Q4 2025 Financial Report",
        "Employee Handbook",
        "Compliance Guidelines",
        "Expense Reimbursement Policy",
        "IT Security Policy",
    ]


def test_topic_words_keep_acronyms_and_drop_everyday_words():
    found = topic_words(
        "# Title\nUse MFA and SMS codes. Start the meeting this week with a laptop."
    )
    assert "mfa" in found and "sms" in found and "laptop" in found
    assert not {"start", "week", "use", "this"} & set(found)
    assert not set(found) & GENERIC


@pytest.mark.parametrize(
    "question, title",
    [
        ("Is alcohol reimbursable at a client dinner?", "Expense Reimbursement Policy"),
        ("Is SMS accepted as a second factor?", "IT Security Policy"),
        ("How much notice must I give before I resign from my salary job?", "Employee Handbook"),
        ("When do we file a suspicious activity report?", "Compliance Guidelines"),
    ],
)
def test_a_question_using_a_documents_words_points_to_it(question, title):
    assert best_document(question) == title


@pytest.mark.parametrize(
    "question",
    [
        "What is the capital of Peru?",
        "Give me a quick vegetarian dinner idea.",
        "How do I convert Celsius to Fahrenheit?",
        "What time is it?",
        "",
    ],
)
def test_one_shared_word_or_none_points_nowhere(question):
    assert best_document(question) is None


def test_the_document_title_gives_the_domain():
    assert document_domains("Is SMS accepted as a second factor?") == ["it_security"]
    assert document_domains("Is alcohol reimbursable at a client dinner?") == ["expenses"]
    assert document_domains("What is the capital of Peru?") == []


def route(server, question):
    return json.loads(server.content(route_body(question, ROSTER), "task_route"))


def test_the_router_uses_the_documents_when_no_keyword_matches(server):
    assert route(server, "Is SMS accepted as a second factor?")["agent"] == "Compliance-Officer"
    assert (
        route(server, "How much notice must a senior manager give before leaving?")["agent"]
        == "HR-Assistant"
    )
    assert route(server, "What is the capital of Peru?")["agent"] == "General-Assistant"
