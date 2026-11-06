# Logging rules

What to log, at which level, and what never to log. The short table of levels is in [Operations, "Log levels"](operations.md#log-levels); this page adds the rules around it.

Every statement below was read from the code on `main`. Where the code does not follow a rule yet, the rule is listed under [Known gaps](#known-gaps).

## What each level is for

| Level | Use it for | Example from the code |
| --- | --- | --- |
| DEBUG | Details that help while you investigate, too noisy for normal runs. Not shown at the default level (INFO). | `logger.debug("Result sent successfully as %s", profile.name)` in `src/services/agent/app/agent_server/server.py` line 536 |
| INFO | A normal step worth seeing in production: a service started, a message received, a job done. | `logger.info("Received cancel control message (task_id=%s)", payload.get("task_id"))` in `src/services/agent/app/agent_server/consumers.py` line 431 |
| WARNING | Something unexpected that the code recovered from or skipped. | `logger.warning("Unknown file source %r for %s; skipping", source, name)` in `consumers.py` line 200 |
| ERROR | A failure that someone must look at: a request, a task or a component did not work. | `logger.error("Cannot start consumer: AGENT_ID not set")` in `consumers.py` line 302 |
| CRITICAL | The service cannot go on. | No code logs at CRITICAL today. |

The default level is INFO in all three Python services: `LOG_LEVEL` for MAS (`src/services/mas/core/structured_logging.py`) and the knowledge store (`src/services/knowledge-store/app/core/logging.py`), and `AGENT_LOG_LEVEL` for the agent (`src/services/agent/app/core/logger.py`). The compose file sets `LOG_LEVEL=INFO` for MAS.

MAS also has "critical logs" (`log_critical` in `src/services/mas/core/hybrid_logging.py`). Despite the name, this is not a log level: security, audit and business events are written to the `CriticalLogs` table in PostgreSQL. For example, `log_security_event` stores a security event at level WARNING.

## Never log

| Never log | Log this instead |
| --- | --- |
| Passwords and password hashes | that a login failed, and the user id |
| JWTs, API keys, the `Authorization` header | that a token was rejected, and why (expired, revoked) |
| Secrets from `.env` (database passwords, signing keys, agent credentials) | the name of the setting that is missing or invalid, never its value |
| Document content | the document id, its size, the number of chunks |
| The user's questions and the answers, in full | the task id or conversation id, and the length of the text |
| SQL with its parameters | the table, the operation and the duration |
| Personal data (names, e-mail addresses, IP addresses beyond request logs) | the user id |

Exception text can carry any of these (a database error can quote a row; a settings error can quote a value). Log the exception type and the ids, and keep the full exception at DEBUG or in `exc_info` only when you know what it contains.

## The correlation id

Each HTTP request gets a correlation id:

- **Where it is set.** A middleware in each Python service: `CorrelationIDMiddleware` in `src/services/mas/core/correlation_middleware.py` (MAS), in `src/services/knowledge-store/app/core/middleware.py` (knowledge store) and in `src/services/agent/app/agent_server/middleware.py` (agent HTTP server).
- **Which headers are read.** `X-Request-ID` first, then `X-Correlation-ID`. If neither is sent, the service makes a new UUID. MAS and the knowledge store send the id back in both headers on the response.
- **How a log line gets it.** The middleware stores the id in a context variable for the time of the request. The JSON formatter of each service reads that variable and adds a `correlation_id` field to every line written during the request (`JSONFormatter` in MAS `core/structured_logging.py` and in the knowledge store `app/core/logging.py`; `StructuredFormatter` in the agent `app/core/logger.py`). You do not add it yourself.
- **The agent and RabbitMQ.** For a task that comes from the queue, the agent reads the id from the message's `X-Request-ID` header (`consumers.py`, `_run_task`).

**How to find all lines of one request.** Take the id from the `X-Request-ID` response header, or from the `correlation_id` field of one log line. Then:

- in the admin logs page (`/admin/logs`, admin users only): paste the id in the search box. The search is a case-insensitive match on the whole line (`buildLineFilter` in `src/services/web-client/app/api/logs/route.ts`), across all services or the one you pick;
- in Loki directly: `{compose_service=~".+"} |= "<id>"`.

The id ties together the lines of one service. It does not follow a request from one service to the next today (see [Known gaps](#known-gaps)); to follow a request across services, use its trace in Tempo.

## How to write a log line

- **Use the service's logger.** In MAS: `from core.logger import get_logger`, then `logger = get_logger(__name__)` or a component name. In the knowledge store: `from app.core.logging import get_logger`. In the agent: `from core.logger import get_logger`.
- **Never `print`.** A `print` has no level, no time and no correlation id, and the formatter never sees it.
- **One event per line.** Write what happened, in a few words, then the ids.
- **Put values in fields or arguments, not in the sentence.** In MAS, `core.logger` is a structlog logger and takes keyword fields:

  ```python
  logger.info(
      "critical_log_stored",
      category=category.value,
      operation=operation,
  )
  ```

  (`src/services/mas/core/hybrid_logging.py` line 95.) The useful fields are ids and counts: `task_id`, `conversation_id`, `agent`, `method`, `path`, `status_code`, `duration_ms`. In the knowledge store and the agent, pass values as `%s` arguments, as in the level examples above.
- **No f-string with a secret, a document or user text in it.** If a value could be one of the "never log" items above, log its id or its length instead.
- **Log an exception once,** where you handle it, with `exc_info=True` or `logger.exception(...)`. Don't log it again at every level it passes through.

## Where logs go

1. **Container output.** Each service writes its lines to standard output. MAS and the knowledge store write JSON there (`JSON_LOGGING`, `true` by default and set to `true` for MAS in `src/infra/docker-compose.yml`). The agent writes plain text unless `AGENT_JSON_LOGGING=true`, which the compose file does not set.
2. **Docker keeps the output** with the `json-file` driver and rotates it: 40 MB per file, 10 files per container (`x-logging` in `src/infra/docker-compose.yml`; change it with `HORUS_LOG_MAX_SIZE` and `HORUS_LOG_MAX_FILE`). The CPU, mock and monitoring-off compose files use the same settings.
3. **Alloy ships it to Loki.** Grafana Alloy reads the output of every container of the compose project through the Docker socket and pushes it to Loki, with the labels `compose_service`, `compose_project` and `container` (`src/infra/observability/config.alloy`).
4. **Loki keeps it.** Time-based retention is off (`retention_enabled: false` in `src/infra/observability/loki.yaml`), so nothing is deleted automatically.
5. **You read it** in the admin logs page (`/admin/logs`). The web client queries Loki on the server side (`src/services/web-client/app/api/logs/route.ts`), with a service filter, a search box, a time range and a line limit (300 by default, 1,000 at most).

MAS and the knowledge store also write JSON log files inside their container, under `logs/` (`LOG_DIR`). These files are not shipped to Loki, and no setting rotates or deletes them.

## Known gaps

What the code does today that breaks the rules above. Each one is a follow-up, not fixed here.

- **The correlation id stops at each service.** The web client sends no `X-Request-ID`. The messages MAS publishes to RabbitMQ carry only the tracing headers (`inject(headers)` in `src/services/mas/core/rabbitmq_manager.py`), not `X-Request-ID`, and the agent's calls to the knowledge store (`src/services/agent/app/ai_agents/knowledge_store_client.py`) send none either. So each service makes its own id, and the agent's lines for a queued task have none.
- **The agent's output has no correlation id by default,** because it logs plain text unless `AGENT_JSON_LOGGING=true`.
- **User questions are logged in full at INFO:** `src/services/knowledge-store/app/api/routes/store.py` line 126 (`Querying knowledge store: '{query}'`) and `src/services/agent/app/ai_agents/rag_pipeline.py` line 340 (`Using ReAct reasoning for query: ...`). Several DEBUG lines in the agent do the same (`knowledge_retrieval_agent.py` line 83, `knowledge_store_client.py` lines 259, 275, 577, 606).
- **Agent-to-agent messages are logged in full at INFO:** `src/services/mas/core/rabbitmq_manager.py` line 387 logs the whole message body after each `publish`.
- **Usernames are logged** at login, token creation and password change (`src/services/mas/auth/auth_tool_functions.py` lines 78, 97, 116, 268; `src/services/mas/users/routes.py` line 227).
- **A settings error is printed with its text:** `src/services/mas/core/config.py` line 95 prints the validation exception, which can quote the value from `.env` that failed.
