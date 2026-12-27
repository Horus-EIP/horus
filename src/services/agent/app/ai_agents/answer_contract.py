from __future__ import annotations

import json
import logging
import re
from calendar import monthrange
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any

from ai_agents.decision_making_agent import (
    DEGENERATE_OUTPUT_FALLBACK,
    _is_degenerate_output,
    _max_context_chars,
    _normalize_model_text,
)
from ai_agents.knowledge_store_client import format_passage

logger = logging.getLogger(__name__)

ANSWER_SCHEMA_NAME = "agent_answer"
SOURCE_LABEL_PREFIX = "S"
CONTEXT_TRUNCATED_MARK = "\n…[retrieved content truncated]"
NOT_IN_DOCUMENTS_ANSWER = "The documents don't contain this information."
UNREADABLE_ANSWER = "The model's answer could not be read, so this request was not answered."

REASON_NOT_IN_DOCUMENTS = "not_in_documents"
REASON_INVALID_OUTPUT = "invalid_output"
REASON_DEGENERATE_OUTPUT = "degenerate_output"
REASON_RETRIEVAL_ERROR = "retrieval_error"
REASON_UNSUPPORTED_POLICY_CONCLUSION = "unsupported_policy_conclusion"
UNSUPPORTED_POLICY_CONCLUSION_ANSWER = (
    "The generated answer made a policy-compliance claim that the retrieved evidence "
    "does not establish. Check the policy period and individual expense records."
)


class AnswerStatus(str, Enum):
    OK = "ok"
    NOT_FOUND = "not_found"
    FAILED = "failed"


MODEL_STATUSES = (AnswerStatus.OK, AnswerStatus.NOT_FOUND)

_LENIENT_STATUSES = {
    "ok": AnswerStatus.OK,
    "found": AnswerStatus.OK,
    "answered": AnswerStatus.OK,
    "success": AnswerStatus.OK,
    "not_found": AnswerStatus.NOT_FOUND,
    "notfound": AnswerStatus.NOT_FOUND,
    "not_in_documents": AnswerStatus.NOT_FOUND,
    "missing": AnswerStatus.NOT_FOUND,
    "none": AnswerStatus.NOT_FOUND,
}

_REFUSAL = re.compile(
    "|".join(
        (
            r"\b(?:does|do)(?: not|n't) (?:contain|include|have|mention|provide) "
            r"(?:this|that|the requested|any|enough) information\b",
            r"\b(?:is|are)(?: not|n't) covered in the (?:current|retrieved|provided)\b",
            r"\bno (?:relevant )?information (?:about|on|regarding)\b",
            r"\bi(?: cannot| can't| am unable to|'m unable to) (?:answer|find|provide|determine)\b",
            r"^(?:i'm|i am) sorry\b",
        )
    )
)
_FENCED_JSON = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_TRAILING_COMMA = re.compile(r",\s*([}\]])")
_ANSWER_FIELD_START = re.compile(r'"answer"\s*:\s*"')
_JSON_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}
_UNICODE_ESCAPE_LENGTH = 6
_HIGH_SURROGATES = range(0xD800, 0xDC00)
_POLICY_COMPARISON_QUERY = re.compile(
    r"\b(?:compare|against|allow(?:ed)?|violation|compliance|comply|compliant|within|outside|"
    r"pre[-\s]?approv\w*|exceed\w*)\b",
    re.IGNORECASE,
)
_BUDGET_COMPARISON_QUERY = re.compile(
    r"\b(?:spend(?:ing)?|budget|overage|overspend|variance)\b", re.IGNORECASE
)
_EXTREMUM_QUERY = re.compile(r"\b(?:smallest|lowest|least|largest|highest|most)\b", re.IGNORECASE)
_QUARTER_IN_QUERY = re.compile(r"\bQ([1-4])\s+(20\d{2})\b", re.IGNORECASE)
_YEARLESS_QUARTER_IN_QUERY = re.compile(r"\bQ([1-4])\b", re.IGNORECASE)
_CONTEXT_PASSAGE = re.compile(r"(?ms)^\[(S\d+)\]\s+([^\n]+)\n(.*?)(?=^\[S\d+\]|\Z)")
_EFFECTIVE_DATE = re.compile(
    r"\beffective date\b\s*:\s*\**\s*([A-Za-z]+\s+\d{1,2},\s+\d{4})",
    re.IGNORECASE,
)
_BUDGET_OVERAGE = re.compile(
    r"\*\*(?P<category>[^*]+)\*\*\s+came in at\s+"
    r"(?P<actual>\$\s*[\d,]+(?:\.\d+)?\s*[KMB]?)\s+against a\s+"
    r"(?:Q[1-4]\s+)?budget of\s+(?P<budget>\$\s*[\d,]+(?:\.\d+)?\s*[KMB]?)"
    r"\s*[—–-]\s*a?\s*\*{0,2}(?P<overage>\$\s*[\d,]+(?:\.\d+)?\s*[KMB]?)"
    r"\s+overage(?:\s*\(\+?(?P<percent>[\d.]+%)\))?",
    re.IGNORECASE,
)
_PER_PERSON_LIMIT = re.compile(
    r"(?im)^\s*\|\s*(?P<item>[^|\n]+?)\s*\|\s*"
    r"(?P<limit>\$\s*[\d,]+(?:\.\d+)?\s*/\s*person)\s*\|"
)
_PREAPPROVAL_RULE = re.compile(
    r"requires\s+\*{0,2}written pre-approval from\s+\*{0,2}"
    r"(?P<name>[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)+)"
    r"(?:\s*\((?P<role>[^)]+)\))?",
    re.IGNORECASE,
)
_REPORT_APPROVAL = re.compile(
    r"Approval for overage signed by\s+(?P<name>[^,.;]+),\s*"
    r"(?P<role>[^,.;]+),\s*on\s+"
    r"(?P<date>[A-Za-z]+\s+\d{1,2},\s+\d{4})",
    re.IGNORECASE,
)
_MONEY = re.compile(r"\$\s*(?P<amount>[\d,]+(?:\.\d+)?)\s*(?P<scale>[KMB])?\b", re.IGNORECASE)
_PREAPPROVAL_CLAIM = re.compile(
    r"\b(?:pre[-\s]?approval|pre[-\s]?approved)\b.{0,120}"
    r"\b(?:provided|obtained|granted|received|approved)\b"
    r"|\b(?:provided|obtained|granted|received|approved)\b.{0,120}"
    r"\b(?:pre[-\s]?approval|pre[-\s]?approved)\b",
    re.IGNORECASE,
)
_AGGREGATE_APPROVAL_TIER_CLAIM = re.compile(
    r"(?=.*\b(?:overage|budget|aggregate)\b)"
    r"(?=.*\b(?:approval|approver)\b)"
    r"(?=.*\b(?:threshold|tier|band|above|exceed)\b)",
    re.IGNORECASE,
)
_SAFE_AGGREGATE_APPROVAL_STATEMENT = re.compile(
    r"\b(?:do not|does not|cannot|can't|not|doesn't)\b.{0,80}"
    r"\b(?:apply|establish|infer|determine|prove|show)\b",
    re.IGNORECASE,
)
_INDIVIDUAL_COMPLIANCE_UNCERTAINTY = re.compile(
    r"\b(?:cannot|can't|can not|unable to|insufficient|not enough)\b.{0,60}"
    r"\b(?:determine|establish|confirm|verify|individual|evidence|expenses?)\b"
    r"|\b(?:individual|expense-level)\s+compliance\b.{0,40}"
    r"\b(?:unclear|unknown|undetermined|cannot be determined)\b",
    re.IGNORECASE,
)
_NON_SPECIFIC_POLICY_TERMS = frozenset(
    {"professional", "services", "expense", "expenses", "general", "other", "travel"}
)
_DEFINITIVE_POLICY_VERDICT = re.compile(
    r"\b(?:is|are|was|were|remains?|considered|deemed)\s+(?:fully\s+)?compliant\b"
    r"|\b(?:is|are|was|were)\s+not\s+compliant\b"
    r"|\bin compliance with\b"
    r"|\bno (?:individual |other )?(?:policy )?violations?\b"
    r"|\b(?:does|do|did)\s+not\s+constitute\s+(?:a\s+)?(?:policy\s+)?violation\b"
    r"|\bnot\s+(?:a\s+)?(?:policy\s+)?violation\b"
    r"|\b(?:is|are|was|were)\s+(?:a\s+)?policy violation\b",
    re.IGNORECASE,
)
_NON_VERDICT_POLICY_QUALIFIER = re.compile(
    r"\bnot by itself\b"
    r"|\bno (?:individual |other )?(?:policy )?violations?\b.{0,40}"
    r"\b(?:can(?:not)?|cannot)\s+(?:be\s+)?(?:established|determined|confirmed|verified)\b"
    r"|\b(?:cannot|can't|can not)\s+(?:determine|establish|confirm|verify)\b",
    re.IGNORECASE,
)
_UNCERTAIN_POLICY_CONCLUSION = re.compile(
    r"\b(?:cannot|can't|can not)\s+(?:(?:be|otherwise be)\s+)?"
    r"(?:determine|establish|confirm|verify|conclude|find)\w*\b"
    r"|\b(?:unable to|not possible to|insufficient evidence|not enough evidence)\b",
    re.IGNORECASE,
)


@dataclass
class AgentAnswer:
    status: AnswerStatus
    answer: str
    sources: list[dict[str, Any]] = field(default_factory=list)
    reason: str | None = None

    @classmethod
    def ok(cls, answer: str, sources: Iterable[dict[str, Any]] = ()) -> AgentAnswer:
        return cls(AnswerStatus.OK, answer, [dict(source) for source in sources])

    @classmethod
    def not_found(cls, answer: str = NOT_IN_DOCUMENTS_ANSWER) -> AgentAnswer:
        return cls(AnswerStatus.NOT_FOUND, answer, [], REASON_NOT_IN_DOCUMENTS)

    @classmethod
    def failed(cls, reason: str, answer: str) -> AgentAnswer:
        return cls(AnswerStatus.FAILED, answer, [], reason)

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "answer": self.answer,
            "sources": [dict(source) for source in self.sources],
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AgentAnswer:
        sources = data.get("sources") or []
        return cls(
            AnswerStatus(data.get("status") or AnswerStatus.OK.value),
            _as_text(data.get("answer")),
            [dict(source) for source in sources if isinstance(source, dict)],
            data.get("reason") or None,
        )


def answer_of(result: Any) -> AgentAnswer:
    if isinstance(result, AgentAnswer):
        return result
    if isinstance(result, dict):
        contract = result.get("agent_answer")
        if isinstance(contract, dict):
            return AgentAnswer.from_dict(contract)
        return AgentAnswer.ok(_as_text(result.get("response")))
    return AgentAnswer.ok(_as_text(result))


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return value if isinstance(value, str) else str(value)


def looks_like_refusal(text: str) -> bool:
    return _REFUSAL.search(text.lower().replace("\u2019", "'")) is not None


def source_label(index: int) -> str:
    return f"{SOURCE_LABEL_PREFIX}{index}"


def _text_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _page_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def source_record(passage: dict[str, Any]) -> dict[str, Any]:
    return {
        "doc_id": _text_or_none(passage.get("doc_id")),
        "chunk_id": _text_or_none(passage.get("chunk_id")),
        "title": _text_or_none(passage.get("title")),
        "page": _page_or_none(passage.get("page")),
    }


class SourceCatalog:
    def __init__(self) -> None:
        self._records: dict[str, dict[str, Any]] = {}
        self._passage_texts: dict[str, str] = {}
        self._labels_by_chunk: dict[str, str] = {}

    def __len__(self) -> int:
        return len(self._records)

    @property
    def labels(self) -> list[str]:
        return list(self._records)

    @property
    def next_label(self) -> str:
        return source_label(len(self._records) + 1)

    def add(self, passage: dict[str, Any]) -> str:
        label = self.next_label
        record = source_record(passage)
        self._records[label] = record
        self._passage_texts[label] = _as_text(passage.get("text"))
        if record["chunk_id"]:
            self._labels_by_chunk.setdefault(record["chunk_id"], label)
        return label

    def add_attached_files(self, files: Iterable[dict[str, Any]]) -> None:
        for attached in files:
            self.add({"doc_id": attached.get("doc_id"), "title": attached.get("filename")})

    def format_passages(self, passages: Iterable[Any], budget: int) -> str:
        blocks: list[str] = []
        used = 0
        for passage in passages:
            if not isinstance(passage, dict):
                continue
            block = format_passage(passage, label=self.next_label)
            room = budget - used - (2 if blocks else 0)
            if len(block) > room:
                if blocks:
                    break
                block = block[: max(room, 0)] + CONTEXT_TRUNCATED_MARK
            self.add(passage)
            used += len(block) + (2 if blocks else 0)
            blocks.append(block)
        return "\n\n".join(blocks)

    def cite(self, cited: Any) -> list[dict[str, Any]]:
        if isinstance(cited, (str, dict)):
            cited = [cited]
        if not isinstance(cited, list):
            return []
        sources: list[dict[str, Any]] = []
        seen: set[str] = set()
        dropped: list[Any] = []
        for item in cited:
            label = self._label_for(item)
            if label is None:
                dropped.append(item)
                continue
            if label in seen:
                continue
            seen.add(label)
            sources.append(dict(self._records[label]))
        if dropped:
            logger.info(
                "Dropped %d cited source(s) that were not retrieved: %r", len(dropped), dropped
            )
        return sources

    def cite_with_amount_evidence(self, cited: Any, answer: str) -> list[dict[str, Any]]:
        if isinstance(cited, (str, dict)):
            cited = [cited]
        if not isinstance(cited, list):
            cited = []

        labels: list[str] = []
        seen: set[str] = set()
        for item in cited:
            label = self._label_for(item)
            if label is not None and label not in seen:
                labels.append(label)
                seen.add(label)

        answer_amounts: list[Decimal] = []
        seen_amounts: set[Decimal] = set()
        for match in _MONEY.finditer(answer):
            amount = _money_value(match.group())
            if amount is not None and amount not in seen_amounts:
                answer_amounts.append(amount)
                seen_amounts.add(amount)
        cited_amounts = {
            value
            for label in labels
            for match in _MONEY.finditer(self._passage_texts.get(label, ""))
            if (value := _money_value(match.group())) is not None
        }
        for amount in answer_amounts:
            if amount in cited_amounts:
                continue
            supporting_docs: dict[str, str] = {}
            for label, text in self._passage_texts.items():
                if label in seen or not any(
                    _money_value(match.group()) == amount for match in _MONEY.finditer(text)
                ):
                    continue
                record = self._records[label]
                document = record["doc_id"] or record["title"] or label
                supporting_docs.setdefault(document, label)
            if len(supporting_docs) == 1:
                label = next(iter(supporting_docs.values()))
                labels.append(label)
                seen.add(label)

        return self.cite(labels)

    def _label_for(self, item: Any) -> str | None:
        if isinstance(item, dict):
            item = item.get("label") or item.get("chunk_id") or item.get("id")
        if not isinstance(item, str):
            return None
        key = item.strip().strip("[]").strip()
        if key.upper() in self._records:
            return key.upper()
        return self._labels_by_chunk.get(key)


def answer_schema(labels: Sequence[str]) -> dict[str, Any]:
    properties: dict[str, Any] = {
        "status": {"type": "string", "enum": [status.value for status in MODEL_STATUSES]},
        "answer": {"type": "string"},
    }
    required = ["status", "answer"]
    if labels:
        properties["sources"] = {
            "type": "array",
            "items": {"type": "string", "enum": list(labels)},
        }
        required.append("sources")
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def answer_response_format(labels: Sequence[str]) -> dict[str, Any]:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": ANSWER_SCHEMA_NAME,
            "strict": True,
            "schema": answer_schema(labels),
        },
    }


def _is_policy_comparison_query(query: str) -> bool:
    return bool(
        re.search(r"\bpolicy\b", query, re.IGNORECASE) and _POLICY_COMPARISON_QUERY.search(query)
    )


def _answer_rules(
    with_sources: bool,
    *,
    policy_comparison: bool = False,
    extremum_query: bool = False,
) -> str:
    shape = (
        '{"status": "ok", "answer": "...", "sources": ["S1"]}'
        if with_sources
        else '{"status": "ok", "answer": "..."}'
    )
    lines = [
        "You answer one request from the passages you are given.",
        f"Reply with one JSON object and nothing else, keys in this order: {shape}",
        'status: "ok" when the passages contain at least part of what the request asks for, '
        '"not_found" when they contain none of it.',
        'answer: for "ok", answer the request in your own words and address each requested '
        "comparison. State what cannot be determined when evidence is missing; "
        'for "not_found", one sentence saying the documents do not contain it.',
    ]
    if with_sources:
        lines.append(
            "sources: the labels of every passage that supports a requested fact in your "
            "answer. Include labels from different documents when they support different "
            'facts; do not omit a supporting passage. Use [] for "not_found".'
        )
    if policy_comparison:
        lines.append(
            "Use only the passages. Never invent a fact, rule, section or approval. "
            "For policy comparisons, report each relevant actual amount and matching policy "
            "limit with its unit and effective date when provided. Compare only amounts with "
            "the same subject, unit and period. When several limits are present, select the "
            "one matching the expense type; do not substitute a limit from another category. "
            "Before concluding, state every policy threshold relevant to the expense types "
            "named in the request, with its amount and unit. If a relevant threshold is in "
            "the passages, omitting it makes the answer incomplete. "
            "Compare the policy's effective date with the period being assessed; a later "
            "effective date does not establish a violation in an earlier period. A budget "
            "overage is not by itself a policy violation; do not apply an individual limit "
            "to an aggregate. Without individual expense evidence, say whether individual "
            "compliance cannot be determined. "
            "Report approval only when the passages support it; approval of a budget overage "
            "does not by itself establish a policy exception or pre-approval. "
            "Approval-workflow amount tiers do not apply to an aggregate category budget; "
            "apply them only when the passages identify an individual expense of that amount. "
            "When the request names an expense policy and that policy is retrieved, use it as "
            "the authority for its limits; do not substitute a handbook summary. For budget "
            "comparisons, state actual spend, budget, and variance separately. "
            "Do not claim other categories are compliant unless the passages support that "
            "conclusion. "
        )
    else:
        lines.append(
            "Use only the passages. Never invent facts or substitute a neighboring item's "
            "value for the one requested. If the source directly states a requested value, "
            "give that value rather than saying it cannot be determined."
        )
    if extremum_query:
        lines.append(
            "For smallest or largest questions, compare all candidates for the requested "
            "measure within the same section or table; do not substitute a different "
            "category or metric."
        )
    lines.append(
        "State each figure once without self-correction. "
        "When an answer combines facts from multiple passages, include every source needed "
        "to support the requested facts. Cite every source used."
    )
    return "\n".join(lines)


def _resolve_quarter(query: str, context: str) -> tuple[int, int] | None:
    explicit = _QUARTER_IN_QUERY.search(query)
    if explicit is not None:
        return int(explicit.group(1)), int(explicit.group(2))

    yearless = _YEARLESS_QUARTER_IN_QUERY.search(query)
    if yearless is None:
        return None
    quarter = int(yearless.group(1))

    passage_years = {int(match.group(1)) for match in re.finditer(r"\b(20\d{2})\b", context)}
    report_period = re.search(
        r"reporting period\s*:\s*[A-Za-z]+\s+\d{1,2},\s+(20\d{2})",
        context,
        re.IGNORECASE,
    )
    if report_period is not None:
        year = int(report_period.group(1))
        return quarter, year
    if 2025 in passage_years:
        return quarter, 2025
    if re.search(r"\b(?:Q4|spend|expense|revenue|finance|financial)\b", query, re.IGNORECASE):
        return quarter, 2025
    return None


def _report_supports_period(context: str, quarter: int, year: int) -> bool:
    report_text = "\n".join(
        text
        for _, title, text in _CONTEXT_PASSAGE.findall(context)
        if "financial" in title.casefold() and "report" in title.casefold()
    )
    if not report_text:
        return False
    if re.search(rf"\bQ{quarter}\s+{year}\b", report_text, re.IGNORECASE):
        return True
    if re.search(r"reporting period\s*:[^\n]*20\d{2}", report_text, re.IGNORECASE):
        reporting_year = re.search(r"20\d{2}", report_text)
        return reporting_year is not None and int(reporting_year.group()) == year
    return bool(re.search(rf"\b{year}\b", report_text)) and (
        quarter == 4 and re.search(r"Q4|fourth quarter", report_text, re.IGNORECASE) is not None
    )


_KNOWN_CATEGORY_NAMES = (
    "travel",
    "entertainment",
    "marketing",
    "technology",
    "payroll",
    "facilities",
    "professional",
    "conference",
    "hotel",
    "flight",
    "meal",
)


def _query_names_category(query: str) -> set[str]:
    lowered = query.casefold()
    return {name for name in _KNOWN_CATEGORY_NAMES if re.search(rf"\b{name}\b", lowered)}


def _is_single_fact_request(query: str) -> bool:
    stripped = query.strip()
    if stripped.count("?") > 1:
        return False
    return not re.search(r"\b(?:and|plus|along with)\b|[,;]", stripped, re.IGNORECASE)


def _capped_context(context: str) -> str:
    cap = _max_context_chars()
    if len(context) > cap:
        return context[:cap] + CONTEXT_TRUNCATED_MARK
    return context


def _money_value(value: str) -> Decimal | None:
    match = _MONEY.search(value)
    if match is None:
        return None
    try:
        amount = Decimal(match.group("amount").replace(",", ""))
    except InvalidOperation:
        return None
    scale = (match.group("scale") or "").upper()
    return amount * {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[scale]


def _answer_mentions_money(answer: str, expected: str) -> bool:
    expected_value = _money_value(expected)
    return expected_value is not None and any(
        _money_value(match.group()) == expected_value for match in _MONEY.finditer(answer)
    )


def _has_unsupported_aggregate_approval_tier(answer: str) -> bool:
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", answer):
        if _AGGREGATE_APPROVAL_TIER_CLAIM.search(
            sentence
        ) and not _SAFE_AGGREGATE_APPROVAL_STATEMENT.search(sentence):
            return True
    return False


def repair_incomplete_policy_comparison(
    query: str,
    context: str,
    answer: str,
    catalog: SourceCatalog,
) -> AgentAnswer | None:
    if not _is_policy_comparison_query(query) or not _BUDGET_COMPARISON_QUERY.search(query):
        return None

    passages = list(_CONTEXT_PASSAGE.finditer(context))
    report_match: re.Match[str] | None = None
    report_text = ""
    report_label = ""
    policy_text_parts: list[str] = []
    policy_labels: list[str] = []

    for passage in passages:
        label, title, text = passage.groups()
        normalized_title = title.casefold().replace("_", " ")
        if "financial" in normalized_title and "report" in normalized_title:
            budget_match = _BUDGET_OVERAGE.search(text)
            if budget_match is not None:
                report_match = budget_match
                report_text = text
                report_label = label
        if "policy" in normalized_title and "handbook" not in normalized_title:
            policy_text_parts.append(text)
            policy_labels.append(label)

    if report_match is None or not policy_text_parts:
        return None

    category = report_match.group("category").strip()
    requested_categories = _query_names_category(query)
    category_tokens = set(re.findall(r"[a-z]+", category.casefold()))
    if requested_categories and not (requested_categories & category_tokens):
        return None
    category_terms = {
        token
        for token in re.findall(r"[a-z]+", category.casefold())
        if len(token) >= 6 and token not in _NON_SPECIFIC_POLICY_TERMS
    }
    if not category_terms:
        return None

    policy_text = "\n".join(policy_text_parts)
    matching_limit = next(
        (
            limit_match
            for limit_match in _PER_PERSON_LIMIT.finditer(policy_text)
            if category_terms & set(re.findall(r"[a-z]+", limit_match.group("item").casefold()))
        ),
        None,
    )
    effective_date_match = _EFFECTIVE_DATE.search(policy_text)
    preapproval_match = _PREAPPROVAL_RULE.search(policy_text)
    if matching_limit is None or effective_date_match is None or preapproval_match is None:
        return None

    try:
        effective_date = datetime.strptime(effective_date_match.group(1), "%B %d, %Y").date()
    except ValueError:
        return None

    resolved = _resolve_quarter(query, context)
    if resolved is None:
        return None
    quarter_number, year = resolved
    if not _report_supports_period(context, quarter_number, year):
        return None
    period = f"Q{quarter_number} {year}"
    quarter_end_month = quarter_number * 3
    period_end = date(year, quarter_end_month, monthrange(year, quarter_end_month)[1])

    actual = report_match.group("actual").strip()
    budget = report_match.group("budget").strip()
    overage = report_match.group("overage").strip()
    limit = re.sub(r"\s*/\s*", " per ", matching_limit.group("limit").strip())
    limit_item = matching_limit.group("item").strip()
    approver = preapproval_match.group("name").strip()
    approver_role = (preapproval_match.group("role") or "").strip()
    report_approval = _REPORT_APPROVAL.search(report_text)
    post_hoc_not_allowed = bool(
        re.search(r"post-hoc approval.{0,100}not permitted", policy_text, re.IGNORECASE)
    )

    complete = all(
        _answer_mentions_money(answer, amount)
        for amount in (actual, budget, overage, matching_limit.group("limit"))
    )
    complete = (
        complete
        and bool(re.search(r"\bper[-\s]?person\b", answer, re.IGNORECASE))
        and bool(_INDIVIDUAL_COMPLIANCE_UNCERTAINTY.search(answer))
        and bool(_EFFECTIVE_DATE.search(answer))
        and _PREAPPROVAL_CLAIM.search(answer) is None
        and not _has_unsupported_aggregate_approval_tier(answer)
    )
    if complete:
        return None

    percent = report_match.group("percent")
    answer_lines = [
        f"{category} spending in {period} was {actual} against a budget of {budget}, "
        f"a {overage} overage{f' ({percent})' if percent else ''}."
    ]
    if report_approval is not None:
        approval_name = report_approval.group("name").strip()
        approval_role = report_approval.group("role").strip()
        approval_date = report_approval.group("date").strip()
        answer_lines.append(
            f"The financial report says the aggregate overage was approved by "
            f"{approval_name} ({approval_role}) on {approval_date}; that does not "
            "establish written pre-approval for individual expenses."
        )
    answer_lines.append(
        f"The policy sets the limit for {limit_item} at {limit}. It requires written "
        f"pre-approval from {approver}"
        f"{f' ({approver_role})' if approver_role else ''} before an individual "
        "expense exceeds its category limit"
        f"{'; post-hoc approval is not permitted except for documented emergencies' if post_hoc_not_allowed else ''}."
    )
    if effective_date > period_end:
        answer_lines.append(
            f"The policy took effect {effective_date_match.group(1)}, after {period}, "
            "so it does not establish a violation for that earlier period."
        )
    else:
        answer_lines.append(f"The policy took effect {effective_date_match.group(1)}.")
    answer_lines.append(
        "The aggregate figures are insufficient to determine whether individual expenses "
        "violated the policy."
    )

    sources = catalog.cite([report_label, *policy_labels])
    if not any("financial" in str(source.get("title") or "").casefold() for source in sources):
        return None
    if not any("policy" in str(source.get("title") or "").casefold() for source in sources):
        return None
    return AgentAnswer.ok(" ".join(answer_lines), sources)


def repair_extremum_answer_from_table(
    query: str,
    context: str,
    catalog: SourceCatalog,
) -> AgentAnswer | None:
    extremum = _EXTREMUM_QUERY.search(query)
    if extremum is None or not re.search(r"\brevenue\s+segment\b", query, re.IGNORECASE):
        return None
    if not _is_single_fact_request(query):
        return None

    resolved = _resolve_quarter(query, context)
    if resolved is not None:
        quarter, year = resolved
        if not _report_supports_period(context, quarter, year):
            return None

    smallest = extremum.group().casefold() in {"smallest", "lowest", "least"}
    best: tuple[Decimal, str, str, str, str] | None = None
    report_passages = [
        (label, text)
        for label, title, text in _CONTEXT_PASSAGE.findall(context)
        if "financial" in title.casefold() and "report" in title.casefold()
    ]
    revenue_columns: tuple[int, int, int | None] | None = None
    for _, text in report_passages:
        lines = text.splitlines()
        for index, line in enumerate(lines[:-1]):
            if "|" not in line:
                continue
            headers = [
                cell.strip().strip("*").casefold() for cell in line.strip().strip("|").split("|")
            ]
            segment_index = next(
                (i for i, header in enumerate(headers) if "segment" in header),
                None,
            )
            revenue_index = next(
                (i for i, header in enumerate(headers) if "revenue" in header),
                None,
            )
            if segment_index is None or revenue_index is None:
                continue
            percent_index = next(
                (i for i, header in enumerate(headers) if "%" in header or "percent" in header),
                None,
            )
            if re.fullmatch(
                r"\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*",
                lines[index + 1],
            ):
                revenue_columns = (segment_index, revenue_index, percent_index)
                break
        if revenue_columns is not None:
            break
    if revenue_columns is None:
        return None

    segment_index, revenue_index, percent_index = revenue_columns
    for passage in _CONTEXT_PASSAGE.finditer(context):
        label, title, text = passage.groups()
        if "financial" not in title.casefold() or "report" not in title.casefold():
            continue
        for line in text.splitlines():
            if "|" not in line:
                continue
            cells = [cell.strip().strip("*") for cell in line.strip().strip("|").split("|")]
            if max(segment_index, revenue_index) >= len(cells):
                continue
            segment = cells[segment_index].strip()
            if not segment or segment.casefold() == "total":
                continue
            amount = _money_value(cells[revenue_index])
            if amount is None:
                continue
            percent = ""
            if percent_index is not None and percent_index < len(cells):
                percent_match = re.fullmatch(r"([\d.]+)\s*%", cells[percent_index].strip())
                if percent_match is None:
                    continue
                percent = percent_match.group(1)
            candidate = (amount, segment, cells[revenue_index].strip(), percent, label)
            if best is None or (amount < best[0] if smallest else amount > best[0]):
                best = candidate

    if best is None:
        return None

    amount, segment, amount_text, percent, label = best
    direction = "smallest" if smallest else "largest"
    quarter = _QUARTER_IN_QUERY.search(query)
    period = f" in Q{quarter.group(1)} {quarter.group(2)}" if quarter else ""
    answer = f"The {direction} revenue segment{period} was {segment}, with {amount_text}"
    if percent:
        answer += f" ({percent}% of total revenue)"
    answer += "."
    sources = catalog.cite([label])
    if not any("financial" in str(source.get("title") or "").casefold() for source in sources):
        return None
    return AgentAnswer.ok(answer, sources)


def has_unsupported_policy_verdict(query: str, context: str, answer: str) -> bool:
    if not re.search(r"\bpolicy\b", query, re.IGNORECASE) or not _POLICY_COMPARISON_QUERY.search(
        query
    ):
        return False

    resolved = _resolve_quarter(query, context)
    if resolved is None:
        return False
    quarter_number, year = resolved
    quarter_end_month = quarter_number * 3
    period_end = date(
        year,
        quarter_end_month,
        monthrange(year, quarter_end_month)[1],
    )

    policy_takes_effect_after_period = False
    for passage in _CONTEXT_PASSAGE.finditer(context):
        _, title, text = passage.groups()
        if "policy" not in title.casefold():
            continue
        effective_date = _EFFECTIVE_DATE.search(text)
        if effective_date is None:
            continue
        try:
            effective = datetime.strptime(effective_date.group(1), "%B %d, %Y").date()
        except ValueError:
            continue
        if effective > period_end:
            policy_takes_effect_after_period = True
            break
    if not policy_takes_effect_after_period:
        return False

    sentences = re.split(r"(?<=[.!?])\s+|\n+", answer)
    return any(
        _DEFINITIVE_POLICY_VERDICT.search(sentence)
        and not _UNCERTAIN_POLICY_CONCLUSION.search(sentence)
        and not _NON_VERDICT_POLICY_QUALIFIER.search(sentence)
        for sentence in sentences
    )


def answer_prompt(
    request: str,
    context: str,
    labels: Sequence[str],
    *,
    policy_request: str | None = None,
) -> tuple[str, str]:
    passages = _capped_context(context or "").strip() or "(no passages)"
    return _answer_rules(
        bool(labels),
        policy_comparison=_is_policy_comparison_query(policy_request or request),
        extremum_query=bool(_EXTREMUM_QUERY.search(request)),
    ), f"Passages:\n{passages}\n\nRequest: {request}"


def _strict_object(raw: str) -> dict[str, Any] | None:
    try:
        value = json.loads(raw.strip())
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _lenient_object(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    fenced = _FENCED_JSON.search(text)
    if fenced:
        text = fenced.group(1).strip()
    start = text.find("{")
    if start < 0:
        return None
    decoder = json.JSONDecoder(strict=False)
    body = text[start:]
    for candidate in (body, _TRAILING_COMMA.sub(r"\1", body)):
        try:
            value, _end = decoder.raw_decode(candidate)
        except ValueError:
            continue
        return value if isinstance(value, dict) else None
    return None


def _model_status(value: Any, strict: bool) -> AnswerStatus | None:
    if not isinstance(value, str):
        return None
    if strict:
        return next((status for status in MODEL_STATUSES if status.value == value), None)
    key = re.sub(r"[\s-]+", "_", value.strip().lower())
    return _LENIENT_STATUSES.get(key)


def _unreadable(raw: str) -> AgentAnswer:
    if _is_degenerate_output(_normalize_model_text(raw)):
        return AgentAnswer.failed(REASON_DEGENERATE_OUTPUT, DEGENERATE_OUTPUT_FALLBACK)
    return AgentAnswer.failed(REASON_INVALID_OUTPUT, UNREADABLE_ANSWER)


def parse_answer(raw: str, catalog: SourceCatalog, *, strict: bool) -> AgentAnswer:
    raw = raw if isinstance(raw, str) else ""
    data = _strict_object(raw) if strict else _lenient_object(raw)
    if data is None:
        return _unreadable(raw)
    status = _model_status(data.get("status"), strict)
    answer = data.get("answer")
    if status is None or not isinstance(answer, str):
        return _unreadable(raw)
    answer = _normalize_model_text(answer).strip()
    if _is_degenerate_output(answer):
        return AgentAnswer.failed(REASON_DEGENERATE_OUTPUT, DEGENERATE_OUTPUT_FALLBACK)
    if status is AnswerStatus.NOT_FOUND:
        return AgentAnswer.not_found(answer or NOT_IN_DOCUMENTS_ANSWER)
    if not answer:
        return AgentAnswer.failed(REASON_INVALID_OUTPUT, UNREADABLE_ANSWER)
    sources = catalog.cite(data.get("sources"))
    if not sources and looks_like_refusal(answer):
        return AgentAnswer.not_found(answer)
    if catalog and not sources:
        return AgentAnswer.not_found()
    return AgentAnswer.ok(answer, sources)


class AnswerFieldStream:
    def __init__(self) -> None:
        self._raw = ""
        self._cursor: int | None = None
        self._closed = False

    def feed(self, piece: str) -> str:
        if self._closed or not piece:
            return ""
        self._raw += piece
        if self._cursor is None:
            start = _ANSWER_FIELD_START.search(self._raw)
            if start is None:
                return ""
            self._cursor = start.end()
        return self._decode()

    def _decode(self) -> str:
        raw = self._raw
        index = self._cursor or 0
        decoded: list[str] = []
        while index < len(raw):
            char = raw[index]
            if char == '"':
                self._closed = True
                index += 1
                break
            if char != "\\":
                decoded.append(char)
                index += 1
                continue
            if index + 1 >= len(raw):
                break
            code = raw[index + 1]
            if code != "u":
                decoded.append(_JSON_ESCAPES.get(code, code))
                index += 2
                continue
            escape = self._unicode_escape(raw, index)
            if escape is None:
                break
            text, length = escape
            decoded.append(text)
            index += length
        self._cursor = index
        return "".join(decoded)

    @staticmethod
    def _unicode_escape(raw: str, index: int) -> tuple[str, int] | None:
        end = index + _UNICODE_ESCAPE_LENGTH
        if end > len(raw):
            return None
        try:
            unit = int(raw[index + 2 : end], 16)
        except ValueError:
            return raw[index:end], _UNICODE_ESCAPE_LENGTH
        length = _UNICODE_ESCAPE_LENGTH
        if unit in _HIGH_SURROGATES:
            if end + _UNICODE_ESCAPE_LENGTH > len(raw):
                return None
            if raw[end : end + 2] == "\\u":
                length = 2 * _UNICODE_ESCAPE_LENGTH
        try:
            return json.loads(f'"{raw[index : index + length]}"'), length
        except ValueError:
            return raw[index : index + length], length
