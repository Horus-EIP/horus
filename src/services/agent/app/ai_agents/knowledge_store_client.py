"""Async HTTP client for the Knowledge Store service.

Wraps retrieval, ingestion, and metadata calls with timeouts, bounded retries,
and Prometheus metrics. See ``docs/architecture.md``.
"""

import asyncio
import logging
import re
import time
from typing import Any
from urllib.parse import quote

import httpx
from opentelemetry import trace

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

# Filename-like tokens the agent can resolve to full store text (not only semantic search).
_FILENAME_EXT_RE = re.compile(
    r"\b[\w\-. ]+\.(?:txt|pdf|docx|md|csv)\b",
    re.IGNORECASE,
)


def extract_probable_filename_from_query(query: str) -> str | None:
    """
    If the user message names a file (quoted path, ``file foo.txt``, or bare ``name.ext``),
    return that name for knowledge-store resolution.
    """
    if not (query or "").strip():
        return None
    text = query.strip()
    m = re.search(
        r'["\']([^"\']+\.(?:txt|pdf|docx|md|csv))["\']',
        text,
        re.IGNORECASE,
    )
    if m:
        return m.group(1).strip()
    m = re.search(
        r'\bfile\s+["\']?([\w\-. ]+\.(?:txt|pdf|docx|md|csv))["\']?',
        text,
        re.IGNORECASE,
    )
    if m:
        return m.group(1).strip()
    matches = _FILENAME_EXT_RE.findall(text)
    if matches:
        return matches[-1].strip()
    return None


def _first_row(value: Any) -> list[Any]:
    if isinstance(value, list) and value and isinstance(value[0], list):
        return value[0]
    return []


def passages_from_query_result(result: dict[str, Any]) -> list[dict[str, Any]]:
    ids = _first_row(result.get("ids"))
    metadatas = _first_row(result.get("metadatas"))
    distances = _first_row(result.get("distances"))
    passages: list[dict[str, Any]] = []
    for index, text in enumerate(_first_row(result.get("documents"))):
        metadata = metadatas[index] if index < len(metadatas) else None
        metadata = dict(metadata) if isinstance(metadata, dict) else {}
        chunk_id = str(ids[index]) if index < len(ids) else ""
        passages.append(
            {
                "chunk_id": chunk_id,
                "doc_id": str(metadata.get("doc_id") or chunk_id),
                "title": metadata.get("title") or "",
                "chunk_index": metadata.get("chunk_index"),
                "page": metadata.get("page"),
                "distance": distances[index] if index < len(distances) else None,
                "text": text if isinstance(text, str) else str(text or ""),
                "metadata": metadata,
            }
        )
    return passages


def _source_line(passage: dict[str, Any]) -> str:
    title = passage.get("title") or ""
    page = passage.get("page")
    return f"{title}, page {page}" if title and page is not None else title


def format_passage(passage: dict[str, Any], label: str | None = None) -> str:
    text = passage.get("text") or ""
    source_line = _source_line(passage)
    if label:
        header = f"[{label}] {source_line}" if source_line else f"[{label}]"
        return f"{header}\n{text}"
    if not source_line:
        return text
    return f"[Source: {source_line}]\n{text}"


def passages_from_resolved_documents(payload: dict[str, Any]) -> list[dict[str, Any]]:
    documents = payload.get("documents")
    if isinstance(documents, list):
        return [
            {
                "chunk_id": None,
                "doc_id": str(document.get("doc_id") or ""),
                "title": document.get("title") or "",
                "page": None,
                "text": document.get("text") or "",
            }
            for document in documents
            if isinstance(document, dict) and (document.get("text") or "").strip()
        ]
    doc_ids = payload.get("doc_ids") or []
    titles = payload.get("matched_titles") or []
    if len(doc_ids) != 1:
        return []
    return [
        {
            "chunk_id": None,
            "doc_id": str(doc_ids[0]),
            "title": titles[0] if titles else "",
            "page": None,
            "text": (payload.get("text") or "").strip(),
        }
    ]


EMBEDDINGS_UNAVAILABLE_CODE = "embeddings_unavailable"


def _embeddings_unavailable(error: BaseException | None) -> bool:
    """True when the knowledge store said its embeddings (model) server is down."""
    if not isinstance(error, httpx.HTTPStatusError) or error.response.status_code != 503:
        return False
    try:
        body = error.response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and body.get("error") == EMBEDDINGS_UNAVAILABLE_CODE


def format_passages(passages: list[dict[str, Any]]) -> str:
    return "\n\n".join(format_passage(passage) for passage in passages)


# Import metrics if available (avoid circular imports)
try:
    from core.metrics import (
        knowledge_store_request_duration,
        knowledge_store_requests_total,
    )

    _METRICS_AVAILABLE = True
except ImportError:
    _METRICS_AVAILABLE = False

from config.settings import (  # noqa: E402
    KNOWLEDGE_STORE_API_PREFIX,
    KNOWLEDGE_STORE_MAX_RETRIES,
    KNOWLEDGE_STORE_N_RESULTS,
    KNOWLEDGE_STORE_RETRY_DELAY,
    KNOWLEDGE_STORE_TIMEOUT,
    KNOWLEDGE_STORE_URL,
)


class KnowledgeStoreClient:
    """
    Client for querying the knowledge-store HTTP API.
    Provides timeout, retry logic, and error handling.
    """

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        retry_delay: float | None = None,
        api_prefix: str | None = None,
    ):
        """
        Initialize the knowledge store client.

        Args:
            base_url: Base URL of the knowledge-store API. Defaults to KNOWLEDGE_STORE_URL from settings.
            timeout: Request timeout in seconds. Defaults to KNOWLEDGE_STORE_TIMEOUT from settings.
            max_retries: Maximum number of retry attempts. Defaults to KNOWLEDGE_STORE_MAX_RETRIES from settings.
            retry_delay: Initial delay between retries in seconds. Defaults to KNOWLEDGE_STORE_RETRY_DELAY from settings.
            api_prefix: Path prefix before store routes (e.g. /api/knowledge-store). Empty when calling the container directly on :8080.
        """
        self.base_url = base_url or KNOWLEDGE_STORE_URL
        self.timeout = timeout if timeout is not None else KNOWLEDGE_STORE_TIMEOUT
        self.max_retries = max_retries if max_retries is not None else KNOWLEDGE_STORE_MAX_RETRIES
        self.retry_delay = retry_delay if retry_delay is not None else KNOWLEDGE_STORE_RETRY_DELAY
        # Remove trailing slash if present
        if self.base_url.endswith("/"):
            self.base_url = self.base_url.rstrip("/")
        raw_prefix = (
            ((api_prefix if api_prefix is not None else KNOWLEDGE_STORE_API_PREFIX) or "")
            .strip()
            .rstrip("/")
        )
        if raw_prefix and not raw_prefix.startswith("/"):
            raw_prefix = f"/{raw_prefix}"
        self._api_prefix = raw_prefix

        logger.info(
            f"Initialized KnowledgeStoreClient: base_url={self.base_url}, api_prefix={self._api_prefix!r}, "
            f"timeout={self.timeout}s, max_retries={self.max_retries}, retry_delay={self.retry_delay}s"
        )

    def _api_root(self) -> str:
        """Base URL including optional gateway prefix (no trailing slash)."""
        if not self._api_prefix:
            return self.base_url
        return f"{self.base_url}{self._api_prefix}"

    @tracer.start_as_current_span("knowledge_store_query")
    async def query(self, query: str, n_results: int | None = None) -> dict[str, Any]:
        """
        Query the knowledge store with a query string (async).

        Args:
            query: The search query string.
            n_results: Max chunks to retrieve. Defaults to KNOWLEDGE_STORE_N_RESULTS (env, default 8).

        Returns:
            A dictionary with the query results. On error, returns a dict with
            'query' and 'data' fields, where 'data' contains an error message
            or empty string.
        """
        limit = n_results if n_results is not None else KNOWLEDGE_STORE_N_RESULTS
        url = f"{self._api_root()}/"
        params = {"query": query, "n_results": limit}

        logger.debug(f"Querying knowledge store: query='{query}', n_results={limit}")

        start_time = time.time()
        last_exception = None
        delay = self.retry_delay

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.max_retries):
                try:
                    response = await client.get(url, params=params)
                    response.raise_for_status()
                    result = response.json()

                    # Extract documents from the response
                    # The API returns: {"documents": [[...]], ...}
                    documents = result.get("documents", [[]])
                    # Record successful request
                    duration = time.time() - start_time
                    if _METRICS_AVAILABLE:
                        knowledge_store_request_duration.observe(duration)
                        knowledge_store_requests_total.labels(status="success").inc()

                    if documents and documents[0]:
                        passages = passages_from_query_result(result)
                        logger.debug(
                            f"Successfully retrieved {len(passages)} passage(s) for query: {query} "
                            f"(duration: {duration:.3f}s)"
                        )
                        return {
                            "query": query,
                            "data": format_passages(passages),
                            "passages": passages,
                        }
                    else:
                        # No results found
                        logger.debug(
                            f"No documents found for query: {query} (duration: {duration:.3f}s)"
                        )
                        return {
                            "query": query,
                            "data": "",
                        }

                except httpx.TimeoutException as e:
                    last_exception = e
                    logger.warning(
                        f"Timeout querying knowledge store (attempt {attempt + 1}/{self.max_retries}): {e}",
                        extra={
                            "query": query,
                            "attempt": attempt + 1,
                            "max_retries": self.max_retries,
                        },
                    )
                except httpx.HTTPStatusError as e:
                    # For 404 (no results) or 400 (bad request), don't retry
                    if e.response.status_code in (400, 404):
                        if e.response.status_code == 404:
                            logger.debug(f"No results found for query: {query}")
                            return {"query": query, "data": ""}
                        else:
                            # Try to parse JSON error response
                            try:
                                error_detail = e.response.json().get("error", e.response.text)
                            except Exception:
                                error_detail = e.response.text
                            logger.error(
                                f"Bad request to knowledge store: {error_detail}",
                                extra={"query": query, "status_code": 400},
                            )
                            return {
                                "query": query,
                                "data": f"Error: Invalid request - {error_detail}",
                                "error": f"Invalid request - {error_detail}",
                            }
                    last_exception = e
                    logger.warning(
                        f"HTTP error {e.response.status_code} querying knowledge store "
                        f"(attempt {attempt + 1}/{self.max_retries}): {e}",
                        extra={
                            "query": query,
                            "status_code": e.response.status_code,
                            "attempt": attempt + 1,
                            "max_retries": self.max_retries,
                        },
                    )
                except httpx.RequestError as e:
                    last_exception = e
                    logger.warning(
                        f"Request error querying knowledge store (attempt {attempt + 1}/{self.max_retries}): {e}",
                        extra={
                            "query": query,
                            "attempt": attempt + 1,
                            "max_retries": self.max_retries,
                        },
                    )
                except Exception as e:
                    last_exception = e
                    logger.error(
                        f"Unexpected error querying knowledge store (attempt {attempt + 1}/{self.max_retries}): {e}",
                        extra={
                            "query": query,
                            "attempt": attempt + 1,
                            "max_retries": self.max_retries,
                        },
                        exc_info=True,
                    )

                # Wait before retrying (exponential backoff)
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(delay)
                    delay = min(delay * 2, 10.0)  # Cap delay at 10 seconds

        # All retries failed - return error message
        error_msg = f"Failed to query knowledge store after {self.max_retries} attempts"
        if last_exception:
            error_msg += f": {str(last_exception)}"

        # Record failed request
        duration = time.time() - start_time
        if _METRICS_AVAILABLE:
            knowledge_store_request_duration.observe(duration)
            if isinstance(last_exception, httpx.TimeoutException):
                knowledge_store_requests_total.labels(status="timeout").inc()
            else:
                knowledge_store_requests_total.labels(status="error").inc()

        logger.error(
            f"{error_msg} (duration: {duration:.3f}s)",
            extra={"query": query, "max_retries": self.max_retries},
            exc_info=last_exception,
        )

        failed = {
            "query": query,
            "data": f"Error: {error_msg}",
            "error": error_msg,
        }
        if _embeddings_unavailable(last_exception):
            failed["error_code"] = EMBEDDINGS_UNAVAILABLE_CODE
        return failed

    async def fetch_document_inventory(self, content_preview_chars: int = 400) -> dict[str, Any]:
        """
        List documents via GET /file (titles and short text previews).

        Used when semantic search returns nothing or for broad \"what is stored\" questions.
        """
        url = f"{self._api_root()}/file"
        logger.debug("Fetching knowledge store document inventory from %s", url)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.max_retries):
                try:
                    response = await client.get(url)
                    response.raise_for_status()
                    payload = response.json()
                    docs = payload.get("documents") or []
                    if not docs:
                        return {"query": "__inventory__", "data": ""}

                    lines: list[str] = []
                    for d in docs:
                        title = d.get("title") or "Untitled"
                        doc_id = d.get("id", "")
                        date = d.get("date", "")
                        category = d.get("category") or "general"
                        summary = (d.get("summary") or "").strip()
                        excerpt = (d.get("excerpt") or "").strip()
                        legacy = (d.get("content") or "").strip()
                        snippet = summary or excerpt or legacy
                        if len(snippet) > content_preview_chars:
                            snippet = snippet[:content_preview_chars].rstrip() + "..."
                        lines.append(
                            f"- {title} (id={doc_id}, category={category}, date={date})\n"
                            f"  Summary: {snippet}"
                        )
                    return {
                        "query": "__inventory__",
                        "data": "\n".join(lines),
                    }
                except httpx.HTTPStatusError as e:
                    logger.warning(
                        "Inventory GET failed: %s %s (attempt %s/%s)",
                        e.response.status_code,
                        url,
                        attempt + 1,
                        self.max_retries,
                    )
                except (httpx.TimeoutException, httpx.RequestError, Exception) as e:
                    logger.warning(
                        "Inventory request error: %s (attempt %s/%s)",
                        e,
                        attempt + 1,
                        self.max_retries,
                    )
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay)

        return {"query": "__inventory__", "data": ""}

    async def resolve_by_filename(self, name: str) -> dict[str, Any]:
        """
        Resolve a stored document by filename or basename (GET /file/resolve).

        Returns the same shape as ``query`` so the retrieval agent can use it as context.
        """
        url = f"{self._api_root()}/file/resolve"
        logger.debug("Resolving knowledge store document by name=%r via %s", name, url)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.max_retries):
                try:
                    response = await client.get(url, params={"name": name})
                    if response.status_code == 404:
                        return {"query": f"__file__:{name}", "data": ""}
                    response.raise_for_status()
                    payload = response.json()
                    text = (payload.get("text") or "").strip()
                    titles = payload.get("matched_titles") or []
                    doc_ids = payload.get("doc_ids") or []
                    if not text:
                        return {"query": f"__file__:{name}", "data": ""}
                    header = (
                        f"[Indexed file(s) matching {name!r}: "
                        f"{', '.join(str(t) for t in titles)} | ids: {', '.join(str(i) for i in doc_ids)}]\n\n"
                    )
                    return {
                        "query": f"__file__:{name}",
                        "data": header + text,
                        "passages": passages_from_resolved_documents(payload),
                    }
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 404:
                        return {"query": f"__file__:{name}", "data": ""}
                    logger.warning(
                        "resolve_by_filename HTTP error %s (attempt %s/%s)",
                        e.response.status_code,
                        attempt + 1,
                        self.max_retries,
                    )
                except (httpx.TimeoutException, httpx.RequestError, Exception) as e:
                    logger.warning(
                        "resolve_by_filename request error: %s (attempt %s/%s)",
                        e,
                        attempt + 1,
                        self.max_retries,
                    )
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay)

        return {"query": f"__file__:{name}", "data": ""}

    async def resolve_by_doc_id(self, doc_id: str) -> dict[str, Any]:
        label = f"__doc__:{doc_id}"
        url = f"{self._api_root()}/file/{quote(doc_id, safe='')}/text"
        logger.debug("Resolving knowledge store document by doc_id=%r via %s", doc_id, url)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.max_retries):
                try:
                    response = await client.get(url)
                    if response.status_code == 404:
                        return {"query": label, "data": ""}
                    response.raise_for_status()
                    payload = response.json()
                    text = (payload.get("text") or "").strip()
                    if not text:
                        return {"query": label, "data": ""}
                    title = payload.get("title") or ""
                    return {
                        "query": label,
                        "data": f"[Indexed file: {title} | id: {doc_id}]\n\n{text}",
                        "doc_id": doc_id,
                        "title": title,
                    }
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 404:
                        return {"query": label, "data": ""}
                    logger.warning(
                        "resolve_by_doc_id HTTP error %s (attempt %s/%s)",
                        e.response.status_code,
                        attempt + 1,
                        self.max_retries,
                    )
                except (httpx.TimeoutException, httpx.RequestError, Exception) as e:
                    logger.warning(
                        "resolve_by_doc_id request error: %s (attempt %s/%s)",
                        e,
                        attempt + 1,
                        self.max_retries,
                    )
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay)

        return {"query": label, "data": ""}

    @tracer.start_as_current_span("knowledge_store_fetch_for_rag")
    async def fetch_for_rag(self, query: str, n_results: int | None = None) -> dict[str, Any]:
        """
        Prefer exact file resolution when the query names a stored filename, then semantic
        search; if no excerpts are returned, attach a document inventory.
        """
        filename = extract_probable_filename_from_query(query)
        if filename:
            resolved = await self.resolve_by_filename(filename)
            if (resolved.get("data") or "").strip():
                logger.info(
                    "fetch_for_rag: using resolved file %r instead of semantic-only search",
                    filename,
                )
                return resolved

        result = await self.query(query, n_results=n_results)
        if (result.get("data") or "").strip():
            return result
        inv = await self.fetch_document_inventory()
        inv_text = (inv.get("data") or "").strip()
        if inv_text:
            result["data"] = (
                "Semantic search did not return close excerpts for this question. "
                "Documents currently in the knowledge store:\n\n" + inv_text
            )
        return result

    async def __call__(self, query: str) -> dict[str, Any]:
        """
        Make the client callable for use as a store interface (async).

        Args:
            query: The search query string.

        Returns:
            A dictionary with the query results.
        """
        return await self.fetch_for_rag(query)

    async def smart_search(
        self,
        query: str,
        n_results: int = 5,
        categories: list | None = None,
        entities: list | None = None,
        min_confidence: float | None = None,
        entity_type: str | None = None,
    ) -> dict[str, Any]:
        """
        Perform a smart search on the knowledge store with optional filters.

        Args:
            query: The search query string.
            n_results: The number of results to return. Defaults to 5.
            categories: Optional list of categories to filter by.
            entities: Optional list of entities to filter by.
            min_confidence: Optional minimum confidence score to filter results.
            entity_type: Optional entity type to filter by.

        Returns:
            A dictionary with the search results. On error, returns a dict with
            'query' and 'data' fields, where 'data' contains an error message
            or empty string.
        """
        url = f"{self._api_root()}/smart-search"
        payload = {"query": query, "n_results": n_results}

        if categories:
            payload["categories"] = categories
        if entities:
            payload["entities"] = entities
        if min_confidence is not None:
            payload["min_confidence"] = min_confidence
        if entity_type:
            payload["entity_type"] = entity_type

        logger.debug(f"Smart search: query='{query}', filters={payload}")

        start_time = time.time()
        delay = self.retry_delay

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.max_retries):
                try:
                    response = await client.post(url, json=payload)
                    response.raise_for_status()
                    result = response.json()

                    duration = time.time() - start_time
                    if _METRICS_AVAILABLE:
                        knowledge_store_request_duration.observe(duration)
                        knowledge_store_requests_total.labels(status="success").inc()

                    documents = result.get("results", {}).get("documents", [[]])
                    document_text = "\n\n".join(documents) if documents and documents else ""

                    logger.debug(
                        f"Smart search returned {result.get('total', 0)} results (duration: {duration:.3f}s)"
                    )
                    return {
                        "query": query,
                        "data": document_text,
                        "total": result.get("total", 0),
                    }

                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 404:
                        logger.debug(f"No results found for smart search query: {query}")
                        return {"query": query, "data": "", "total": 0}

                    logger.warning(
                        f"HTTP error {e.response.status_code} on smart search (attempt {attempt + 1}/{self.max_retries}): {e}"
                    )
                except (httpx.TimeoutException, httpx.RequestError, Exception) as e:
                    logger.warning(
                        f"Error on smart search (attempt {attempt + 1}/{self.max_retries}): {e}",
                        exc_info=True,
                    )

                if attempt < self.max_retries - 1:
                    await asyncio.sleep(delay)
                    delay = min(delay * 2, 10.0)
        return {
            "query": query,
            "data": f"Error: smart search failed after {self.max_retries} attempts",
            "total": 0,
        }

    async def search_by_entity(
        self, entity: str, entity_type: str, n_results: int = 5
    ) -> dict[str, Any]:
        """
        Search for documents by entity.

        Args:
            entity: The entity to search for.
            entity_type: The type of the entity.
            n_results: The number of results to return. Defaults to 5.
        Returns:
            A dictionary with the search results. On error, returns a dict with
            'entity' and 'data' fields, where 'data' contains an error message
            or empty string.
        """
        url = f"{self._api_root()}/search-by-entity"
        params = {"entity": entity, "entity_type": entity_type, "n_results": n_results}

        logger.debug(
            f"Searching by entity: entity='{entity}', entity_type='{entity_type}', n_results={n_results}"
        )

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.max_retries):
                try:
                    response = await client.get(url, params=params)
                    response.raise_for_status()
                    result = response.json()

                    documents = result.get("results", {}).get("documents", [[]])[0]
                    document_text = "\n\n".join(documents) if documents else ""

                    return {
                        "entity": entity,
                        "data": document_text,
                        "total": result.get("total", 0),
                    }

                except httpx.HTTPStatusError as e:
                    if e.response.status_code in (400, 404):
                        logger.debug(
                            f"No results for entity: {entity} ({entity_type}) (status {e.response.status_code})"
                        )
                        return {"entity": entity, "data": "", "total": 0}

                    logger.warning(
                        f"HTTP error {e.response.status_code} on search by entity (attempt {attempt + 1}/{self.max_retries}): {e}"
                    )
                except (httpx.TimeoutException, httpx.RequestError, Exception) as e:
                    logger.warning(
                        f"Error on search by entity (attempt {attempt + 1}/{self.max_retries}): {e}"
                    )

                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay)

        return {
            "entity": entity,
            "data": f"Error: search by entity failed after {self.max_retries} attempts",
            "total": 0,
        }

    async def get_categories(self) -> dict[str, Any]:
        """
        Get the list of categories available in the knowledge store and their counts.

        Returns:
            A dictionary with the categories and their counts. On error, returns a dict with
            'total_documents' set to 0 and 'categories' as an empty list.
        """
        url = f"{self._api_root()}/categories"

        logger.debug("Getting categories from knowledge store")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.max_retries):
                try:
                    response = await client.get(url)
                    response.raise_for_status()
                    return response.json()
                except httpx.HTTPStatusError as e:
                    logger.warning(
                        f"HTTP error {e.response.status_code} on get categories: {e} (attempt {attempt + 1}/{self.max_retries})"
                    )
                except (httpx.TimeoutException, httpx.RequestError, Exception) as e:
                    logger.warning(
                        f"Error on get categories: {e} (attempt {attempt + 1}/{self.max_retries})"
                    )

                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay)

        return {
            "total_documents": 0,
            "categories": [],
        }
