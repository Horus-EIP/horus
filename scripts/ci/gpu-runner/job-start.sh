#!/usr/bin/env bash
set -eu

state="${HORUS_RUNNER_STATE_DIR:?HORUS_RUNNER_STATE_DIR is required}"
marker="$state/restart-vllm"
mkdir -p "$state"
if [ -e "$marker" ]; then
    echo "A previous vLLM restart is still pending." >&2
    exit 1
fi

status="$(timeout 120s systemctl --user show horus-vllm.service -p ActiveState --value)"
case "$status" in
    active)
        : > "$marker"
        if ! timeout 120s systemctl --user stop horus-vllm.service; then
            echo "Could not stop vLLM; attempting to restore it." >&2
            if ! "$(dirname "$0")/job-complete.sh"; then
                echo "vLLM recovery failed; the restart remains pending." >&2
            fi
            exit 1
        fi
        ;;
    inactive|failed) ;;
    *)
        echo "vLLM is in an unexpected state: $status" >&2
        exit 1
        ;;
esac
