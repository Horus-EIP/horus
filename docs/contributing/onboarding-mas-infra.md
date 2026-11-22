# Onboarding — MAS Orchestrator, CI/CD & Observability

> One-page "how to work on my service" guide. Owner: **Noah Gibelli**.
> Ramp target: a peer should be productive here in under an hour.

## What this service does

The Multi-Agent System (MAS) Orchestrator is the coordinator: it accepts tasks, routes
them to agents by skill, tracks heartbeats and delegation, and exposes the metrics the
rest of the team monitors.

- Code: `src/services/mas/`
- Stack: FastAPI · RabbitMQ · Postgres · OpenTelemetry (Prometheus + Tempo + Loki)

## Run it locally

```bash
./stack-up.sh                 # full stack incl. brokers + observability backends
./scripts/dev/run-mas.sh      # run the MAS Orchestrator
./scripts/test/run-mas.sh     # run the MAS test suite
```

## Where things live

| You want to… | Look in |
|--------------|---------|
| Change task routing / delegation | `src/services/mas/` controllers |
| Add a metric / trace | OpenTelemetry config in `src/infra/observability/` |
| View live metrics | in-app **admin → observability** pages (Grafana was removed) |
| Edit the CI pipeline | `.github/workflows/ci.yml` |
| Run a benchmark | `scripts/perf/` (Locust, pipeline, retrieval-quality) |

## Conventions

- CI (lint + unit + integration) is a **required check** before any merge.
- Milestones close only when all linked issues + CI are green.
- One **cross-domain** reviewer required (Loup or Matheus).
- Record infrastructure decisions as [ADRs](../adr/). English only.
