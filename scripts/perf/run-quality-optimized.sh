#!/usr/bin/env bash
# ============================================================
#  Retrieval-quality benchmark - OPTIMIZED / after-tuning run
#  Mirrors the committed baseline: top_k=5, --no-chat,
#  ks http://localhost:8080  /  mas http://localhost:8000
#  Requires the Horus stack to be running (docker up).
#  Output: scripts/perf/results-archive/quality-optimized-*.json
#  Usage (Git Bash / WSL):  bash scripts/perf/run-quality-optimized.sh
# ============================================================
set -euo pipefail
cd "$(dirname "$0")/../.."

PY="python"
[ -x ".venv/Scripts/python.exe" ] && PY=".venv/Scripts/python.exe"   # Windows venv
[ -x ".venv/bin/python" ]         && PY=".venv/bin/python"           # POSIX venv

echo "Using interpreter: $PY"
echo "Ensuring httpx is available..."
"$PY" -m pip install --quiet httpx >/dev/null 2>&1 || true

echo "Running retrieval-quality benchmark (label: optimized)..."
"$PY" scripts/perf/quality-benchmark.py --label optimized --no-chat

echo
echo "DONE -> scripts/perf/results-archive/quality-optimized-*.json"
