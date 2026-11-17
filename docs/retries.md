# Retry rules

What Horus retries when a call fails, how many times, how long it waits, when it gives up and what the user sees. The tables describe the code on `main`; the [Rules](#rules) section at the end is a proposal.

"Backoff" is the wait between two attempts. "Doubling" means the wait is multiplied by two after each failure.

## Image pulls

| What is retried | Attempts | Backoff | Gives up | What the user sees | Where |
| --- | --- | --- | --- | --- | --- |
| `docker compose pull` by the installer, one image at a time | 3 per image | 15 s after the first failure, 30 s after the second (`PULL_BACKOFF_SECONDS * attempt`) | after the third failure; at once if the registry refuses access (for example `unauthorized` or `pull access denied`, the list `REFUSALS` in `installer/images.py`) | an install error, "N container image(s) could not be downloaded", with the images, the likely causes and the commands to try; an image already on the machine is used instead | `installer/horus_install.py`, `_pull_with_retries`, `pull_images` (`PULL_ATTEMPTS = 3`, `PULL_BACKOFF_SECONDS = 15`) |
| `docker compose up -d` when Docker cancels services because a dependency was still starting | 2 (one more `up` after waiting for the slow service to be healthy) | the time the slow service needs to become healthy | after the second `up` | "Docker gave up on a service that was still starting", then "Started on the second attempt", or an install error | `installer/horus_install.py`, `up_waiting_out_a_dependency_abort` |
| Images that `docker compose up` pulls on start (images not pulled before) | 1 | none | at once | Docker's own error | no retry in our code; the compose files set no `pull_policy` |

## RabbitMQ

| What is retried | Attempts | Backoff | Gives up | What the user sees | Where |
| --- | --- | --- | --- | --- | --- |
| MAS connecting to RabbitMQ (at start, and again whenever the connection or channel is closed) | 500 | 1 s, doubling, with no upper limit | after 500 failures, which in practice is never (the wait doubles each time) | nothing while it waits; the caller is blocked until the connection is back | `src/services/mas/core/rabbitmq_manager.py`, `RabbitMQ.connect` (`retries=500, delay=1.0`), called from `_ensure_connection` and from the lifespan in `core/app.py` |
| A MAS operation on RabbitMQ (publish, declare, queue depth) that fails with an AMQP error | 2 (reconnect, then run it once more) | the time `connect` needs | after the second failure, or if reconnecting fails | the error goes to the caller (for a task, see below) | `rabbitmq_manager.py`, `_execute_with_retry` |
| The MAS health check of RabbitMQ (`POST /rabbitmq/heartbeat`) | 1 | none | at once | 503 from the endpoint; the Docker health check of MAS uses it | `src/services/mas/core/rabbitmq_tool.py`, `check_rabbit_mq` (`RabbitMQ(retries=1, delay=0.1)`) |
| The agent's task consumer and agent-to-agent consumer reconnecting after the connection drops | unlimited | 2 s, doubling up to 30 s; back to 2 s after a session that stayed up 60 s | never, unless the error cannot be fixed by reconnecting (for example `AGENT_ID` not set) | nothing; tasks wait in the queue | `src/services/agent/app/agent_server/consumers.py`, `_run_consumer_supervisor` (`_CONSUMER_RECONNECT_BASE_DELAY = 2.0`, `_CONSUMER_RECONNECT_MAX_DELAY = 30.0`, `_CONSUMER_STABLE_SESSION_SECONDS = 60.0`) |
| A task message the agent could not claim because MAS did not confirm it | unlimited (the message goes back to the queue) | 5 s | never | nothing; the task waits | `consumers.py` (`_CLAIM_RETRY_SECONDS = 5.0`, `basic_nack(requeue=True)`) |
| A task waiting because the agent's work queue is full | unlimited | checks every 1 s | when the task is stopped | the task's position in the line | `src/services/mas/tasks/routes.py`, `_wait_for_room`; `src/services/mas/tasks/work_queue_line.py` (`BUSY_RETRY_INTERVAL_S = 1.0`) |

**When the broker is down,** a new task is stored first, then MAS tries to publish it. The publish waits inside `connect` until RabbitMQ is back. If the publish fails for good, the task fails with "The orchestrator could not hand this request to an agent: ..." (`_fail_task_tree` in `src/services/mas/tasks/routes.py`, called for example from `_wait_for_room_job`). Messages are published as persistent (`delivery_mode=2`) to durable queues, so a task already in the queue is kept across a broker restart.

## HTTP calls to the model server

The model server is vLLM (GPU profiles) or llama-server (CPU profile), reached through its OpenAI-compatible API.

| What is retried | Attempts | Backoff | Gives up | What the user sees | Where |
| --- | --- | --- | --- | --- | --- |
| MAS chat completion (routing, planning, review, final answer) | 1 | none | after `LLM_VLLM_TIMEOUT` seconds or on the first error | the task fails; a routing failure says "The orchestrator could not route this request: ..." | `src/services/mas/core/llm_setup.py`, `_post_chat_completion` (`urllib.request.urlopen(..., timeout=_vllm_timeout())`) |
| Agent chat completion (normal and streamed) | 1 | none | after `LLM_VLLM_TIMEOUT` seconds or on the first error | the task fails | `src/services/agent/app/ai_agents/decision_making_agent.py`, `_generate_vllm` and `_generate_vllm_streaming` (`requests.post(..., timeout=_vllm_timeout())`) |
| MAS asking the model server which model it serves (`GET /models`) | 1 | none | after 5 s or on the first error | nothing; MAS logs a warning | `src/services/mas/core/ai_mode.py`, `served_by` (`PROBE_TIMEOUT_SECONDS = 5.0`) |

**Timeout settings.** `LLM_VLLM_TIMEOUT` sets the timeout of one call, in seconds, for MAS and the agent. The code default is 120 (`_vllm_timeout` in both files). The installer writes 900 for the CPU profile, because llama-server answers one request at a time (`_cpu_common` in `installer/profiles.py`), and 120 for the mock profile (`_mock_settings`). The commented example is in `src/infra/.env.example`.

## HTTP calls to an embeddings server (optional)

Only when `MAS_EMBED_URL` (MAS) or `KNOWLEDGE_STORE_EMBED_URL` (knowledge store) is set. Both are empty by default; the services then compute embeddings themselves.

| What is retried | Attempts | Backoff | Gives up | What the user sees | Where |
| --- | --- | --- | --- | --- | --- |
| Waiting for the embeddings server when the service starts | as many as fit in 60 s | 2 s | 60 s after the start (`STARTUP_WAIT_SECONDS = 60.0`) | nothing directly; the start-up step raises `EmbeddingsUnavailable`. If the server answers but refuses the test request, MAS logs that skill matching and the router's embedding stage will fail | `wait_until_ready` in `src/services/mas/core/embeddings_client.py` and `src/services/knowledge-store/app/chroma_db/embeddings_client.py` (`RETRY_SECONDS = 2.0`); called from `mas/core/embedding_setup.py` and `knowledge-store/app/chroma_db/setup.py` |
| Each embeddings request after that | 1 | none | after 60 s (`TIMEOUT_SECONDS = 60.0`) or on the first error | the error goes to the caller | `embed_batch`, same files |

## HTTP calls to the knowledge store

MAS makes no HTTP call to the knowledge store: it passes file references to the agent, which fetches them. All calls below are made by the agent.

| What is retried | Attempts | Backoff | Gives up | What the user sees | Where |
| --- | --- | --- | --- | --- | --- |
| Search (`query`, `smart_search`) | 3 | 1 s, then 2 s (doubling, at most 10 s) | after the third failure; at once on 404, and on 400 for `query` | for a question that needs the knowledge store: "The knowledge store could not be searched: Failed to query knowledge store after 3 attempts: ..." | `src/services/agent/app/ai_agents/knowledge_store_client.py`, `KnowledgeStoreClient.query` and `smart_search`; the message comes from `src/services/agent/app/ai_agents/rag_pipeline.py` |
| Other reads (`fetch_document_inventory`, `resolve_by_filename`, `resolve_by_doc_id`, `search_by_entity`, `get_categories`) | 3 | 1 s between attempts (fixed) | after the third failure; at once on 404 | no error: the call returns an empty result, so the answer is made without that document | same file, each method |

**Settings** (`src/services/agent/app/config/settings.py`, also set in `src/infra/docker-compose.yml` for the agent): `KNOWLEDGE_STORE_TIMEOUT` = 10.0 s per attempt, `KNOWLEDGE_STORE_MAX_RETRIES` = 3 (this is the total number of attempts, not the number of retries), `KNOWLEDGE_STORE_RETRY_DELAY` = 1.0 s.

## Other HTTP calls from the agent to MAS

| What is retried | Attempts | Backoff | Gives up | What the user sees | Where |
| --- | --- | --- | --- | --- | --- |
| Registering the agent's profiles with MAS at start | unlimited | 1 s, doubling up to 30 s | when MAS refuses the primary profile because it is already registered | nothing; the agent takes no task until it registers | `src/services/agent/app/agent_server/server.py`, `register_profiles` |

## PostgreSQL and Redis/Valkey

| What is retried | Attempts | Backoff | Gives up | What the user sees | Where |
| --- | --- | --- | --- | --- | --- |
| A pooled PostgreSQL connection that has gone stale | SQLAlchemy checks it before use and opens a new one | none | if the new connection fails | the request fails | `src/services/mas/db/database.py` (`pool_pre_ping=True`, `pool_recycle=1800`) |
| Waiting for a free PostgreSQL connection from the pool | 1 | none | after 30 s (`pool_timeout=30`; pool of 10, plus 20 overflow) | the request fails | same file |
| Redis/Valkey | no retry or timeout set in our code; the defaults of the `redis` client (8.1.0) apply | | | | `src/services/mas/db/redis_client.py` |
| Start order | MAS starts only when RabbitMQ, PostgreSQL and Redis report healthy; the agent only when MAS, RabbitMQ, the knowledge store, Redis and the model server report healthy | Docker health checks: every 10 s for RabbitMQ, PostgreSQL and Redis, 5 failed checks to be unhealthy | | the stack does not start; the installer reports it | `depends_on` and `healthcheck` in `src/infra/docker-compose.yml` |

## Container restarts

Every service in `src/infra/docker-compose.yml` has `restart: unless-stopped`: Docker restarts it after a crash and after a reboot, unless someone stopped it. Docker itself waits longer between restarts when a container keeps crashing; our files set no limit. The one exception is `pgadmin` (only in the `dev-tools` profile), which has no `restart:` line, so it is not restarted. The `llm` service of `docker-compose.cpu.yml` and the `llm-mock` service of `docker-compose.mock.yml` also use `unless-stopped`.

## Rules

**This section is a proposal for the team, not current behaviour.** It covers the cases where the code has no retry or an unlimited one.

| Case | Today | Proposed rule |
| --- | --- | --- |
| MAS connecting to RabbitMQ | unlimited today (500 attempts with a wait that doubles with no upper limit) | at most 30 s between attempts; after 2 minutes without a broker, fail the waiting task with "The message queue is not reachable. Try again in a few minutes." and keep reconnecting in the background |
| Agent consumers reconnecting | unlimited today, 2 s to 30 s | keep unlimited (the agent has nothing else to do), and mark the agent offline in MAS after 2 minutes so tasks are not sent to it |
| Model server calls (MAS and agent) | not implemented today (one attempt) | 2 attempts with 2 s between them, only for a connection error or a 502/503 (not for a timeout, which already waited `LLM_VLLM_TIMEOUT`); then fail the task with "The language model is not answering. Check that the model server is running." |
| Image pulls by `docker compose up` | not implemented today | pull everything with the installer's retry before `up`, so `up` never downloads |
| Redis/Valkey | not implemented today in our code | a 5 s connect timeout and 3 attempts with 1 s, 2 s between them; then answer 503 "A service is not available. Try again in a minute." |
| Agent registration with MAS | unlimited today, 1 s to 30 s | keep unlimited, but log an error every 5 minutes so a stuck agent is visible |
| Task waiting for a full work queue | unlimited today | keep unlimited; it is visible to the user as the position in the line |
| Knowledge-store reads that give up silently | 3 attempts, then an empty result | after the third failure, tell the user the document could not be read, as the search does |
