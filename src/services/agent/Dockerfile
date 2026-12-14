FROM python:3.15.2-slim AS builder

WORKDIR /app

COPY requirements.lock requirements-gpu.lock /app/

ARG TORCH_INDEX_URL=https://pypi.org/simple
RUN case "$TORCH_INDEX_URL" in \
        https://download.pytorch.org/whl/cpu) cp /app/requirements.lock /app/requirements-image.txt ;; \
        *) cp /app/requirements-gpu.lock /app/requirements-image.txt ;; \
    esac

RUN --mount=type=cache,target=/root/.cache/pip \
    if grep -q '^torch==' /app/requirements-image.txt; then \
        sed -n '/^torch==/,/^[^[:space:]#]/{ /^[^[:space:]#]/ { /^torch==/!q; }; p; }' /app/requirements-image.txt > /tmp/torch.lock \
        && pip install --timeout=120 --retries=10 --no-deps --require-hashes --index-url "$TORCH_INDEX_URL" -r /tmp/torch.lock \
        && rm /tmp/torch.lock; \
    fi

# Cache pip downloads across builds (BuildKit cache mount — kept out of the final
# image) and be patient on slow/flaky networks so a large wheel (torch ~500MB)
# doesn't abort on pip's default 15s read timeout, and a completed download is
# reused on the next rebuild instead of re-fetched.
# The GPU model's tokenizer has no Python 3.15 wheel; compile it in the builder.
RUN --mount=type=cache,target=/root/.cache/pip \
    if grep -q '^curated-tokenizers==' /app/requirements-image.txt; then \
        apt-get update && apt-get install -y --no-install-recommends g++; \
    fi \
    && pip install --timeout=120 --retries=10 --require-hashes -r /app/requirements-image.txt

FROM python:3.15.2-slim

WORKDIR /app
COPY --from=builder /usr/local /usr/local
COPY --from=builder /app/ /app/

# Decision LLM is downloaded on first container start by entrypoint.sh into a
# mounted volume (see compose ``agent_model_cache``). Image stays slim and CI
# rebuilds are fast.
ENV HF_HUB_DISABLE_TELEMETRY=1

# Copy the agent application as the working dir
COPY ./app/ /app/

COPY entrypoint.sh /entrypoint.sh
# Windows CRLF in build context breaks shebang + `set -eu` lines; strip before run.
RUN sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh

# Default to ONLINE so bootstrap_llm.py can pull on first start. Operators can
# flip both to 1 in their env once the cache volume is warm.
ENV HF_HUB_OFFLINE=0
ENV TRANSFORMERS_OFFLINE=0

ENV ORCHESTRATOR_URL=http://mas:8000
ENV RABBITMQ_HOST=rabbitmq

# OpenTelemetry Configuration for Tempo
ENV OTEL_SERVICE_NAME=agent
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://tempo:4317
ENV OTEL_EXPORTER_OTLP_PROTOCOL=grpc
ENV OTEL_TRACES_EXPORTER=otlp
ENV OTEL_METRICS_EXPORTER=none
ENV OTEL_LOGS_EXPORTER=none

COPY --from=notices THIRD_PARTY_NOTICES /usr/share/doc/horus/THIRD_PARTY_NOTICES
COPY --from=notices LICENSES /usr/share/doc/horus/LICENSES
COPY --from=notices NOTICES /usr/share/doc/horus/NOTICES

EXPOSE 8001

# Invoke via sh so we never rely on kernel shebang (avoids "no such file" with bad CRLF/bash).
ENTRYPOINT ["/bin/sh", "/entrypoint.sh"]
# Use opentelemetry-instrument for auto-instrumentation (no --reload flag)
CMD ["opentelemetry-instrument", "uvicorn", "agent_server.server:app", "--host", "0.0.0.0", "--port", "8001"]


