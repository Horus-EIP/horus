# Horus AI Documentation

## Start here

| I want to... | Go to |
|---|---|
| Choose ZIP or Git clone, real AI or mock AI, and get started | [Start here: beta tester guide](beta-testers.md) |
| Install directly in mock AI or switch an existing installation | [Install mock AI](beta-testers.md#choose-mock-mode) · [Switch to mock AI](beta-testers.md#switch-an-existing-installation-to-mock) |
| Ask a question, use documents or create a task | [Using Horus](beta-testers.md#3-your-first-question) |
| Choose settings or get help | [Settings](beta-testers.md#5-choose-your-settings) · [Troubleshooting](beta-testers.md#troubleshooting) |
| Use an existing deployment or set up a development environment | [Getting Started](getting-started.md) |
| Understand the system or operate a deployment | [Engineering docs](#engineering-docs) |

New to Horus? Start with the beta guide. It explains what to install, how to
open a terminal, and which commands to copy for your computer. It is also
included in the beta ZIP, so you can open it offline.

## Engineering docs

| Topic | Read for |
|-------|----------|
| [Getting Started](getting-started.md) | Onboard a fresh clone, configure env vars, troubleshoot common issues. |
| [Architecture](architecture.md) | System overview, per-service deep dives, data model, jury-facing fiche. |
| [API Reference](api-reference.md) | MAS REST, Knowledge Store REST, and WebSocket events. |
| [Operations](operations.md) | Deployment, monitoring, secrets, environment matrix. |
| [Security & Compliance](security.md) | RBAC matrix, security audit, data protection, telemetry. |
| [Contributing](../CONTRIBUTING.md) | How to take part: Contributor Agreement, branches, commits, pull requests, tests. |
| [Code Style](contributing.md) | Comments, docstrings, file organisation, tests. |
| [Demo](demo.md) | Historical live-demo script and post-demo action plan; not a current feature checklist. |
| [Changelog](../CHANGELOG.md) | Reverse-chronological log of every commit, grouped by month. |

## EIP Tech 4 deliverables

Everything the jury looks at, grouped under [`eip/`](eip/):

| Document | Objective |
|----------|-----------|
| [EIP Index](eip/README.md) | Map of every objective → file |
| [Objectives Audit](eip/objectives-audit.md) | Current scorecard against Points 1, 2, A, D |
| [Performance](eip/performance.md) | KPIs, benchmarks, before/after results (**Point D**) |
| [Tech Watch](eip/tech-watch.md) | Sources we monitor + tech evaluation log (**Point 1**) |
| [Community Contributions](eip/community-contributions.md) | Two-way engagement with upstream projects (**Point 1**) |
| [Protection Plan](eip/protection-plan.md) | What's protected, why, how (**Point A**) |
| [Diffusion Strategy](eip/diffusion-strategy.md) | What we share publicly vs. NDA vs. internal (**Point A**) |
| [Code-vs-Docs Audit](eip/code-vs-docs-audit.md) | Historical drift audit (archived, already acted upon) |

## Reference + assets

| | |
|---|---|
| [ADRs](adr/) | Individual architecture decision records (one per file). |
| [Assets](assets/) | Presentation slides and internal research PDFs. |

Team-internal documents (agreements, school material) are in the team's private repository.

## Building the site

```bash
cd docs
mkdocs serve   # live reload at http://localhost:8000
mkdocs build   # static site under ../_docs_build/mkdocs
```

Or run `scripts/docs.sh` from the repo root to build the full documentation set (MkDocs + Python pdoc + TypeScript TypeDoc).
