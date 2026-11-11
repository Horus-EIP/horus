# Contributors

Everyone whose work is part of Horus, and who made what. This is the one document for it: it replaces `CONTRIBUTORS.md` as a short table, `docs/who-made-what-matheus.md` and `docs/who-made-what-noah.md`. How contributions are accepted: [CONTRIBUTING.md](CONTRIBUTING.md).

## How to read this document

The Git history cannot show alone who made what, so each line says where it comes from:

- **Git** means we checked it in the repository: the commit author or the merged pull request (`git log`, `gh pr list -R Horus-EIP/horus --state merged`).
- **Stated** means the maintainer's own account, kept from the earlier files. The Git history does not prove it, because the first months of work came into this repository as three large merges under one account: `f4c2fd4` (2025-08-16, the MVP base), `1f3a203` (2026-01-21, pull request #110, "First Semester Review", 295 files) and `1690ee3` (2026-04-06, pull request #189, "Semester 2", 212 files). All three are authored by Loup. Work before them is not attributable per person from Git.
- `[TO CONFIRM (Loup)]` marks what we could not check and a maintainer must confirm or correct.

Commits counted on 2026-11-11 on `main` (merge commits left out; one person can appear under several names and emails, which are grouped here): Loup 217, Noah 123, Matheus 7.

## Co-authors and maintainers

They have built Horus together since May 2025, as their Epitech final-year project (EIP, Epitech Barcelona, class of 2027). Git agrees on the start: the first commit is dated 2025-05-18.

| Name | GitHub | Main work |
|---|---|---|
| Loup Marquez-Luttringer | @LoupMr | Project lead. Agent service and RAG pipeline, CPU and GPU inference, installer and desktop app, CI, the low-end hardware plan |
| Noah Gibelli | @noahgib06 | The first orchestrator (MAS): LLM task decomposition and routing, users, conversations and permissions, database and migrations, RabbitMQ, metrics and tracing |
| Matheus Lopez | @MatheusFreixo | The first web client, knowledge-store document model, smart search and embedding upgrade, technology benchmarks |

Who touched which part since the history began (number of commits that changed files in the folder, Git):

| Folder | Loup | Noah | Matheus |
|---|---|---|---|
| `src/services/agent` | 34 | 3 | 0 |
| `src/services/mas` | 46 | 34 | 0 |
| `src/services/web-client` | 38 | 2 | 0 |
| `src/services/knowledge-store` | 30 | 3 | 0 |
| `src/infra` | 38 | 7 | 0 |
| `installer` | 45 | 14 | 0 |
| `desktop` | 7 | 3 | 0 |
| `.github` | 33 | 32 | 0 |
| `docs/tech-watch` | 3 | 0 | 6 |

Read the zeros for Matheus with the rule above: his web client and knowledge-store work is in the three large merges, committed under Loup's account, not under his name. `[TO CONFIRM (Loup)]` which of the commits and merges before 2026-04-24 carry Matheus's and Noah's work, so this table can be corrected.

Pull requests merged in Horus-EIP/horus (Git): Loup 6 (#1, #2, #46, #48, #49, #53), Noah 12 (listed below), Matheus 0.

## Loup Marquez-Luttringer (@LoupMr)

Project lead. Stated main work: agent service and RAG pipeline, CPU and GPU inference, installer and desktop app, CI, the low-end hardware plan.

| Area | What | Evidence |
|---|---|---|
| Repository and MVP base | Started the repository (2025-05-18) and added the MVP base and service layout (2025-08-16). | Git: `0ffa2ad`, `f4c2fd4` |
| Agent service and RAG pipeline | `src/services/agent`: 34 commits, against 3 by Noah and none by Matheus. | Git (folder history) and stated |
| CPU and GPU inference, low-end hardware plan | Stated main work. The benchmark files in `benchmarks/` and the low-RAM decision record (ADR-006) are in the repository. | Stated; `[TO CONFIRM (Loup)]` exact scope and dates |
| Installer and desktop app | `installer`: 45 commits against 14 by Noah; `desktop`: 7 against 3. | Git (folder history) and stated |
| CI | Shares `.github` with Noah (33 commits against 32). Noah's file also claims CI setup, so both did CI. | Git; `[TO CONFIRM (Loup)]` who built what in CI |
| Benchmark kit as a separate Apache-2.0 package | Created it and its community files, and joined its public repository's history. | Git: `b8c6c39` (2026-10-08); pull requests #1, #2 |
| Organisation and documents | Org setup, CI on main, contributing templates, team docs moved out (#1); ADR-004, closed source except the bench kit (#46); README screenshots, web client on 127.0.0.1 and mock-mode requirements (#48, B-31); CONTRIBUTING.md, how we decide (#49, B-32); CI and branch model (#53, B-34). | Git: merged pull requests, 2025-10-13 to 2026-10-26 |
| `CONTRIBUTORS.md` first version | Wrote the contributors table (the file this document replaces). | Git: `6054b3b` (2026-10-07) |
| Community and outreach | Not in the earlier files for Loup. `[TO CONFIRM (Loup)]` whether to add it. | none |

`[TO CONFIRM (Loup)]` Loup had no who-made-what page before this one. Add the detail you want the jury to read (for example, the dates of the agent service and the installer).

## Noah Gibelli (@noahgib06)

Source: the former `docs/who-made-what-noah.md`, with the table of dates kept as stated. The dates are Noah's own, and the repository's first commit by Noah is dated 2025-10-27, so earlier dates cannot be checked in Git.

| Area | What | Dates (stated) | Status | Evidence |
|---|---|---|---|---|
| AI and orchestration | Multi-agent orchestration, LLM task decomposition, specialized agents (Researcher, Analyst, Writer), and RAG data extraction tools. | Sep 2025 to Apr 2026 | Done | Stated. Git: 34 commits in `src/services/mas`, the oldest dated 2026-10-14 |
| Backend and security | Authentication, granular RBAC permissions, PostgreSQL integration with Alembic, and Redis-backed secure websockets. | Sep to Dec 2025 | Done | Stated. Git: the permission fixes below (#52, #59, #60); the rest is not checked in Git |
| Infra, message queuing and observability | RabbitMQ with retries, Docker Compose configuration, CI setup, OpenTelemetry tracing, and Prometheus metrics. | Aug 2025 to Jan 2026 | Done | Stated. Git: 32 commits in `.github`, 7 in `src/infra`. `[TO CONFIRM (Loup)]` Aug 2025, because the first Noah commit is 2025-10-27 |
| Quality, research and docs | Unit and integration testing (coverage above 70%), and documentation based on the architecture implemented. | Sep 2025 to Oct 2026 | Done | Stated. `[TO CONFIRM (Loup)]` the 70% figure; the coverage gate is in `.github/workflows/ci.yml` and TESTING.md |
| Community and outreach | Networking to find new contributors. | Sep to Oct 2026 | Ongoing | Git: outreach posts in `docs/eip/community-outreach.md` (#56, #58) |

Pull requests merged in Horus-EIP/horus (Git):

- #47 Bandit security scan in CI
- #52 Agents log in to the MAS with their own least-privilege account, not the admin
- #54 Correlation id middleware fix
- #56 New community-outreach posts to five communities
- #58 Clean up the outreach log and the live posts
- #59 Conversation routes answer 403, not 404, so other users cannot learn that a conversation exists
- #60 Agents can no longer fail other workers' tasks; plain users no longer see everyone's queue counts
- #61 Type checking (mypy) on the new auth code, non-blocking first
- #62 A missing `src/infra/.env` is no longer silently regenerated with new secrets
- #63 LAN access that works when the web bind opens the web client
- #64 Desktop build: move the desktop release workflow off Node.js 20
- #65 Release hygiene: GPL source bundle, apt versions, GPU images built once

Also by Noah (Git, 2026-09-26): the former who-made-what page, and the ADRs for ChromaDB, FastAPI and RabbitMQ and the final comparative tech brief (2026-04-14 and 2026-04-24).

## Matheus Lopez (@MatheusFreixo)

Source: the former `docs/who-made-what-matheus.md`. Its tasks were written from the sprint plans and from Matheus's own list, so unless a line says Git, it is **stated**, not checked in Git (see "How to read this document"). Every line was marked "Completed" in the old file, except the last, which was marked "Ongoing".

What Git shows under his own name: 7 commits, 2026-04-24 (the technology watch) and 2026-10-12 (his who-made-what page):

- the technology adoption, upgrade and rejection log, the research process note, the technical-sources list, and the POC readme (`docs/tech-watch`);
- the benchmark and readme for the POC "ChromaDB vs Qdrant", and for the POC "RabbitMQ vs Redis Streams".

### Knowledge Store

| What | Evidence |
|---|---|
| FastAPI Knowledge Store service and its API structure: `/docs` Swagger UI, service metadata, CORS configuration and HTTP exception handling. | Stated; the service exists in `src/services/knowledge-store` |
| File upload and deletion endpoints, with document storage and document IDs, titles and content. | Stated |
| Document ingestion for PDF, DOCX and image or scanned-PDF input. PDF text extraction with `pdfplumber`, DOCX extraction with `python-docx` (paragraphs and tables), OCR with `pdf2image` and `pytesseract`. | Stated; the extractors are listed in `src/services/knowledge-store/README.md` |
| Text insertion, semantic querying and document deletion endpoints, with handling of invalid input, query errors and missing results or documents. | Stated |
| ChromaDB persistent storage and a `SentenceTransformer` embedding model (`paraphrase-MiniLM-L6-v2`) for embeddings and semantic retrieval. Query results include documents, metadata and distances. | Stated. The code today uses `BAAI/bge-base-en-v1.5` (the upgrade below), checked in `src/services/knowledge-store/Dockerfile` |
| The service dependencies for FastAPI, Uvicorn, ChromaDB, Sentence Transformers, PDF and DOCX extraction, and OCR. | Stated |
| Dockerized the Knowledge Store and the web client. | Stated |

### RAG and agentic improvements (assigned in the sprint plan)

| What | Evidence |
|---|---|
| Phase 1, document model: extend `DocumentModel` with automatic metadata (`auto_category`, `auto_type`, `auto_summary`, entities, topics, confidence score, analysis timestamp), user category and tags, and chunking fields (`chunk_count`, `is_chunk`, `parent_id`, `chunk_index`). | Assigned; old file says Completed. `[TO CONFIRM (Loup)]` |
| An `EntityModel` for structured people, company, amount and date data; `store_file()` stores the metadata in ChromaDB; `query_with_filters()`; updated API schemas; unit tests. | Assigned; old file says Completed. `[TO CONFIRM (Loup)]` |
| Phase 3, smart search API: `/smart-search` with query, category, entity and minimum-confidence filters; the ChromaDB `where` clause; `/search-by-entity` and `/categories` with category counts. | Assigned. Git: `/smart-search` and `/search-by-entity` exist in `knowledge_store_client.py` and the service readme; who wrote them `[TO CONFIRM (Loup)]` |
| Agent integration: new methods in the agent's `KnowledgeStoreClient`, and API tests for smart search, entity search and categories. | Assigned. Git: the client has the methods; author `[TO CONFIRM (Loup)]` |
| Phase 6, embeddings: research the embedding models, upgrade the model in `setup.py`, write `scripts/migrate_embeddings.py`, update the Dockerfile, and test retrieval quality. The plan recommended `BAAI/bge-base-en-v1.5` (438 MB, 768 dimensions). | Assigned. Git: the Dockerfile uses `bge-base-en-v1.5` today; author `[TO CONFIRM (Loup)]` |
| Testing and compatibility checklist: `DocumentModel` validation, ChromaDB metadata storage, filtered smart search, entity search, embedding model loading, backward compatibility with existing documents, and retrieval-quality validation. | Assigned; old file says Completed. `[TO CONFIRM (Loup)]` |

### Web client

| What | Evidence |
|---|---|
| The initial web client: main dashboard, Knowledge Store page and agent chat page; then an improved dashboard, navigation bar and Knowledge Store interface. | Stated |
| Login and registration pages; authentication UI flows with authentication state and context, token storage, protected routes, redirects when not signed in, and token refresh. (The old file listed the login and registration pages twice, as two tasks; they are one here.) | Stated |
| The Next.js dashboard chat: real-time agent responses over WebSocket and the conversation-history display. | Stated |
| Centralized frontend configuration: MAS and WebSocket URLs, environment-based URLs, an example environment file and its documentation. | Stated |
| A reusable, typed API client for the MAS, with request and response types, shared TypeScript types, and consistent error handling and retry. | Stated |
| WebSocket reliability: reusable connection logic, reconnection with exponential backoff, connection-state feedback, friendly errors, and handling of messages during a disconnection. | Stated |
| Conversation history: loading states, readable timestamps, scroll to bottom, empty states and message status indicators. | Stated |
| Error handling and feedback: error boundaries, toast notifications, network and HTTP errors, retry for failed requests. | Stated |
| Loading and user experience: indicators and skeletons, disabled buttons during operations, duplicate-submission prevention, input validation and character limits, and responsive behaviour on mobile. | Stated |
| Consolidated TypeScript definitions for agents, conversations, messages, tasks, API payloads and WebSocket messages, with documented types. | Stated |
| Frontend component tests with React Testing Library covering the API client, WebSocket handling, error boundaries and notifications, meant to run in CI. The old file said Jest; the repository runs them with Vitest (`src/services/web-client/package.json`, `vitest.config.ts`), so Vitest is written here. | Stated; the tests exist in `src/services/web-client/__tests__` |
| Admin workflows in the dashboard: list and edit users, assign roles, manage roles and permissions, and restrict the admin pages to administrators. | Stated |

### Multi-agent interface (assigned, first with mock data)

| What | Evidence |
|---|---|
| Visual indicators, icons and badges for agent specializations (Researcher, Analyst, Writer), using mock agent types; the admin agents page shows the badges. | Assigned; old file says Completed. `[TO CONFIRM (Loup)]` |
| A collaboration-view scaffold on mock data, ready to take real API data. | Assigned; `[TO CONFIRM (Loup)]` |
| A subtask-tree component for the task decomposition in the task details. | Assigned; `[TO CONFIRM (Loup)]` |
| A timeline of agent-to-agent messages. | Assigned; `[TO CONFIRM (Loup)]` |
| A visualization of delegation chains and hand-offs between agents. | Assigned; `[TO CONFIRM (Loup)]` |

### Observability, performance and tests

| What | Evidence |
|---|---|
| An observability stack with Prometheus and dashboards, service metrics for the MAS, the agent and the Knowledge Store, and its documentation (how to reach the dashboards, query Prometheus, find traces, key metrics and alerting recommendations). The old file named Jaeger for tracing; the repository deploys Tempo (`src/infra/docker-compose.yml`, `docs/eip/code-vs-docs-audit.md`), so Tempo is meant. | Stated. `[TO CONFIRM (Loup)]` Noah's list also claims Prometheus metrics and OpenTelemetry tracing, so who built which part |
| Performance benchmarks and load-test results: RabbitMQ throughput, RAG query-to-response latency, agent registration and heartbeat overhead, and database query performance. | Stated. Git: benchmark POCs under `docs/tech-watch/poc` by Matheus (the two POCs above only) |
| Technology benchmarks and the technology watch (ChromaDB vs Qdrant, RabbitMQ vs Redis Streams, research notes, sources, adoption log). | Git: 6 commits, 2026-04-24 |

### Community and outreach

Networking to find potential contributors. Ongoing (stated). Noah's page claims the same work, so it is shared; the posts in the repository are by Noah (#56, #58). `[TO CONFIRM (Loup)]` what Matheus did and where it is recorded.

## External contributors

People outside the team who contributed under the Horus Contributor Agreement, under the name they chose, with the first version that includes their work.

None yet.
