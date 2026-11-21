# Integration checks

Checks that go beyond one service. CI does not run them ([TESTING.md](../../TESTING.md), section 7); run them by hand before a merge that touches several services, and before a release.

```bash
python3 -m pytest scripts/integration-checks/ -v                          # everything: needs the live stack
python3 -m pytest scripts/integration-checks/ -v -m "not requires_stack"  # the hermetic checks only
python3 -m pytest scripts/integration-checks/test_mas_integration.py -v   # one file
```

Run from the repository root, in a venv with the MAS and agent requirements and their `requirements-test.txt` (as for `tests/`). No `PYTHONPATH` is needed: `conftest.py` puts the right service on `sys.path`.

## Two kinds of checks

| Kind | Marker | What it needs | Without a stack |
|---|---|---|---|
| **Live** | `requires_stack` | MAS on `:8000`, the knowledge store on `:8080`, a worker agent, Postgres, RabbitMQ, Redis | Each fails with the reason (never skipped) |
| **Hermetic** | none | Nothing: MAS or agent code runs in this process (`TEST_MODE=1`, in-memory SQLite), collaborators mocked | Runs |

The file name says which service a hermetic check imports: `test_mas_*` imports MAS (`src/services/mas`), `test_agent_*` the agent (`src/services/agent/app`). Both services have a top-level `core` package, so `conftest.py` keeps only the current file's service on `sys.path` and swaps their modules between files.

| File | Kind | What it proves |
|---|---|---|
| `test_mas_integration.py` | live | Agents, conversation, task routed to a worker and completed; an agent the task is not assigned to is refused; the chat WebSocket accepts the owner's token and not a bad one |
| `test_mas_task_workflow.py` | live | A task through queue, routing, worker and result, followed on the WebSocket (`task_status`, `task_complete`), and the conversation history |
| `test_mas_beta_integration.py` | live | The 24 beta success criteria (F1-F24) over HTTP, documents included (upload, list, search, delete with no phantom result) |
| `test_mas_task_cancellation.py` | live | Cancelling a task, its status, and a refused second cancellation |
| `test_mas_agent_heartbeat.py` | live | Agent registration and heartbeat; the agent is listed active |
| `test_mas_observability.py` | live | `/metrics` (process and `mas_*` metrics) and `/rabbitmq/heartbeat` |
| `test_mas_db_models.py` | live | Task, TaskResult, subtasks and their relationships in the stack's real Postgres |
| `test_ks_client_scenarios.py` | live | Knowledge store: raw documents, file upload, list, search, `DELETE /{doc_id}`, `/upload` |
| `test_mas_beta_criteria.py` | hermetic | F1-F24 against the MAS routers in-process, with a valid licence state (F12-F15 and F22 are live only) |
| `test_mas_agents_persistence.py`, `test_mas_agent_status_updates.py`, `test_mas_agent_controller.py` | hermetic | Agent registry, status updates, heartbeat monitor |
| `test_mas_agent_communication.py`, `test_mas_conversations_persistence.py`, `test_mas_collaborative_workflow.py`, `test_mas_schemas_integration.py` | hermetic | Inter-agent messages, conversation storage, decomposition order, task schemas |
| `test_agent_delegation_integration.py`, `test_agent_delegation_handler.py`, `test_agent_csv_integration.py` | hermetic | ReAct delegation (`delegate` tool, results, depth limit, timeout, context chain), the delegation handler, CSV payment extraction |

`test_mas_collaborative_workflow.py::test_02` and `test_03` need torch and a GPU for MAS's in-process model, and skip without them. `ks-upload-script.py` is a manual script, not a test.

## Starting a stack for the checks

Use mock AI mode ([docs/mock-ai.md](../../docs/mock-ai.md)), as CI's `e2e-mock` job does: no model, no GPU, a few GB of memory. The live checks create and delete their own users, conversations, agents, tasks and documents, but some of them stay (a user, a task), so do not point them at a stack with data you care about.

A separate Compose project leaves your own install alone. From `src/infra/`, with every setting in the shell (Docker Compose takes a shell variable over `.env`):

```bash
cd src/infra
bash init-env.sh                         # only creates .env when it is missing
export COMPOSE_PROJECT_NAME=horus-it     # its own containers' volumes and images
export COMPOSE_FILE=docker-compose.yml:docker-compose.cpu.yml:docker-compose.mock.yml:docker-compose.monitoring-off.yml
export HORUS_MOCK_LATENCY_MS=0
# Only when your .env lacks them or uses "admin": MAS refuses to create these accounts.
export SUPER_USER_PASSWORD=$(openssl rand -hex 16) REDIS_PASSWORD=$(openssl rand -hex 24)
# Only when 5432/6379 are taken on the host (the containers keep their own ports).
export DB_PORT=55432 REDIS_PORT=56379
# A local test licence (scripts/generate_test_license.py), as e2e-mock does.
export HORUS_LICENSE_DIR=$(mktemp -d) && chmod 755 "$HORUS_LICENSE_DIR"   # outside the repository
docker compose build
docker compose up -d --wait --wait-timeout 900 mas
site_id=$(docker compose exec -T postgres sh -c 'psql -At -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT site_id FROM global_config WHERE id = 1"')
out=$(python ../../scripts/generate_test_license.py "$site_id" --out "$HORUS_LICENSE_DIR/licence.jws") && chmod 644 "$HORUS_LICENSE_DIR/licence.jws"   # MAS reads it as another user
export HORUS_LICENSE_MODE=test HORUS_LICENSE_KID=horus-test-v1
export HORUS_LICENSE_PUBKEY_HEX=$(printf '%s\n' "$out" | sed -n 's/^HORUS_LICENSE_PUBKEY_HEX=//p')
docker compose up -d --wait --wait-timeout 900    # returns once every service is healthy
cd ../..
python3 -m pytest scripts/integration-checks/ -v
```

The licence directory is outside the repository; delete it with the stack. The variables must stay exported in the shell that runs pytest: the checks read `SUPER_USER_PASSWORD` and `DB_PORT` from it before `src/infra/.env`.

## What keeps them off a stack you care about

The live checks write: they create, and mostly delete, users, conversations, agents, tasks and documents. Before the first one runs (before any fixture), `conftest.py` refuses the run when:

- `TEST_BASE_URL`, `TEST_KS_URL` or `TEST_DB_HOST` is not this machine (`localhost`, `127.0.0.1`, `::1`); `TEST_ALLOW_REMOTE_STACK=1` lifts it, for a remote test stack;
- MAS does not say mock AI mode at `/system/ai` (`mode: mock`, `simulated: true`). A working install runs a model, so a local-AI stack is refused; `TEST_ALLOW_REAL_AI_STACK=1` lifts it;
- MAS or the knowledge store does not answer `/health`, or there is no admin password.

`test_mas_db_models.py` writes to Postgres directly, so it also checks that the database on `TEST_DB_HOST:TEST_DB_PORT` holds the site ID of the MAS it probed (`/license/status`). Another project's Postgres on that port, or another Horus install's, is refused before any write.

The containers have fixed names (`mas`, `postgres`, ...): while your usual Horus stack runs, `docker compose up` of the `horus-it` project fails on the names instead of touching it.

## Settings

All optional. `conftest.py` reads them; a shell variable wins over `src/infra/.env`.

| Variable | Default | Used for |
|---|---|---|
| `TEST_BASE_URL` | `http://localhost:8000` | MAS |
| `TEST_WS_BASE_URL` | `TEST_BASE_URL` with `ws://` | The chat WebSocket |
| `TEST_KS_URL` | `http://localhost:8080` | The knowledge store |
| `TEST_ADMIN_USER` | `SUPER_USER_USERNAME`, else `admin` | Login of the live checks |
| `TEST_ADMIN_PASS` | `SUPER_USER_PASSWORD` | Its password |
| `TEST_DB_HOST`, `TEST_DB_PORT` | `127.0.0.1`, `DB_PORT` (else 5432) | `test_mas_db_models.py`; user, password and database come from `src/infra/.env` |
| `TEST_ALLOW_REMOTE_STACK` | unset | `1`: allow targets that are not this machine |
| `TEST_ALLOW_REAL_AI_STACK` | unset | `1`: allow a stack that is not in mock AI mode |

## When it fails

| Symptom | Cause and fix |
|---|---|
| `Refusing to run the live check: not reachable (...)` on every live check | The stack is down, or on other ports: start it, or set `TEST_BASE_URL` / `TEST_KS_URL`. To run the hermetic part only: `-m "not requires_stack"` |
| `Refusing ...: ... runs in 'local' AI mode` or `... not this machine` | The safety checks above: point the checks at a mock-AI test stack |
| `Postgres at ... is not this stack's database` / `belongs to site ...` | `TEST_DB_PORT` is not the stack's published port (`DB_PORT` of the shell that started it) |
| `Login as admin failed: 401` | `TEST_ADMIN_PASS` (or `SUPER_USER_PASSWORD`) is not the stack's admin password. MAS does not create the admin when the password is empty or `admin`: see `docker compose logs mas` |
| `redis` unhealthy, `dependency failed to start` | `REDIS_PASSWORD` is empty: the Valkey health check needs one |
| The agent stays `starting`, its log says `Registration failed ... 401` | No agent account: `SUPER_AGENT_PASSWORD` and `SUPER_USER_PASSWORD` are empty or default |
| Tasks fail at once, or `403`/`503` about the licence | No valid licence: see the licence steps above |
| `ModuleNotFoundError` for a service module | A file not named `test_mas_*` / `test_agent_*`, so conftest did not put its service on `sys.path` |
| A task check times out after 180 s | No worker agent registered: `docker compose logs agent` |

## Stopping

```bash
cd src/infra
COMPOSE_PROJECT_NAME=horus-it COMPOSE_FILE=docker-compose.yml:docker-compose.cpu.yml:docker-compose.mock.yml:docker-compose.monitoring-off.yml \
  docker compose down -v --remove-orphans     # -v deletes this project's volumes only
rm -rf "$HORUS_LICENSE_DIR"
```

Stop this project before starting your usual stack, and the reverse (fixed container names). `docker compose down` only removes containers and volumes labelled with this project's name; the images it built (`horus-it-*`) stay until `docker image rm`.
