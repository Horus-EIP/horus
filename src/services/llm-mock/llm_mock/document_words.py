"""Which demo document a question is about, from the documents' own words.

The router's keyword lists only know the words someone thought of. Each agent's
description names the documents it is grounded in ("Grounded in the Employee
Handbook and the Expense Policy"), so when the keywords find no domain, the
question's words are matched against the words of the five demo documents and
the document that shares the most distinctive ones gives the domain.

document_words.json holds the words, built from demo_assets/ with
``python -m llm_mock.document_words <demo_assets folder>``. A test fails when
it no longer matches the documents.
"""

from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from importlib import resources
from pathlib import Path

from llm_mock.words import words

DATA_FILE = "document_words.json"
MIN_LENGTH = 4
MIN_SCORE = 1.5
ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,5}\b")
TITLE = re.compile(r"^#\s+(?:.*?\s[—-]\s+)?(?P<title>.+?)\s*$", re.MULTILINE)

# Everyday words the documents happen to use, which say nothing about a topic.
# Stemmed with llm_mock.words.stem, like the document words.
GENERIC = frozenset(
    words(
        """
        able account across after again against ahead always another answer anyone
        around away back based basic before being best better between both bring
        build call came case change check clear close come complete content cover
        current date days default down during each early else end enough even ever
        every example fully give given goes going good great group have help here
        high hold immediately include issue keep know last later least less level
        like line list little long look made main make many mark maybe mean might
        minimum maximum more most move much must name need never next none note
        number often once only open order other over part people perform place
        point possible prior process provide put quickly rather reach ready real
        reason result right role rule same says second section self send should
        show side since single small some start state still such sure take team
        tell than that their them then there these thing think this those three
        through time today together total toward true type under unit until upon
        used using value very want week well what when where which while whose
        within without work would year yes zero one two four five
        """
    )
)


def document_title(text: str, fallback: str) -> str:
    match = TITLE.search(text)
    return match.group("title").strip() if match else fallback


def acronyms(text: str) -> set[str]:
    """Words the document writes in capitals (MFA, SMS, KYC): distinctive even when short."""
    return {word for word in words(" ".join(ACRONYM.findall(text))) if word.isalpha()}


def topic_words(text: str) -> list[str]:
    return sorted(
        {
            word
            for word in words(text)
            if word.isalpha() and len(word) >= MIN_LENGTH and word not in GENERIC
        }
        | acronyms(text)
    )


def build(folder: Path) -> list[dict]:
    """The title and topic words of every Markdown document in ``folder``."""
    documents = []
    for path in sorted(folder.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        documents.append(
            {
                "file": path.name,
                "title": document_title(text, path.stem),
                "words": topic_words(text),
            }
        )
    return documents


@lru_cache(maxsize=1)
def documents() -> tuple[tuple[str, frozenset[str]], ...]:
    data = json.loads(resources.files("llm_mock").joinpath(DATA_FILE).read_text(encoding="utf-8"))
    return tuple((entry["title"], frozenset(entry["words"])) for entry in data)


@lru_cache(maxsize=1)
def _document_count() -> dict[str, int]:
    counts: dict[str, int] = {}
    for _title, vocabulary in documents():
        for word in vocabulary:
            counts[word] = counts.get(word, 0) + 1
    return counts


def best_document(question: str) -> str | None:
    """The title of the document whose distinctive words the question uses most.

    A word found in one document counts 1, in two documents 1/2; a word in
    three or more says too little and counts 0. None unless one document
    scores at least MIN_SCORE and more than every other: one word alone is
    not enough ("capital" is in the financial report, but "the capital of
    Peru" is not about it).
    """
    counts = _document_count()
    asked = {
        word
        for word in words(question)
        if word not in GENERIC and (len(word) >= MIN_LENGTH or word in counts)
    }
    scores = []
    for title, vocabulary in documents():
        score = sum(1 / counts[word] for word in asked & vocabulary if counts[word] <= 2)
        scores.append((score, title))
    scores.sort(reverse=True)
    if not scores or scores[0][0] < MIN_SCORE:
        return None
    if len(scores) > 1 and scores[1][0] >= scores[0][0]:
        return None
    return scores[0][1]


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m llm_mock.document_words <demo_assets folder>", file=sys.stderr)
        return 2
    target = Path(__file__).with_name(DATA_FILE)
    target.write_text(json.dumps(build(Path(argv[0])), indent=1) + "\n", encoding="utf-8")
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
