FROM python:3.11.17-slim AS builder

ENV DEBIAN_FRONTEND=noninteractive

WORKDIR /build

# Install build dependencies for grpcio and other packages.
# --no-install-recommends avoids manpages/man-db triggers that often yield apt exit 100 in slim images.
RUN apt-get update -o Acquire::Retries=5 \
    && apt-get install -y --no-install-recommends \
        build-essential \
        g++ \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*

RUN python -m venv /venv
ENV PATH="/venv/bin:$PATH"

COPY requirements.lock requirements-gpu.lock ./

ARG TORCH_INDEX_URL=https://pypi.org/simple
RUN case "$TORCH_INDEX_URL" in \
        https://download.pytorch.org/whl/cpu) cp requirements.lock requirements-image.txt ;; \
        *) cp requirements-gpu.lock requirements-image.txt ;; \
    esac

RUN --mount=type=cache,target=/root/.cache/pip \
    if grep -q '^torch==' requirements-image.txt; then \
        sed -n '/^torch==/,/^[^[:space:]#]/{ /^[^[:space:]#]/ { /^torch==/!q; }; p; }' requirements-image.txt > /tmp/torch.lock \
        && pip install --timeout=120 --retries=10 --no-deps --require-hashes --index-url "$TORCH_INDEX_URL" -r /tmp/torch.lock \
        && rm /tmp/torch.lock; \
    fi

# Cache pip downloads across builds (BuildKit) + patient timeouts/retries so large
# ML wheels (torch ~500MB) don't abort on a slow/flaky network read timeout, and a
# completed download is reused on the next rebuild instead of re-fetched.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --timeout=120 --retries=10 --require-hashes -r requirements-image.txt

# Sentence-embedding model for skill suggestion. ~90 MB, CPU-only, used by
# /tasks/suggest-skills. Small enough to bake in so the suggest endpoint works
# the moment the container is up.
ENV HF_HUB_DISABLE_TELEMETRY=1
ENV FASTEMBED_CACHE_PATH=/app/models/fastembed
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('sentence-transformers/all-MiniLM-L6-v2')"

FROM python:3.11.17-slim

WORKDIR /app

COPY --from=builder /venv /venv
ENV PATH="/venv/bin:$PATH"

RUN /usr/local/bin/python -m pip uninstall -y pip setuptools wheel

COPY --from=builder /app/models/fastembed /app/models/fastembed

COPY . .

# Orchestrator LLM is NOT baked into the image anymore. It downloads on first
# container start into a mounted named volume (see entrypoint.sh + compose
# ``mas_model_cache`` volume). Keeps the image at ~3 GB instead of ~11 GB and
# makes rebuilds fast.

ENV HF_HUB_DISABLE_TELEMETRY=1
ENV FASTEMBED_CACHE_PATH=/app/models/fastembed

# Default to ONLINE for the first run so bootstrap_llm.py can pull the LLM.
# Operators can flip both to 1 in their env once the cache volume is warm.
ENV HF_HUB_OFFLINE=0
ENV TRANSFORMERS_OFFLINE=0

ENV RABBITMQ_HOST=rabbitmq

# OpenTelemetry Configuration for Tempo
ENV OTEL_SERVICE_NAME=mas
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://tempo:4317
ENV OTEL_EXPORTER_OTLP_PROTOCOL=grpc
ENV OTEL_TRACES_EXPORTER=otlp
ENV OTEL_METRICS_EXPORTER=none
ENV OTEL_LOGS_EXPORTER=none

COPY --from=notices THIRD_PARTY_NOTICES /usr/share/doc/horus/THIRD_PARTY_NOTICES
COPY --from=notices LICENSES /usr/share/doc/horus/LICENSES
COPY --from=notices NOTICES /usr/share/doc/horus/NOTICES

EXPOSE 8000

RUN chmod +x entrypoint.sh

ENTRYPOINT ["/bin/bash", "entrypoint.sh"]
