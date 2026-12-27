#!/usr/bin/env bash
set -eu

state="${HORUS_RUNNER_STATE_DIR:?HORUS_RUNNER_STATE_DIR is required}"
marker="$state/restart-vllm"
if [ -e "$marker" ]; then
    timeout 120s systemctl --user start horus-vllm.service
    ready=false
    deadline=$((SECONDS + 150))
    for attempt in $(seq 1 60); do
        if curl --fail --silent --max-time 5 --output /dev/null http://127.0.0.1:18090/health; then
            ready=true
            break
        fi
        if [ "$SECONDS" -ge "$deadline" ]; then
            break
        fi
        sleep 5
    done
    if [ "$ready" != true ]; then
        echo "vLLM did not become healthy; the restart remains pending." >&2
        exit 1
    fi
    rm "$marker"
fi
