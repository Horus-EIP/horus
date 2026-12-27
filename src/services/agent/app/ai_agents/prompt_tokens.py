from __future__ import annotations

import logging
import os
from enum import Enum

logger = logging.getLogger(__name__)

DEFAULT_PROMPT_TOKEN_BUDGET = 4096
CONSERVATIVE_CHARS_PER_TOKEN = 3


class TokenSource(str, Enum):
    USAGE = "usage"
    TOKENIZER = "tokenizer"
    ESTIMATE = "estimate"


def estimate_tokens(text: str) -> int:
    return -(-len(text) // CONSERVATIVE_CHARS_PER_TOKEN)


def prompt_token_budget() -> int:
    raw = os.getenv("AGENT_PROMPT_TOKEN_BUDGET", "").strip()
    try:
        budget = int(raw)
    except ValueError:
        return DEFAULT_PROMPT_TOKEN_BUDGET
    return budget if budget > 0 else DEFAULT_PROMPT_TOKEN_BUDGET


def cached_prompt_tokens(response: dict, prompt_tokens: int | None) -> int | None:
    usage = response.get("usage")
    details = usage.get("prompt_tokens_details") if isinstance(usage, dict) else None
    cached = details.get("cached_tokens") if isinstance(details, dict) else None
    if cached is None:
        timings = response.get("timings")
        cached = timings.get("cache_n") if isinstance(timings, dict) else None
    if (
        not isinstance(prompt_tokens, int)
        or isinstance(prompt_tokens, bool)
        or not isinstance(cached, int)
        or isinstance(cached, bool)
        or not 0 <= cached <= prompt_tokens
    ):
        return None
    return cached


def record_prompt_tokens(
    call: str, tokens: int, source: TokenSource, cached_tokens: int | None = None
) -> bool:
    budget = prompt_token_budget()
    over_budget = tokens > budget
    try:
        from core.metrics import llm_prompt_tokens, llm_prompts_over_budget_total
    except ImportError:
        pass
    else:
        llm_prompt_tokens.labels(call=call, source=source.value).observe(max(0, tokens))
        if over_budget:
            llm_prompts_over_budget_total.labels(call=call).inc()
    logger.info(
        "LLM prompt tokens: call=%s prompt_tokens=%d source=%s budget=%d",
        call,
        tokens,
        source.value,
        budget,
    )
    logger.info(
        "HORUS_PROMPT_CACHE call=%s source=%s prompt_tokens=%d cached_tokens=%s",
        call,
        source.value,
        tokens,
        cached_tokens if cached_tokens is not None else "unknown",
    )
    if over_budget:
        logger.warning(
            "LLM prompt over its token budget: call=%s prompt_tokens=%d budget=%d",
            call,
            tokens,
            budget,
        )
    return over_budget
