# Contributors

Everyone whose work is part of Horus, and who made what. This is the one document for it: it replaces `CONTRIBUTORS.md` as a short table, `docs/who-made-what-matheus.md` and `docs/who-made-what-noah.md`. How contributions are accepted: [CONTRIBUTING.md](CONTRIBUTING.md).

## How to read this document

Each line says where it comes from:

- **Git** means we checked it in the history: a commit authored by the person, a `Co-authored-by` line, a pull request or an issue assigned to them. The sources are this repository (all branches) and the school repository's closed and merged pull requests (read only).
- **Inferred** means the evidence points there but does not prove it, for example a co-author line on a large merge.
- **Own record** means the maintainer's own account, kept from the earlier who-made-what files. Early work often reached the shared branches through merges made under another account, so a line of an own record is not always visible under the person's name. It is kept as written unless the evidence shows someone else did it, in which case both are credited with the source.
- `[TO CONFIRM (Loup)]` is kept only where nothing in the repositories records the work.

How the history reads. The repository starts on 2025-05-18. In this repository the old work lives on the branches `archive/Year_2025-2026`, `merge/sprint1-into-archive`, `NPU-Acceleration_Research` and `pre-release-fix`; on `main` it appears as large merges authored by Loup: `f4c2fd4` (2025-08-16, the MVP base), `1f3a203` (2026-01-21, pull request #110 of the school repository, 295 files) and `1690ee3` (2026-04-06, #189, 212 files). Each lists Noah and Matheus in `Co-authored-by` lines (`1690ee3` lists Loup too). The school repository (EpitechPromo2027/G-EIP-600-BAR-6-1-eip-loup.marquez) keeps the commits of every pull request one by one, with their real authors. Those pull request commit lists are the main evidence below. "School PR #n" means a pull request there; "#n" alone in a work item means a pull request or issue of Horus-EIP/horus.

## Co-authors and maintainers

They have built Horus together since May 2025, as their Epitech final-year project (EIP, Epitech Barcelona, class of 2027). Git agrees on the start: the first commit is dated 2025-05-18.

| Name | GitHub | Main work |
|---|---|---|
| Loup Marquez-Luttringer | @LoupMr | Project lead. Agent service and RAG pipeline, CPU and GPU inference, installer and desktop app, CI, the low-end hardware plan |
| Noah Gibelli | @noahgib06 | The first orchestrator (MAS): LLM task decomposition and routing, users, conversations and permissions, database and migrations, RabbitMQ, metrics and tracing |
| Matheus Lopez | @MatheusFreixo | The first web client, knowledge-store document model, smart search and embedding upgrade, technology benchmarks |

### Counts (checked 2026-11-11)

School repository, 33 closed and merged pull requests, 456 distinct commits in their commit lists (a commit shared by several pull requests is counted once):

| | Loup | Noah | Matheus |
|---|---|---|---|
| Pull requests authored | 20 (19 merged, 1 closed) | 8 (4 merged: #101, #112, #173, #199; 4 closed unmerged: #74, #75, #106, #111) | 5 (all merged: #107, #160, #161, #162, #188) |
| Pull requests reviewed | 3 (#74 changes requested, #160 and #199 approved) | 0 | 0 |
| Commits authored | 302 | 73 | 81 |
| Commits with the person in a `Co-authored-by` line | 2 | 3 | 0 |
| Issues assigned (170 issues, 67 unassigned) | 33 | 45 | 25 |

Commits authored per month in those pull requests (a count of work dated by the commit, not by the merge):

| Month | Loup | Noah | Matheus |
|---|---|---|---|
| 2025-08 | 1 | 0 | 0 |
| 2025-09 | 5 | 7 | 0 |
| 2025-10 | 0 | 4 | 4 |
| 2025-11 | 5 | 22 | 14 |
| 2025-12 | 3 | 15 | 25 |
| 2026-01 | 14 | 12 | 0 |
| 2026-02 | 2 | 0 | 8 |
| 2026-03 | 13 | 2 | 23 |
| 2026-04 | 32 | 1 | 7 |
| 2026-05 to 2026-07 | 25 | 0 | 0 |
| 2026-09 | 14 | 2 | 0 |
| 2026-10 | 188 | 8 | 0 |

Loup's October 2026 figure is the 0.1.2 release work carried by the sprint pull requests (#200 to #203). The reviewers of the school pull requests are few: apart from Loup's three reviews, only the Copilot review bot commented (#44, #110). Horus-EIP/horus, from 2026-10-13: merged pull requests Loup 6, Noah 12, Matheus 0; Matheus has three open pull requests under review (#67, #68, #73) and five issues assigned to him (#4, #17, #18, #23, #44).

This repository, commits that changed files in each folder, all branches (the large merges are counted under Loup, so the school repository table above is the fairer one for the first year):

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

## Loup Marquez-Luttringer (@LoupMr)

Project lead. 302 commits in the school pull requests and 319 on the branches of this repository (the two sets overlap), and the author of all the large merges above.

| Area | What | Evidence |
|---|---|---|
| Repository and MVP base | Started the repository and added the MVP base and the service layout. | Git: `0ffa2ad` (2025-05-18), `f4c2fd4` (2025-08-16), school PR #44 |
| Agent service and RAG pipeline | `src/services/agent` has 61 commits by Loup, 6 by Noah and 1 by Matheus (formatting only); first commit 2025-08-16. The utility tool framework and RAG integration (school PR #81, #108), structured logging, metrics and correlation ids in the agent (`4b809b2a`, 2026-01-12). Shorter prompts and token streaming on CPU (B-89, #36) and lean agent definitions (B-99, #38). | Git |
| CPU and GPU inference | The model benchmarks of 2026-10-05 to 10-09 (22 commits in `benchmarks/`, all Loup); the CPU baseline and decision (B-91, #37); profiles on the new runtime and the AVX2 warning (B-100, #31); memory limit per container and one generation at a time (B-88, #33); GPU image hygiene (B-126, #24). The NPU and integrated-GPU research (school PR #197, branch `NPU-Acceleration_Research`, 2026-09). | Git |
| Low-end hardware plan | ADR-006, machines under 16 GB, with B-91 (#37) and B-100 (#31). | Git |
| Installer and desktop app | `installer`: 49 commits by Loup (2026-09-01 to 2026-10-09), against 19 by Noah, who started there on 2026-10-14; `desktop`: 8 against 6. Prebuilt signed images (B-66, #30), release 0.1.2 (B-47, #26). | Git |
| CI | Loup wrote the first CI and the CI layout from 2025-08-16 (`56a1534`, `0371d04`). Noah set up the tested CI on 2025-11-30 (`1608682`, `c5c8d64`) and rebuilt it in 2026-10 (`d0e4fa7`, `2364f18`). Matheus added the web client job and the Ruff format check (`283b1ec`, `ebeec8a`). All three worked on CI, in different phases. | Git |
| Observability stack | The Loki, Grafana Alloy and Tempo stack in `src/infra/observability` (7 commits, 2026-06-16 to 2026-10-09); the agent and Knowledge Store metrics and tracing modules (first in `1f3a203`); the Grafana screenshots of 2026-05-31. | Git |
| Performance and load tests | `scripts/perf` (benchmarks, Locust load test, resilience script): 15 commits by Loup from 2026-05-31; `987c60c` (2026-01-20) adds the first benchmarks and load tests. | Git |
| Reviews | Reviewed three school pull requests (#74, #160, #199) and, in Horus-EIP/horus, the pull requests of the other two maintainers. | Git |
| Benchmark kit | Created the bench kit as an Apache-2.0 package and joined its public repository's history. | Git: `b8c6c39` (2026-10-08); pull requests #1, #2 |
| Organisation and documents | Org setup, CI on main, templates (#1); ADR-004 (#46); README (#48, B-31); CONTRIBUTING.md (#49, B-32); CI and branch model (#53, B-34); the validation, logging and retry rule docs (#74, #75, #76). | Git |
| First `CONTRIBUTORS.md` | The contributors table. | Git: `6054b3b` (2026-10-07) |
| Community and outreach | Created the outreach log and the Tech Watch scaffolding (`docs/eip/community*`: 2 commits, 2026-05-31 and 2026-09-24; `docs/tech-watch`: 3 commits, 2026-10-05 to 10-07). The posts themselves are Noah's. | Git |

## Noah Gibelli (@noahgib06)

Source: the former `docs/who-made-what-noah.md`, checked against his 73 commits in the school pull requests (2025-09-19 to 2026-10), his 196 commits on the branches of this repository, 45 issues assigned to him and 12 merged Horus-EIP pull requests. His school pull requests #74, #75, #106 and #111 were closed without merging; their commits reached the shared branch through #101, #110 and the merges that followed.

| Area | What | Dates | Evidence |
|---|---|---|---|
| AI and orchestration | LLM task decomposition and routing to the right agents (`96b7dc3`, 2025-09-19, school PR #110); user registration (`9089efd`); several conversations per user with Redis (`c3b542f`); the Agents and Tasks tables replacing hard-coded dictionaries (`1d2d1ef`, 2025-11-18); the `ResearcherAgent`, `AnalystAgent` and `WriterAgent` with an agent type enum (`e17ee9a7`, 2026-03-11, school PR #173; issues #167 to #172); the `ContentAnalyzer` and `DocumentChunker` of the RAG data extraction (2026-01-28, school PR #163); graceful task cancellation (school PR #112, merged 2026-01-29); the collaborative-task decomposition (issues #191 to #198 assigned to him). | Sep 2025 to Apr 2026 | Git |
| Backend and security | Redis-backed websocket session check (`415607b`, 2025-11-17), granular route permissions (`614a9f7`, 2025-12-01), agent authentication (school PR #101, merged 2025-12-06), Alembic migrations (`24d994f`, 2025-11-18), PostgreSQL in Compose (`4a1996e`, 2025-11-15). Later: per-agent least-privilege accounts (#52), 403 instead of 404 (#59), agents cannot fail others' tasks (#60). | Sep to Dec 2025 | Git |
| Infra, queuing and observability | RabbitMQ class with exponential retry and tests (`8a7d34e`, 2025-11-22); CI setup (`1608682`, 2025-11-30); OpenTelemetry tracing of agents, tasks and queue (`4ce2f45`) and Prometheus Instrumentator metrics (`4f1ac5c`), both on 2025-12-08, in the MAS (issues #103, #104 assigned to him). The start in "Aug 2025" is the co-author line on the MVP base (`f4c2fd4`, 2025-08-16); his first commit under his own name is 2025-09-19. | Aug 2025 to Jan 2026 | Git |
| Quality, research and docs | Research papers on the architecture, the LLM implementation, agent management, observability and the security process (`0843deb`, `c3672a8`, `18d1f03`, 2025-10-27 to 10-30); unit and integration tests and the architecture docs (`06e73c2`, 2025-11-29); "raise service coverage above 70" (`ea8c95f`, 2026-04-14); the ADRs for ChromaDB, FastAPI and RabbitMQ and the final comparative tech brief (2026-04-14, 2026-04-24); the validation and error-handling rules (school PR #199, 2026-10-12); bandit in CI (#47), mypy (#61), the correlation-id middleware (#54). | Sep 2025 to Oct 2026 | Git |
| Community and outreach | Outreach research (#55), posts to five communities (#56), clean-up of the log and live posts (#58, #57): `docs/eip/community*` has 15 commits by Noah, 2026-10-02 to 2026-10-26. | Sep to Oct 2026 | Git |

Other merged pull requests (Git): #62 a missing `src/infra/.env` is no longer silently regenerated, #63 LAN access, #64 desktop release off Node.js 20, #65 release hygiene (GPL source bundle, apt versions, GPU images built once); the licence key and licence texts (B-13 #9, B-129 #10) are assigned to him.

## Matheus Lopez (@MatheusFreixo)

Source: the former `docs/who-made-what-matheus.md`, checked in the school repository. There his five pull requests (#107, #160, #161, #162, #188) hold 81 of his commits, 2025-10-27 to 2026-04, and 25 issues are assigned to him. In this repository only 17 of his commits are visible, because the pull requests were squashed into one commit each when the old branches were joined (`2e2dca5`, `0daef6f`, `adea0e1`, `1d3e74a`, `88b9e82`). He is also a `Co-authored-by` on the three large merges.

### Web client (school PRs #107 and #188)

| What | Evidence |
|---|---|
| The web client, Sprint 1 and 2 (school PR #107, merged 2025-12-11, 42 commits from 2025-10-27): navigation bar, shadcn components, login and register pages, authentication context, token storage and refresh, protected routes, centralized config and `.env.local.example`, a typed API client with error handling and retry, `chatApi`, notification context and toasts, error boundary, the WebSocket hook, custom 404 and 500 pages, loading states and a mobile hook, the admin dashboards for users and roles (issues #85 to #87, #89 to #91 and #97 to #99 assigned to him), the chat page. The first dashboard, Knowledge Store page and Dockerfiles come from the MVP base (`f4c2fd4`, Matheus a co-author). | Git (#107); Inferred for the MVP-base parts |
| Frontend tests: Jest and React Testing Library were set up (`7cf6dfdf`, 2025-12-02) with tests for the API client, auth, user API, error boundary, notifications and the WebSocket hook (issue #97). The web client now runs them with Vitest (`package.json`, `vitest.config.ts`), moved later. | Git |
| Multi-agent UI (school PR #188, `88b9e82`, merged 2026-04-06, 12 commits): agent type badge, collaboration view scaffold on mock data, badges on the admin agents page, subtask tree, agent message flow timeline, delegation chain visualization. | Git |
| Later, in Horus-EIP/horus: ESLint fixes (#4, `cf10893`), the web client job in CI (B-40, #17, `283b1ec`), Ruff format check in CI (B-41, #18, `ebeec8a`, `01daecc`), MAS intent prompt: remove the legacy intent routing (B-136, #44, `6b9e51a`); open pull requests #67, #68 and #73. | Git |

### Knowledge Store

| What | Evidence |
|---|---|
| The Knowledge Store service (FastAPI, upload, ingestion of PDF, DOCX and scanned PDF with `pdfplumber`, `python-docx`, `pdf2image` and `pytesseract`, ChromaDB, the `paraphrase-MiniLM-L6-v2` embeddings, text insertion, query and delete endpoints, the dependencies, Docker). | Own record; the service first appears in the MVP base `f4c2fd4` (2025-08-16), where Matheus is a co-author, with no separate commit visible. The extractors are listed in `src/services/knowledge-store/README.md` |
| Phase 1, document model (school PR #160, merged 2026-03-07, issues #146 to #149): `DocumentModel` with automatic metadata, user category and tags, chunking fields; an `EntityModel`; `store_file()` stores the metadata; `query_with_filters()`; the endpoints take filters; unit tests. | Git |
| Phase 3, smart search (school PR #161, `adea0e1`, issues #150 to #154): `/smart-search` with category, entity and confidence filters, the ChromaDB `where` clause, `/search-by-entity`, `/categories`, the new `KnowledgeStoreClient` methods in the agent and their tests. | Git |
| Phase 6, embeddings (school PR #162, `1d3e74a`, issues #155 to #159): `paraphrase-MiniLM-L6-v2` to `BAAI/bge-base-en-v1.5` in `setup.py` and the Dockerfile, the migration script, the retrieval-quality test script, the `.dockerignore` and compose port of the service. The size figure of the plan (438 MB, 768 dimensions) is the plan's, not measured here. | Git |

### Technology watch and benchmarks

Six commits on 2026-04-24 (Git): the adoption, upgrade and rejection log, the research process note, the technical-sources list, the POC readme, and the POCs ChromaDB vs Qdrant and RabbitMQ vs Redis Streams with their benchmarks. The page of 2026-10-12 (`3ea2ddf`) is the file this document replaces.

### Observability, performance, community

From Matheus's own record: the observability stack (Prometheus, Grafana, tracing, dashboards, metrics for the three services, its documentation), the benchmarks and load tests (RabbitMQ throughput, RAG latency, heartbeat overhead, database queries) and community outreach. What the repositories show:

- Observability: the school issue "Add observability services to docker-compose.yml" (#109, Prometheus, Grafana and trace collection, scraping the MAS, the agent and the Knowledge Store) was assigned to Matheus and closed on 2026-01-21, the day of the first-semester merge (#110). The commit that implemented it is not separately visible under his name. Others worked on the same area, so it is shared: Noah wrote the MAS tracing and Prometheus metrics (`4ce2f45`, `4f1ac5c`, 2025-12-08, issues #103, #104), Loup the agent logging and metrics (`4b809b2a`, 2026-01-12) and later the Loki, Alloy and Tempo stack. The compose services that exist today are Tempo and Loki, not Jaeger (`src/infra/docker-compose.yml`, `docs/eip/code-vs-docs-audit.md`).
- Benchmarks and load tests: from Matheus's own record; not separately visible in git, where early work often landed in shared merges under another account. The tasks are Sprint 3, items 3.9 and 3.10, of the sprint plan (`docs/archive/sprints/sprint_plan_improved.md` on `archive/Year_2025-2026`), which gives work to components, not people; the scripts in `scripts/perf` and the first commit `987c60c` are Loup's, so credit both. Matheus's benchmarks under his own name are the two POCs above.
- Community outreach (networking to find contributors, "Ongoing" in his old file): `[TO CONFIRM (Loup)]` no commit, issue or pull request in either repository records it. The posts and issues #55 and #57 are Noah's.

## External contributors

People outside the team who contributed under the Horus Contributor Agreement, under the name they chose, with the first version that includes their work.

None yet.
