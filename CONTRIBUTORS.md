# Contributors

Everyone whose work is part of Horus, and who made what. This is the one document for it: it replaces `CONTRIBUTORS.md` as a short table, `docs/who-made-what-matheus.md` and `docs/who-made-what-noah.md`. How contributions are accepted: [CONTRIBUTING.md](CONTRIBUTING.md).

## How to read this document

Each line says where it comes from:

- **Git** means we checked it in the repository: the commit author, a `Co-authored-by` line, the merged pull request or the issue assignee (`git log --all`, `gh pr list` and `gh issue list` on Horus-EIP/horus). It is strong when it is the person's own commit or pull request.
- **Inferred** means the evidence points there but does not prove it (for example a co-author line on a large merge, or a sprint plan that gives a task to a component).
- **Stated** means only the maintainer's earlier account, kept from the old files.
- `[TO CONFIRM (Loup)]` is kept only where no evidence exists at all.

How the history reads. The repository starts on 2025-05-18. The old work lives on the branches `archive/Year_2025-2026`, `merge/sprint1-into-archive`, `NPU-Acceleration_Research` and `pre-release-fix`. On `main` it appears as large merges authored by Loup: `f4c2fd4` (2025-08-16, the MVP base), `1f3a203` (2026-01-21, pull request #110, 295 files) and `1690ee3` (2026-04-06, pull request #189, 212 files). Each of them lists Noah and Matheus in `Co-authored-by` lines (`1690ee3` lists Loup too). The per-person commits that went into those merges are still on the archive branches, so most lines below are checked there.

Commits on all branches, merges left out, one person's several names and emails grouped (2026-11-11): Loup 319, Noah 196, Matheus 17.

## Co-authors and maintainers

They have built Horus together since May 2025, as their Epitech final-year project (EIP, Epitech Barcelona, class of 2027). Git agrees on the start: the first commit is dated 2025-05-18.

| Name | GitHub | Main work |
|---|---|---|
| Loup Marquez-Luttringer | @LoupMr | Project lead. Agent service and RAG pipeline, CPU and GPU inference, installer and desktop app, CI, the low-end hardware plan |
| Noah Gibelli | @noahgib06 | The first orchestrator (MAS): LLM task decomposition and routing, users, conversations and permissions, database and migrations, RabbitMQ, metrics and tracing |
| Matheus Lopez | @MatheusFreixo | The first web client, knowledge-store document model, smart search and embedding upgrade, technology benchmarks |

Commits that changed files in each folder, all branches (Git):

| Folder | Loup | Noah | Matheus |
|---|---|---|---|
| `src/services/agent` | 61 | 6 | 1 |
| `src/services/mas` | 74 | 41 | 2 |
| `src/services/web-client` | 56 | 5 | 1 |
| `src/services/knowledge-store` | 46 | 4 | 1 |
| `installer` | 49 | 19 | 1 |
| `desktop` | 8 | 6 | 0 |
| `.github/workflows` | 42 | 34 | 2 |
| `docs/tech-watch` | 3 | 0 | 6 |

Read the Matheus numbers with the rule above. His web client and knowledge-store work is in five squashed pull-request commits (`2e2dca5`, `0daef6f`, `adea0e1`, `1d3e74a`, `88b9e82`), each authored by him, on `archive/Year_2025-2026`. They touch many files but count as one commit each, and they are on `main` only inside the large merges.

Pull requests merged in Horus-EIP/horus: Loup 6, Noah 12, Matheus 0. On 2026-11-11 Matheus has three open pull requests under review (#67, #68, #73) and five issues assigned to him (#4, #17, #18, #23, #44); the commits for #4, #17, #18 and #44 are on his branches (`cf10893`, `283b1ec`, `ebeec8a`, `01daecc`, `6b9e51a`).

## Loup Marquez-Luttringer (@LoupMr)

Project lead. Git author of 319 commits (2025-05-18 to 2026-11-11) and of all the large merges above.

| Area | What | Evidence |
|---|---|---|
| Repository and MVP base | Started the repository and added the MVP base and the service layout. | Git: `0ffa2ad` (2025-05-18), `f4c2fd4` (2025-08-16) |
| Agent service and RAG pipeline | `src/services/agent` has 61 commits by Loup, 6 by Noah and 1 by Matheus (formatting only); first commit 2025-08-16. Shorter prompts and token streaming on CPU (B-89, #36) and lean agent definitions (B-99, #38), both assigned to Loup. | Git |
| CPU and GPU inference | The model benchmarks of 2026-10-05 to 10-09 (22 commits in `benchmarks/`, all Loup); the CPU baseline and decision (B-91, #37); profiles on the new runtime and the AVX2 warning (B-100, #31); memory limit per container and one generation at a time (B-88, #33); GPU image hygiene (B-126, #24). The NPU and integrated-GPU research is on `NPU-Acceleration_Research` (Loup, 2026-09). | Git |
| Low-end hardware plan | ADR-006, machines under 16 GB, with B-91 (#37) and B-100 (#31), assigned to Loup. | Git |
| Installer and desktop app | `installer`: 49 commits by Loup (2026-09-01 to 2026-10-09), against 19 by Noah, who started there on 2026-10-14; `desktop`: 8 against 6. Prebuilt signed images (B-66, #30), release 0.1.2 (B-47, #26). | Git |
| CI | Loup wrote the first CI and the CI layout from 2025-08-16 (`56a1534`, `0371d04`). Noah set up the tested CI on 2025-11-30 (`1608682`, `c5c8d64`) and rebuilt it in 2026-10 (`d0e4fa7`, `2364f18`). Matheus added the web client job and the Ruff format check (`283b1ec`, `ebeec8a`). So all three worked on CI, in different phases. | Git |
| Observability stack | The Loki, Grafana Alloy and Tempo stack in `src/infra/observability` (7 commits, 2026-06-16 to 2026-10-09); the agent and Knowledge Store metrics and tracing modules (first in `1f3a203`); the Grafana screenshots of 2026-05-31. | Git |
| Performance and load tests | `scripts/perf` (benchmarks, Locust load test, resilience script): 15 commits by Loup from 2026-05-31; `987c60c` (2026-01-20) adds the first benchmarks and load tests. | Git |
| Benchmark kit | Created the bench kit as an Apache-2.0 package and joined its public repository's history. | Git: `b8c6c39` (2026-10-08); pull requests #1, #2 |
| Organisation and documents | Org setup, CI on main, templates (#1); ADR-004 (#46); README (#48, B-31); CONTRIBUTING.md (#49, B-32); CI and branch model (#53, B-34); the validation, logging and retry rule docs (#74, #75, #76). | Git: merged and open pull requests |
| First `CONTRIBUTORS.md` | The contributors table. | Git: `6054b3b` (2026-10-07) |
| Community and outreach | Created the outreach log and the Tech Watch scaffolding (`docs/eip/community*`: 2 commits, 2026-05-31 and 2026-09-24; `docs/tech-watch`: 3 commits, 2026-10-05 to 10-07). The posts themselves are Noah's. | Git |

## Noah Gibelli (@noahgib06)

Source: the former `docs/who-made-what-noah.md`, checked against his 196 commits on all branches (2025-09-19 to 2026-11-11) and his 12 merged pull requests.

| Area | What | Dates | Evidence |
|---|---|---|---|
| AI and orchestration | LLM task decomposition and routing to the right agents (`96b7dc3`, 2025-09-19); user registration (`9089efd`); several conversations per user with Redis (`c3b542f`); the Agents and Tasks tables replacing hard-coded dictionaries (`1d2d1ef`, 2025-11-18). The specialized agents (Researcher, Analyst, Writer) and the RAG extraction tools: the code arrived in the merge `1690ee3`, where Noah is a co-author, with no per-person commit. | Sep 2025 to Apr 2026 | Git for the first three; Inferred for the specialized agents and the RAG tools |
| Backend and security | Redis-backed websocket session check (`415607b`, 2025-11-17), granular route permissions (`614a9f7`, 2025-12-01), Alembic migrations (`24d994f`, 2025-11-18), PostgreSQL in Compose (`4a1996e`, 2025-11-15). Later: per-agent least-privilege accounts (#52), 403 instead of 404 (#59), agents cannot fail others' tasks (#60). | Sep to Dec 2025 | Git |
| Infra, queuing and observability | RabbitMQ class with exponential retry and tests (`8a7d34e`, 2025-11-22); CI setup (`1608682`, 2025-11-30); OpenTelemetry tracing of agents, tasks and queue (`4ce2f45`) and Prometheus Instrumentator metrics (`4f1ac5c`), both on 2025-12-08, in the MAS. The start in "Aug 2025" is the co-author line on the MVP base (`f4c2fd4`, 2025-08-16); his first commit under his own name is 2025-09-19. | Aug 2025 to Jan 2026 | Git |
| Quality, research and docs | Research papers on the architecture, the LLM implementation, agent management, observability and the security process (`0843deb`, `c3672a8`, `18d1f03`, 2025-10-27 to 10-30); unit and integration tests and the architecture docs (`06e73c2`, 2025-11-29); "raise service coverage above 70" (`ea8c95f`, 2026-04-14); the ADRs for ChromaDB, FastAPI and RabbitMQ and the final comparative tech brief (2026-04-14, 2026-04-24); bandit in CI (#47), mypy (#61), the correlation-id middleware (#54). | Sep 2025 to Oct 2026 | Git |
| Community and outreach | Outreach research (#55), posts to five communities (#56), clean-up of the log and live posts (#58, #57): `docs/eip/community*` has 15 commits by Noah, 2026-10-02 to 2026-10-26. | Sep to Oct 2026 | Git |

Other merged pull requests (Git): #62 a missing `src/infra/.env` is no longer silently regenerated, #63 LAN access, #64 desktop release off Node.js 20, #65 release hygiene (GPL source bundle, apt versions, GPU images built once); the licence key and licence texts (B-13 #9, B-129 #10) are assigned to him.

## Matheus Lopez (@MatheusFreixo)

Source: the former `docs/who-made-what-matheus.md`, checked on the archive branches. His own commits there are 17 (2025-12-11 to 2026-11-06), and he is a `Co-authored-by` on the three large merges.

### Web client (pull requests #107 and #188)

| What | Evidence |
|---|---|
| The web client, Sprint 1 and 2 (#107, `2e2dca5`, 2025-12-11): navigation bar, shadcn components, login and register pages, authentication context, token storage and refresh, protected routes, centralized config and `.env.local.example`, a typed API client with error handling and retry, `chatApi`, notification context and toasts, error boundary, the WebSocket hook, the admin pages for users and roles (admin layout restricted to administrators), the chat page. The first dashboard, Knowledge Store page and Dockerfiles come from the MVP base (`f4c2fd4`, Matheus a co-author). | Git (#107); Inferred for the MVP-base parts |
| Frontend tests in `__tests__/`: `api-client`, `auth-api`, `error-boundary`, `notifications`, `use-web-socket`, `user-api`. The old file said Jest; the repository runs Vitest with Testing Library (`package.json`), so Vitest. | Git (#107) |
| Multi-agent UI (#188, `88b9e82`, 2026-04-06): agent type badge, collaboration view scaffold on mock data, badges on the admin agents page, subtask tree, agent message flow timeline, delegation chain visualization. | Git |
| Later: ESLint fixes (#4, `cf10893`), the web client job in CI (B-40, #17, `283b1ec`), Ruff format check in CI (B-41, #18, `ebeec8a`, `01daecc`), MAS intent prompt: remove the legacy intent routing (B-136, #44, `6b9e51a`); open pull requests #67, #68 and #73. | Git |

### Knowledge Store

| What | Evidence |
|---|---|
| The Knowledge Store service (FastAPI, upload, ingestion of PDF, DOCX and scanned PDF with `pdfplumber`, `python-docx`, `pdf2image` and `pytesseract`, ChromaDB, the `paraphrase-MiniLM-L6-v2` embeddings, text insertion, query and delete endpoints, the dependencies, Docker). | Inferred: it first appears in the MVP base `f4c2fd4` (2025-08-16), where Matheus is a co-author; no separate commit by him. The extractors are listed in `src/services/knowledge-store/README.md` |
| Phase 1, document model (#160, `0daef6f`, 2026-03-08): `DocumentModel` with automatic metadata, user category and tags, chunking fields; an `EntityModel`; `store_file()` stores the metadata; `query_with_filters()`; the endpoints take filters; unit tests. | Git |
| Phase 3, smart search (#161, `adea0e1`, 2026-03-08): `/smart-search` with category, entity and confidence filters, the ChromaDB `where` clause (`search.py`, `test_build_where_clause.py`), `/search-by-entity`, `/categories`, the new `KnowledgeStoreClient` methods in the agent and their tests. | Git |
| Phase 6, embeddings (#162, `1d3e74a`, 2026-03-08): `paraphrase-MiniLM-L6-v2` to `BAAI/bge-base-en-v1.5` in `setup.py` and the Dockerfile, `scripts/migrate_embeddings.py`, `scripts/test_retrieval_quality.py`. The size figure of the plan (438 MB, 768 dimensions) is the plan's, not measured here. | Git |

### Technology watch and benchmarks

Six commits on 2026-04-24 (Git): the adoption, upgrade and rejection log, the research process note, the technical-sources list, the POC readme, and the POCs ChromaDB vs Qdrant and RabbitMQ vs Redis Streams with their benchmarks. The page of 2026-10-12 (`3ea2ddf`) is the file this document replaces.

### Observability, performance, community

The old file also credited Matheus with the observability stack (Prometheus, Grafana, Jaeger, dashboards, metrics for the three services, its documentation), the benchmarks and load tests (RabbitMQ throughput, RAG latency, heartbeat overhead, database queries) and community outreach. Git does not support these for him:

- Observability: the MAS tracing and Prometheus metrics are Noah's (`4ce2f45`, `4f1ac5c`, 2025-12-08); the Loki, Alloy and Tempo stack and the agent and Knowledge Store metrics are Loup's. Jaeger was in the sprint plan but was never deployed; the repo runs Tempo (`src/infra/docker-compose.yml`, `docs/eip/code-vs-docs-audit.md`).
- Benchmarks and load tests: the tasks are Sprint 3, items 3.9 and 3.10, of the sprint plan (`docs/archive/sprints/sprint_plan_improved.md` on `archive/Year_2025-2026`), which gives work to components, not people. The scripts in `scripts/perf` and the first commit `987c60c` are Loup's. Matheus's own benchmarks are the two POCs above.
- Community outreach: the posts and issues #55 and #57 are Noah's. `[TO CONFIRM (Loup)]` what Matheus did (networking to find contributors, "Ongoing" in his old file): no commit, issue or pull request records it.

## External contributors

People outside the team who contributed under the Horus Contributor Agreement, under the name they chose, with the first version that includes their work.

None yet.
