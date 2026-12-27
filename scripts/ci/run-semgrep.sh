#!/usr/bin/env bash
set -euo pipefail

report_dir=".reports/semgrep"
mkdir -p "$report_dir"

mapfile -d '' files < <(git ls-files -z -- src installer scripts)
if [[ ${#files[@]} -eq 0 ]]; then
  echo "No tracked source files found for Semgrep." >&2
  exit 1
fi

semgrep scan \
  --config p/security-audit \
  --metrics=off \
  --text \
  --output="$report_dir/report.txt" \
  --sarif-output="$report_dir/report.sarif" \
  --json-output="$report_dir/report.json" \
  "${files[@]}"

if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  {
    echo "## Semgrep security report"
    echo
    cat "$report_dir/report.txt"
  } >> "$GITHUB_STEP_SUMMARY"
fi
