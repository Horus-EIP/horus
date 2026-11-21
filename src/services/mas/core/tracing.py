import os

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.sdk.trace.sampling import Decision, ParentBased, Sampler, SamplingResult
from opentelemetry.trace import SpanKind

from core.config import settings
from core.log_redaction import redact_query_secrets
from core.version import HORUS_VERSION

DEFAULT_SERVICE_NAME = "mas"


class SkipRootClientSpans(Sampler):
    def should_sample(
        self,
        parent_context,
        trace_id,
        name,
        kind=None,
        attributes=None,
        links=None,
        trace_state=None,
    ):
        if kind == SpanKind.CLIENT:
            return SamplingResult(Decision.DROP)
        return SamplingResult(Decision.RECORD_AND_SAMPLE, attributes)

    def get_description(self) -> str:
        return "SkipRootClientSpans"


TRACE_SAMPLER = ParentBased(root=SkipRootClientSpans())

# Span attributes that carry a request URL or its query string. The chat WebSocket
# takes the login token as a query parameter, so the server span's ``http.url``
# holds it and would be exported to the trace backend.
URL_ATTRIBUTES = ("http.url", "http.target", "http.path", "url.full", "url.path", "url.query")
_QUERY_ONLY_ATTRIBUTES = frozenset({"url.query"})


def redact_url_attributes(attributes):
    """Return ``attributes`` with sensitive query parameters masked, or None if nothing changed."""
    changed = {}
    for key in URL_ATTRIBUTES:
        value = (attributes or {}).get(key)
        if not isinstance(value, str):
            continue
        if key in _QUERY_ONLY_ATTRIBUTES:
            redacted = redact_query_secrets("?" + value)[1:]
        else:
            redacted = redact_query_secrets(value)
        if redacted != value:
            changed[key] = redacted
    return {**attributes, **changed} if changed else None


class RedactingSpanExporter(SpanExporter):
    """Mask sensitive query parameters in the URL attributes of spans before they leave MAS.

    The instrumentation fills in ``http.url`` and the other URL attributes while the span
    is running, so the last place that sees all of them is the exporter.
    """

    def __init__(self, exporter: SpanExporter):
        self._exporter = exporter

    def export(self, spans) -> SpanExportResult:
        return self._exporter.export([self._redacted(span) for span in spans])

    @staticmethod
    def _redacted(span):
        attributes = redact_url_attributes(span.attributes)
        if attributes is None:
            return span
        return ReadableSpan(
            name=span.name,
            context=span.context,
            parent=span.parent,
            resource=span.resource,
            attributes=attributes,
            events=span.events,
            links=span.links,
            kind=span.kind,
            instrumentation_info=span.instrumentation_info,
            status=span.status,
            start_time=span.start_time,
            end_time=span.end_time,
            instrumentation_scope=span.instrumentation_scope,
        )

    def shutdown(self) -> None:
        self._exporter.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return self._exporter.force_flush(timeout_millis)


def service_name() -> str:
    return os.environ.get("OTEL_SERVICE_NAME", "").strip() or DEFAULT_SERVICE_NAME


def init_tracing(app) -> bool:
    """Configure OTLP export and FastAPI instrumentation when OTEL_ENABLED=true."""
    if os.environ.get("OTEL_ENABLED", "").lower() != "true":
        return False

    resource = Resource.create(
        attributes={"service.name": service_name(), "service.version": HORUS_VERSION}
    )

    tracer_provider = TracerProvider(resource=resource, sampler=TRACE_SAMPLER)

    otlp_endpoint = settings.otel_exporter_otlp_endpoint
    otlp_exporter = OTLPSpanExporter(endpoint=otlp_endpoint, insecure=True)

    span_processor = BatchSpanProcessor(RedactingSpanExporter(otlp_exporter))
    tracer_provider.add_span_processor(span_processor)

    trace.set_tracer_provider(tracer_provider)

    if not FastAPIInstrumentor().is_instrumented_by_opentelemetry:
        FastAPIInstrumentor.instrument_app(app, tracer_provider=tracer_provider)
    return True
