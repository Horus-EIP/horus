#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f src/infra/.env.sonar ]]; then
  echo "Copy src/infra/.env.sonar.example to src/infra/.env.sonar and configure it first." >&2
  exit 2
fi

compose=(docker compose --env-file src/infra/.env.sonar -f src/infra/docker-compose.sonar.yml)
"${compose[@]}" up -d sonarqube

mkdir -p .sonar/coverage
for report in \
  coverage-mas.xml \
  coverage-agent.xml \
  coverage-ks.xml \
  coverage-installer.xml \
  coverage-llm-mock.xml; do
  if [[ -f "$report" ]]; then
    cp "$report" .sonar/coverage/
  fi
done

if [[ -f src/services/web-client/coverage/lcov.info ]]; then
  cp src/services/web-client/coverage/lcov.info .sonar/coverage/
fi

ready=false
for _ in $(seq 1 60); do
  if curl -fsS --max-time 2 http://127.0.0.1:9000/api/system/status 2>/dev/null \
    | grep -q '"status":"UP"'; then
    ready=true
    break
  fi
  sleep 5
done

if [[ "$ready" != true ]]; then
  echo "SonarQube did not become ready at http://127.0.0.1:9000." >&2
  exit 1
fi

"${compose[@]}" --profile scan run --rm scanner
