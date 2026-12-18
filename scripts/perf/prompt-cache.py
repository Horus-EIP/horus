#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

MARKER = re.compile(
    r"HORUS_PROMPT_CACHE call=(\S+) source=(\w+) "
    r"prompt_tokens=(\d+) cached_tokens=(\d+|unknown)"
)
SAMPLE = re.compile(r"^(\w+)\{([^}]*)\}\s+(\S+)")
LABEL = re.compile(r'(\w+)="((?:[^"\\]|\\.)*)"')


def recorded_calls(text: str, service: str) -> dict[tuple[str, str], float]:
    name = f"{service}_llm_prompt_tokens_count"
    counts: dict[tuple[str, str], float] = {}
    for line in text.splitlines():
        match = SAMPLE.match(line)
        if not match or match[1] != name:
            continue
        labels = dict(LABEL.findall(match[2]))
        if "call" not in labels or "source" not in labels:
            raise ValueError(f"{service}: prompt count has missing labels")
        key = (labels["call"], labels["source"])
        counts[key] = counts.get(key, 0) + float(match[3])
    return counts


def summarize(logs: dict[str, str], before: Path, after: Path) -> dict:
    records: list[dict] = []
    for service, text in logs.items():
        expected_before = recorded_calls((before / f"{service}.prom").read_text(), service)
        expected_after = recorded_calls((after / f"{service}.prom").read_text(), service)
        expected = {}
        for key in expected_before.keys() | expected_after.keys():
            delta = expected_after.get(key, 0) - expected_before.get(key, 0)
            if delta < 0 or not delta.is_integer():
                raise ValueError(f"{service}: counters reset or are invalid for {key}")
            if delta:
                expected[key] = int(delta)
        observed: Counter[tuple[str, str]] = Counter()
        for line in text.splitlines():
            match = MARKER.search(line)
            if not match:
                continue
            call, source, prompt, cached = match.groups()
            prompt_tokens = int(prompt)
            cached_tokens = int(cached) if cached != "unknown" else None
            if cached_tokens is not None and cached_tokens > prompt_tokens:
                raise ValueError(f"{service}/{call}: cached tokens exceed prompt tokens")
            observed[(call, source)] += 1
            records.append(
                {
                    "service": service,
                    "call": call,
                    "source": source,
                    "prompt_tokens": prompt_tokens,
                    "cached_tokens": cached_tokens,
                }
            )
        if observed != expected:
            raise ValueError(
                f"{service}: logged calls do not match Prometheus deltas: "
                f"logs={dict(observed)}, metrics={expected}"
            )
    if not records:
        raise ValueError("No LLM calls were recorded")
    missing = sum(r["source"] != "usage" or r["cached_tokens"] is None for r in records)
    if missing:
        raise ValueError(f"{missing} calls lack response usage or cached-token counts")
    grouped = defaultdict(list)
    for record in records:
        grouped[(record["service"], record["call"])].append(record)
    summaries = []
    for (service, call), rows in sorted(grouped.items()):
        prompts = [r["prompt_tokens"] for r in rows]
        cached = [r["cached_tokens"] for r in rows]
        total = sum(prompts)
        if total <= 0:
            raise ValueError(f"{service}/{call}: total prompt tokens is zero")
        summaries.append(
            {
                "service": service,
                "call": call,
                "calls": len(rows),
                "median_prompt_tokens": statistics.median(prompts),
                "median_cached_tokens": statistics.median(cached),
                "cached_pct": round(100 * sum(cached) / total, 2),
            }
        )
    return {"summary": summaries, "calls": records}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Summarize per-call llama-server prompt cache usage for an evaluation."
    )
    parser.add_argument("--report", type=Path, required=True, help="completed run-eval JSON report")
    parser.add_argument(
        "--before", type=Path, required=True, help="metrics snapshot before the run"
    )
    parser.add_argument("--after", type=Path, required=True, help="metrics snapshot after the run")
    parser.add_argument("--out", type=Path, required=True, help="output JSON file")
    parser.add_argument("--agent-container", default="agent")
    parser.add_argument("--mas-container", default="mas")
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text())
        run = report["run"]
        if (
            run.get("completed") is not True
            or not run.get("started_at")
            or not run.get("finished_at")
        ):
            raise ValueError("Evaluation report is incomplete or has no timestamps")
        logs = {}
        for service in ("agent", "mas"):
            container = getattr(args, f"{service}_container")
            result = subprocess.run(
                [
                    "docker",
                    "logs",
                    "--since",
                    run["started_at"],
                    "--until",
                    run["finished_at"],
                    container,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            logs[service] = result.stdout + result.stderr
        result = summarize(logs, args.before, args.after)
        result["evaluation"] = str(args.report)
        result["started_at"] = run["started_at"]
        result["finished_at"] = run["finished_at"]
        args.out.write_text(json.dumps(result, indent=2) + "\n")
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result["summary"], indent=2))
    print(f"[done] wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
