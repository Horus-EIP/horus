"""
rag_pipeline.py
---------------
This module defines the RAGPipeline class, which integrates knowledge retrieval and decision-making into a single pipeline.
It is designed for use by a MAS Orchestrator to process tasks.

The pipeline now supports an optional ReAct reasoning mode that enables
multi-step THOUGHT → ACTION → OBSERVATION loops for complex queries.
"""

import logging
import os
import threading
from itertools import zip_longest
from typing import Any

from ai_agents.answer_contract import (
    REASON_RETRIEVAL_ERROR,
    REASON_UNSUPPORTED_POLICY_CONCLUSION,
    UNSUPPORTED_POLICY_CONCLUSION_ANSWER,
    AgentAnswer,
    AnswerFieldStream,
    AnswerStatus,
    SourceCatalog,
    answer_prompt,
    answer_response_format,
    has_unsupported_policy_verdict,
    parse_answer,
    repair_extremum_answer_from_table,
    repair_incomplete_policy_comparison,
)
from ai_agents.calculator_tool import CalculatorTool
from ai_agents.decision_making_agent import DecisionMakingAgent, _max_context_chars
from ai_agents.file_parser_tool import FileParserTool
from ai_agents.generation_stop import GenerationTimedOut, current_generation_stop
from ai_agents.knowledge_retrieval_agent import KnowledgeRetrievalAgent
from ai_agents.knowledge_store_client import EMBEDDINGS_UNAVAILABLE_CODE
from ai_agents.step_emitter import emit_step
from ai_agents.summarizer_tool import SummarizerTool
from ai_agents.tool_registry import ToolRegistry

logger = logging.getLogger(__name__)

from ai_agents.data_extractor_tool import DataExtractorTool  # noqa: E402
from ai_agents.payment_analyzer_tool import PaymentAnalyzerTool  # noqa: E402

# Cap the embedding/retrieval query. BGE-base truncates at 512 tokens (~2k
# chars), so anything longer is silently dropped by the embedder anyway — and a
# long chain transcript embeds mostly front-matter, not the actual task.
_RETRIEVAL_QUERY_CHAR_CAP = 2000

_ONE_PASSAGE_CHARS = 1100
_OTHER_PASSAGES_HEADER = "--- Other Knowledge Store Passages ---"

# Wall-clock budget for a single decide() call. This, not TASK_TIMEOUT, is what
# actually bounds a chat answer. The old flat 120s default was a GPU number: a
# CPU-only worker cannot finish a 4B generation anywhere near it.
# REACT_TIMEOUT_SECONDS still overrides both.
_REACT_TIMEOUT_GPU_DEFAULT = 120.0
_REACT_TIMEOUT_CPU_DEFAULT = 900.0


def _react_timeout(device: object) -> float:
    """Seconds to allow one decide() call, defaulting by device."""
    raw = os.getenv("REACT_TIMEOUT_SECONDS", "").strip()
    if raw:
        try:
            return float(raw)
        except ValueError:
            logger.warning("Ignoring non-numeric REACT_TIMEOUT_SECONDS=%r", raw)
    on_cpu = str(device or "").lower().startswith("cpu")
    return _REACT_TIMEOUT_CPU_DEFAULT if on_cpu else _REACT_TIMEOUT_GPU_DEFAULT


RETRIEVAL_FAILED_MESSAGE = (
    "The knowledge store could not be searched right now. Please try again in a moment."
)
MODEL_UNAVAILABLE_MESSAGE = (
    "The language model is not available right now, so the knowledge store could not be "
    "searched. Please try again in a moment."
)


def _retrieval_failure_message(data: object) -> str:
    """The text the user sees. The raw error stays in the log."""
    if isinstance(data, dict) and data.get("error_code") == EMBEDDINGS_UNAVAILABLE_CODE:
        return MODEL_UNAVAILABLE_MESSAGE
    return RETRIEVAL_FAILED_MESSAGE


def _retrieval_error(data: object) -> str | None:
    if not isinstance(data, dict) or data.get("passages"):
        return None
    error = data.get("error")
    return str(error) if error else None


def _passages_of(data: object) -> list:
    passages = data.get("passages") if isinstance(data, dict) else None
    return passages if isinstance(passages, list) else []


def _merge_passages(results: list[dict[str, Any]]) -> list:
    if len(results) == 1:
        return _passages_of(results[0])

    merged = []
    seen = set()
    for row in zip_longest(*(_passages_of(result) for result in results)):
        for passage in row:
            if not isinstance(passage, dict):
                continue
            chunk_id = passage.get("chunk_id")
            if chunk_id and chunk_id in seen:
                continue
            if chunk_id:
                seen.add(chunk_id)
            merged.append(passage)
    return merged


class RAGPipeline:
    """
    Integrates knowledge retrieval and decision-making into a single pipeline.

    When ``use_react=True`` (or when the incoming task includes
    ``"mode": "react"``), the pipeline delegates to the ``ReactAgent``
    for multi-step reasoning.  Otherwise the original single-shot
    retrieve-then-decide flow is used.
    """

    def __init__(
        self,
        retrieval_agent: KnowledgeRetrievalAgent,
        decision_agent: DecisionMakingAgent,
        tool_registry: ToolRegistry | None = None,
        *,
        use_react: bool = False,
    ):
        """
        Args:
            retrieval_agent: An instance of KnowledgeRetrievalAgent.
            decision_agent: An instance of DecisionMakingAgent.
            tool_registry: Optional pre-configured ToolRegistry.
            use_react: If True, default to ReAct mode for all queries.
        """
        self.retrieval_agent = retrieval_agent
        self.decision_agent = decision_agent
        self.tool_registry = tool_registry or self._build_default_registry()
        self.use_react = use_react

        # Lazy-initialised ReactAgent (avoids circular imports at module level)
        self._react_agent = None

    # ------------------------------------------------------------------
    # ReactAgent accessor (lazy init)
    # ------------------------------------------------------------------

    @property
    def react_agent(self):
        """Return (and lazily create) the ReactAgent instance."""
        if self._react_agent is None:
            from ai_agents.react_agent import ReactAgent

            self._react_agent = ReactAgent(
                decision_agent=self.decision_agent,
                retrieval_agent=self.retrieval_agent,
                tool_registry=self.tool_registry,
            )
        return self._react_agent

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate_response(
        self,
        query: str,
        retrieval_query: str | None = None,
        attached_context: str | None = None,
        attached_files: list[dict[str, Any]] | None = None,
        original_demand: str | None = None,
    ) -> AgentAnswer:
        """
        Generate a response by retrieving and processing data (async).

        Args:
            query: The user query string (fed to the LLM in full).
            retrieval_query: Optional focused query used ONLY for knowledge
                retrieval. Defaults to ``query``. Lets a multi-agent chain pass
                the bare assigned task for embedding while the LLM still sees the
                full transcript for grounding.
            original_demand: Optional additional search query for a chain step.

        Returns:
            The agent answer: status, answer text, cited sources and reason.
        """
        import asyncio

        timeout = _react_timeout(getattr(self.decision_agent, "device", None))

        from ai_agents.response_cache import current_corpus_version, get_cached, set_cached

        corpus_version = await current_corpus_version()
        rqueries = [(retrieval_query or query)[:_RETRIEVAL_QUERY_CHAR_CAP]]
        if original_demand and original_demand.strip():
            original_query = original_demand.strip()[:_RETRIEVAL_QUERY_CHAR_CAP]
            if original_query != rqueries[0].strip():
                rqueries.append(original_query)
        catalog = SourceCatalog()
        retrieved_count = None
        if attached_context:
            attached = attached_files or []
            catalog.add_attached_files(attached)
            others = await self._passages_beside_attachments(
                rqueries, attached_context, attached, catalog
            )
            emit_step(
                "retrieval.results",
                "Using the attached files",
                (
                    "Answering from the files attached to this task, followed by the "
                    "knowledge-store passages from other documents."
                    if others
                    else "Answering from the files attached to this task."
                ),
                source="attached_files",
                chunk_count=len(attached),
                chunks=[f.get("filename") for f in attached if f.get("filename")],
            )
            context_text = f"{attached_context}\n{others}" if others else attached_context
        else:
            results = await self._fetch_queries(rqueries)
            for result in results:
                error = _retrieval_error(result)
                if error:
                    logger.warning("Retrieval failed, so the request is not answered: %s", error)
                    return AgentAnswer.failed(
                        REASON_RETRIEVAL_ERROR,
                        _retrieval_failure_message(result),
                    )
            passages = _merge_passages(results)
            retrieved_count = len(passages)
            if passages and any(
                result.get("data") and not _passages_of(result) for result in results
            ):
                logger.warning("Ignoring unstructured retrieval context alongside sourced passages")
            context_text = (
                catalog.format_passages(passages, _max_context_chars())
                if passages
                else next((result["data"] for result in results if result.get("data")), "")
            )

        if logger.isEnabledFor(logging.DEBUG):
            records = catalog.cite(catalog.labels)
            logger.debug(
                "RAG context prepared: chars=%d retrieved=%s included=%d sources=%s",
                len(context_text),
                retrieved_count,
                len(catalog),
                [(record["doc_id"], record["chunk_id"]) for record in records],
            )

        # Phase 3: exact-match response cache. Keyed on (query + retrieved
        # context + generation params), so a hit is safe across users and
        # document versions — different retrieval yields a different key — and
        # skips the costly model generation. No-op unless AGENT_RESPONSE_CACHE.
        cached = await get_cached(query, context_text, corpus_version)
        if cached is not None:
            emit_step(
                "cache.hit",
                "Answer served from cache",
                "An identical query over identical retrieved content was already "
                "answered; skipped model generation.",
                source="response_cache",
            )
            return cached

        stop = threading.Event()
        stop_binding = current_generation_stop.set(stop)
        try:
            answer = await asyncio.wait_for(
                asyncio.to_thread(self._answer, query, context_text, catalog, original_demand),
                timeout=timeout,
            )
        except TimeoutError:
            stop.set()
            logger.warning(
                "Single-shot LLM inference timed out after %.0fs; generation asked to stop. Query: %r",
                timeout,
                query[:120],
            )
            raise GenerationTimedOut(timeout) from None
        finally:
            current_generation_stop.reset(stop_binding)

        await set_cached(query, context_text, corpus_version, answer)
        return answer

    def _answer(
        self,
        query: str,
        context: str,
        catalog: SourceCatalog,
        policy_request: str | None = None,
    ) -> AgentAnswer:
        policy_scope = policy_request or query
        system_content, user_content = answer_prompt(
            query,
            context,
            catalog.labels,
            policy_request=policy_scope,
        )
        raw = self.decision_agent.complete(
            query,
            user_content,
            system_content,
            response_format=answer_response_format(catalog.labels),
            stream_view=AnswerFieldStream(),
        )
        strict = bool(getattr(self.decision_agent, "constrains_output", False))
        answer = parse_answer(raw, catalog, strict=strict)
        if answer.status is AnswerStatus.OK:
            extremum_answer = repair_extremum_answer_from_table(policy_scope, context, catalog)
            if extremum_answer is not None:
                logger.warning(
                    "Replacing an extremum answer with the result computed from the retrieved "
                    "table."
                )
                return extremum_answer
            repaired = repair_incomplete_policy_comparison(
                policy_scope, context, answer.answer, catalog
            )
            if repaired is not None:
                logger.warning(
                    "The model's policy comparison omitted or conflated verified facts; "
                    "using an extractive answer from the retrieved evidence."
                )
                return repaired
        if answer.status is AnswerStatus.OK and has_unsupported_policy_verdict(
            policy_scope, context, answer.answer
        ):
            logger.warning(
                "The model's policy conclusion was rejected because the cited policy "
                "takes effect after the period being assessed."
            )
            return AgentAnswer.failed(
                REASON_UNSUPPORTED_POLICY_CONCLUSION,
                UNSUPPORTED_POLICY_CONCLUSION_ANSWER,
            )
        if answer.status is AnswerStatus.FAILED:
            logger.warning(
                "The model's answer was rejected (%s). Raw output preview: %r",
                answer.reason,
                str(raw or "")[:400],
            )
        return answer

    async def _fetch_queries(self, queries: list[str]) -> list[dict[str, Any]]:
        return [await self.retrieval_agent.fetch(query) for query in queries]

    async def _passages_beside_attachments(
        self,
        queries: list[str],
        attached_context: str,
        attached_files: list[dict[str, Any]],
        catalog: SourceCatalog,
    ) -> str:
        room = _max_context_chars() - len(attached_context)
        if room < _ONE_PASSAGE_CHARS:
            return ""
        try:
            results = await self._fetch_queries(queries)
        except Exception as exc:
            logger.warning("Retrieval beside the attached files failed: %s", exc)
            return ""
        for result in results:
            error = _retrieval_error(result)
            if error:
                logger.warning("Retrieval beside the attached files failed: %s", error)
                return ""
        passages = _merge_passages(results)
        attached_ids = {str(f["doc_id"]) for f in attached_files if f.get("doc_id")}
        attached_names = {f["filename"] for f in attached_files if f.get("filename")}
        others = [
            passage
            for passage in passages or []
            if isinstance(passage, dict)
            and passage.get("doc_id") not in attached_ids
            and passage.get("title") not in attached_names
        ]
        if not others:
            return ""
        budget = room - len(_OTHER_PASSAGES_HEADER) - 2
        return f"{_OTHER_PASSAGES_HEADER}\n{catalog.format_passages(others, budget)}"

    async def generate_response_react(self, query: str) -> dict[str, Any]:
        """
        Generate a response using the ReAct multi-step reasoning loop.

        Args:
            query: The user query string.

        Returns:
            Dict with keys ``answer``, ``sources``, ``history``.
        """
        return await self.react_agent.run(query)

    async def process_task(self, task: dict[str, Any]) -> dict[str, Any]:
        """
        Process a task from the MAS Orchestrator (async).

        Args:
            task: A dict with at least 'task_id' and 'query'.

        Returns:
            A dict containing the task_id, response, and status.
        """
        operation = (task.get("operation") or "").lower().strip()

        # Check if tool-based operation is requested
        if operation and self.tool_registry.has(operation):
            # Tools are CPU-bound, run in thread pool
            import asyncio

            emit_step(
                "tool.invoke",
                f"Running tool: {operation}",
                f"Dispatching to the '{operation}' tool in the registry.",
                tool=operation,
            )
            response_text = await asyncio.to_thread(self.tool_registry.run, operation, task)
            return {
                "task_id": task.get("task_id"),
                "response": response_text,
                "status": "completed",
            }

        query = task.get("query", "")

        # Determine whether to use ReAct mode
        task_mode = (task.get("mode") or "").lower().strip()
        should_react = self.use_react or task_mode == "react"

        if should_react:
            logger.info(f"Using ReAct reasoning for query: {query!r}")
            emit_step(
                "reasoning.start",
                "Starting ReAct multi-step reasoning",
                "Switching to the THOUGHT → ACTION → OBSERVATION loop.",
                mode="react",
            )
            result = await self.generate_response_react(query)
            return {
                "task_id": task.get("task_id"),
                "response": result["answer"],
                "sources": result.get("sources", []),
                "reasoning_history": result.get("history"),
                "status": "completed",
            }

        # Default single-shot mode
        retrieval_query = task.get("retrieval_query")
        original_demand = task.get("original_demand") if retrieval_query else None

        attached_context = task.get("attached_context")
        if attached_context:
            demand = task.get("demand") or query
            answer = await self.generate_response(
                demand,
                retrieval_query=retrieval_query or demand,
                attached_context=attached_context,
                attached_files=task.get("files") or [],
                original_demand=original_demand,
            )
        else:
            answer = await self.generate_response(
                query, retrieval_query=retrieval_query or query, original_demand=original_demand
            )
        return {
            "task_id": task.get("task_id"),
            "response": answer.answer,
            "status": "completed",
            "agent_answer": answer.as_dict(),
        }

    def _build_default_registry(self) -> ToolRegistry:
        registry = ToolRegistry()
        registry.register(CalculatorTool(), aliases=["calc", "calculator"])
        registry.register(
            FileParserTool(),
            aliases=["parse", "file_parse", "file"],
        )
        registry.register(SummarizerTool(), aliases=["summary", "summarize_text"])
        registry.register(
            DataExtractorTool(), aliases=["data_extractor", "extract_data", "data", "extract"]
        )
        registry.register(
            PaymentAnalyzerTool(),
            aliases=[
                "payment_analysis",
                "analyze_payments",
                "payment_analyzer",
                "payment",
                "analyze",
            ],
        )
        return registry
