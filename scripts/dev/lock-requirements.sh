#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PLATFORM=x86_64-manylinux_2_28
EXTRA=("$@")

compile() {
    uv pip compile "$@" "${EXTRA[@]}" "${SERVICE_OPTIONS[@]}" \
        --python-version "$PYTHON_VERSION" --python-platform "$PLATFORM" \
        --generate-hashes --no-config --quiet \
        --custom-compile-command "scripts/dev/lock-requirements.sh"
}

for service in mas agent knowledge-store; do
    cd "$REPO_ROOT/src/services/$service"
    SERVICE_OPTIONS=()
    if [ -f PYTHON_VERSION ]; then
        PYTHON_VERSION="$(<PYTHON_VERSION)"
    else
        PYTHON_VERSION="$(<../PYTHON_VERSION)"
    fi
    if [ "$service" = agent ]; then
        # Only the GPU model's tokenizer needs a source build on Python 3.15.
        SERVICE_OPTIONS=(--only-binary :all: --no-binary curated-tokenizers)
    elif [ "$service" = knowledge-store ] || [ "$service" = mas ]; then
        SERVICE_OPTIONS=(--only-binary :all:)
    fi
    compile requirements-gpu.txt -o requirements-gpu.lock
    for requirements in requirements*.txt; do
        case "$requirements" in requirements-gpu.txt | requirements-test.txt) continue ;; esac
        compile "$requirements" --constraint requirements-gpu.lock -o "${requirements%.txt}.lock"
    done
    echo "locked src/services/$service"
done
