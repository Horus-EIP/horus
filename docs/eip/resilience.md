# Resilience scenarios on the mock stack

The first two failure scenarios ran on the real stack in mock AI mode (no model, no GPU), with what we expected, what happened, what the user saw, what was logged and how long recovery took. Issue #89. The separate restart scenario below records a later mock-stack run for ATP v8 BUG-014.

The expectations were written from the docs and the code before each run (sources are named in each scenario). The results are the real output of the runs below, copied from the terminal and the container logs. Nothing is edited except cut lines, marked `...`, and the login token, which is never written here.

## How it was run

| Item | Value |
|---|---|
| Date | 11 November 2026, 21:59 to 22:04 UTC |
| Code | `origin/main` at `238cdae` |
| Host | Windows 11, Docker Desktop 29.9.3 (Docker Engine 29.9.3), 24 CPUs, 31 GiB for Docker |
| Stack | mock AI mode: `docker-compose.yml`, `docker-compose.cpu.yml`, `docker-compose.mock.yml`, `docker-compose.monitoring-off.yml` (the same files as the `e2e-mock` CI job) |
| Project name | `horus-resilience` (own containers, volumes, network) |
| Services | rabbitmq, redis, postgres, knowledge_store, llm_mock, mas, agent, web_client, gateway |
| Images | built from source on this machine, `docker compose build` (about 15 minutes the first time) |
| Start | `docker compose up -d --wait`: all services healthy after 1 min 15 s |
| Baseline | `python installer/smoke.py`: 9 of 9 steps passed, in 2 s |

Replay it from `src/infra`, with a `.env` made by `bash init-env.sh --quiet` (`COMPOSE_PROJECT_NAME=horus-resilience`, `HORUS_AI_MODE=mock`, and the four `COMPOSE_FILE` entries above separated by `;` on Windows or `:` elsewhere):

```
docker compose build
docker compose up -d --wait --wait-timeout 600
# upload the demo corpus, as the CI job does
curl -fsS -F "files=@../../demo_assets/1_Q4_2025_Financial_Report.md;type=text/markdown" http://127.0.0.1:8080/file
python ../../installer/smoke.py --timeout 900
```

The requests below use the API with the seeded admin login (taken from the stack's own `.env` by the script, not copied here). Mock chat calls answer after `HORUS_MOCK_LATENCY_MS` (300 ms by default). For scenario A it was set to 8000 ms so that a question stays in flight for about 16 s and a service can be cut during it. It was put back to 300 ms afterwards.

## Scenario A: the model server is cut off during a question

The mock model server `llm-mock` stands in for the language model and the embeddings (`docs/mock-ai.md`). Cutting it off while a question is being answered is the mock equivalent of the model server crashing.

### Expected (written before the run)

From `src/services/mas/tasks/routes.py` (`create_new_task`, `run_routing_job`, `_fail_routing`) and `docs/validation-and-error-handling.md`:

- `POST /tasks/new_task/` answers `202` at once with a `task_id`; the work runs in the background. Cutting the model off must not change that.
- The question must not hang: the task ends in a final state (`failed`) with a message sent to the chat, and the failure is logged as an error.
- The documentation says the user gets a clear message and never the exact text of an exception (`str(e)`).
- Nothing else is restarted by hand: when `llm-mock` is back, the next question works.

### Run

Commands (UTC times are from the terminal):

```
# 22:01:59  question sent, llm-mock answers each call after 8 s
python drive.py chat --stop llm-mock --after 11
# 22:02:10  docker compose stop llm-mock   (11 s in: the answer is being generated)
```

Reference, same question with nothing cut: answered in 16.3 s (two model calls of 8 s: routing, then the answer): `FinCorp closed Q4 2025 with total revenue of **$4.2M**, up 12% year-over-year. [Source: 1_Q4_2025_Financial_Report.md]`.

### Actual: what the user saw (chat frames received over the WebSocket)

```
22:01:59.675Z POST /tasks/new_task/ -> HTTP 202 {"task_id":"248fcb35-...","status":"queued","conversation_id":4}
22:02:07.700Z +8.0s  status=running  stage=retrieval   'Assigned to Finance-Analyst'
22:02:07.907Z +8.2s  stage=generation  'Running the language model on the retrieved context.'
22:02:10.676Z docker compose stop llm-mock
22:02:10.931Z +11.3s step: "('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))"
22:02:10.954Z +11.3s status=retrying 'The answer failed (error); trying with another query.'
22:02:11.405Z +11.8s step: 'Querying for: Q4 2025 revenue'
22:02:26.255Z +26.6s task_complete event=error status=failed
   "The knowledge store could not be searched: Failed to query knowledge store after 3 attempts:
    Server error '500 Internal Server Error' for url 'http://knowledge_store:8080/?query=Q4+2025+revenue&n_results=8'
    For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/500"
22:02:26.269Z GET /tasks/248fcb35-... -> HTTP 200 status=failed (same text as result)
```

The first `Connection aborted` text is a progress line the chat shows while the task runs. The last message is the final answer of the task in the conversation. The web client shows the content of that final message as the assistant's reply (the screens were not captured, the text comes from the frames the client receives).

### Actual: what was logged

agent (the worker that calls the model):

```
2026-11-11 22:02:10 [   ERROR] [ai_agents.decision_making_agent] Model inference failed: error=('Connection aborted.', RemoteDisconnected('Remote end closed connection without response')) duration=3.018s device=cpu model=Qwen/Qwen3-4B-Instruct-2507
2026-11-11 22:02:10 [   ERROR] [agent_server.consumers] Task processing failed: task_id=248fcb35-... error=('Connection aborted.', ...) peak_rss_mb=126
2026-11-11 22:02:11 [    INFO] [agent_server.consumers] Received task on analyst queue: task_id=248fcb35-..., conv=4, ...
2026-11-11 22:02:15 [ WARNING] [ai_agents.knowledge_store_client] HTTP error 500 querying knowledge store (attempt 1/3): Server error '500 Internal Server Error' for url 'http://knowledge_store:8080/?query=Q4+2025+revenue&n_results=8'
2026-11-11 22:02:20 [ WARNING] ... (attempt 2/3) ...
2026-11-11 22:02:26 [ WARNING] ... (attempt 3/3) ...
2026-11-11 22:02:26 [   ERROR] [ai_agents.knowledge_store_client] Failed to query knowledge store after 3 attempts: ...
2026-11-11 22:02:26 [ WARNING] [ai_agents.rag_pipeline] Retrieval failed, so the request is not answered: ...
2026-11-11 22:02:26 [ WARNING] [agent_server.consumers] Task answer failed: task_id=248fcb35-... reason=retrieval_error duration=14.83s peak_rss_mb=126
```

knowledge_store (the search embeds the question through `llm-mock` too, so it fails as well):

```
22:02:15.383Z ERROR StoreRouter "Query failed: Could not reach http://llm-mock:8080/v1/embeddings: [Errno -2] Name or service not known" (store.py:144)
22:02:15.384Z WARNING main "HTTP exception: 500 - Error querying knowledge store: Could not reach http://llm-mock:8080/v1/embeddings: ..."
22:02:15.384Z INFO middleware "GET / -> 500"
```

(the same three lines again at 22:02:20 and 22:02:26, one per attempt)

mas:

```
{"level": "INFO", "logger": "task_routes", "message": "{'task_id': '248fcb35-...', 'status': 'failed', 'reason': 'error', 'attempt': 2, 'retrieval_query': 'Q4 2025 revenue', 'event': 'Answer asked for once more', ...}"}   # 22:02:10.950Z
{"level": "INFO", "logger": "agent", "message": "{... 'details': 'Task 248fcb35-... failed (retrieval_error) peak_rss_mb=144', ...}"}   # 22:02:26.254Z
```

### Recovery

```
22:02:42.047Z docker compose up -d llm-mock          (latency back to 300 ms)
22:02:48.161Z llm_mock healthy                        (6.1 s)
22:02:49.376Z next question answered, task completed  (7.3 s after the start command, answer in 0.8 s)
```

No other service was restarted: agent, mas, knowledge_store and the rest stayed `Up` and healthy. The next question returned the same grounded answer as the reference.

### Expected against actual

| Point | Expected | Actual | Verdict |
|---|---|---|---|
| Request accepted at once | 202 with `task_id` | 202 | as expected |
| No hang, ends in a final state | `failed` with a message | `failed` after 26.6 s (one retry of the answer, then 3 retrieval attempts about 5 s apart), message sent to the chat | as expected |
| Failure logged as an error | yes | ERROR in agent and knowledge_store, WARNING for each retry, final line `reason=retrieval_error` | as expected |
| Clear user message, no raw exception | no `str(e)` | the raw text `('Connection aborted.', RemoteDisconnected(...))` is shown as a progress line, and the final message names an internal URL (`http://knowledge_store:8080/...`) and an MDN link | **does not match the doc** |
| Cause is findable | the log says the model server is down | the user message blames "the knowledge store"; the cause (`llm-mock` unreachable) is only in the knowledge_store log. The first failure, in the agent, is `Remote end closed connection`; later ones are `Name or service not known`, because a stopped container has no DNS name | partly: findable in the logs, misleading for the user |
| Recovery without manual steps | next question works | 6.1 s to healthy, first good answer 7.3 s after the start command | as expected |

Also seen in the logs: the agent line `model=Qwen/Qwen3-4B-Instruct-2507` is printed in mock mode, where no such model runs.

## Scenario B: malformed and oversized uploads

Files reach the stack through the knowledge store (`POST /file`, gateway on port 8080, as the web client does) or inline in a task (`inline_files` in `POST /tasks/new_task/`, 2 MB per file and 8 MB in total).

### Expected (written before the run)

From `docs/validation-and-error-handling.md`, which says a file that is too large returns `413`, an unknown type `400`, and that the user gets a short actionable message; and from the code, which was read before the run:

- `src/services/mas/tasks/routes.py` (`_build_files_payload`): an inline file over 2 MB returns `413` with the limit in the message; bad base64 returns `400`; a missing field returns `422` (Pydantic); no token returns `401`.
- `src/services/knowledge-store/app/api/routes/file.py` (`upload_file`): each file is processed in a `try`; an error is returned inside a `200` answer as `{"filename", "error"}` and logged at ERROR. No size limit and no check of the content against the extension appear in this code (the 20 MB `CORPUS_MAX_FILE_BYTES` belongs to the corpus folder scan, not to uploads).
- So the doc and the code do not say the same thing for `POST /file`. We expected the code to win: a broken PDF and a broken DOCX give a `200` with an `error`, and a large file is accepted.

### Run and actual

Test files made on the host (never committed): `broken.pdf` (24 bytes of text), `broken.docx` (18 bytes), `noise.png` (300,000 random bytes), `big_1_5MB.txt`, `big_25MB.txt`.

Uploads to the knowledge store (`curl -F "files=@<file>" http://127.0.0.1:8080/file`):

| File | HTTP | Body (what the web client receives) | Time |
|---|---|---|---|
| `broken.pdf` | 200 | `[{"filename":"broken.pdf","error":"No /Root object! - Is this really a PDF?"}]` | 5 ms |
| `broken.docx` | 200 | `[{"filename":"broken.docx","error":"Package not found at 'documents/docx/broken.docx'"}]` | 5 ms |
| `noise.png` (random bytes) | 200 | stored: `doc_id` returned, `auto_category` "marketing", `auto_type` "resume", `auto_summary` is garbage characters | 0.43 s |
| `big_1_5MB.txt` | 200 | stored | 3.3 s |
| `big_25MB.txt` | 200 | stored (5 MB over the corpus scan limit of 20 MB) | **54.1 s** |

Inline files in a task (`POST /tasks/new_task/`, with the login):

```
22:04:03.824Z inline 3 MB file   -> HTTP 413 {"detail":"Inline file 'big.txt' exceeds 2097152 bytes. Upload it to the knowledge store instead."}
22:04:03.857Z inline not base64  -> HTTP 400 {"detail":"Invalid base64 for inline file 'big.txt': Only base64 data is allowed"}
22:04:03.864Z missing "demand"   -> HTTP 422 {"detail":[{"type":"missing","loc":["body","demand"],"msg":"Field required",...}]}
22:04:03.868Z no token           -> HTTP 401 {"detail":"Not authenticated"}
```

What the user sees: the web client (`components/tasks/file-attachments.tsx`, `saveToKsAndAttach`) shows each per-file error as `<filename>: <error>`, so for a broken PDF the user reads `broken.pdf: No /Root object! - Is this really a PDF?`. For the 413 the message above is the API detail. The screens were not captured.

What was logged:

```
knowledge_store  22:02:58.274Z ERROR FileRouter "Error processing file broken.pdf: No /Root object! - Is this really a PDF?" (file.py:262)
knowledge_store  22:02:58.365Z ERROR FileRouter "Error processing file broken.docx: Package not found at 'documents/docx/broken.docx'" (file.py:262)
knowledge_store  22:02:58.876Z INFO  FileRouter "File noise.png stored successfully with ID ..." (file.py:253)
knowledge_store  22:04:03.386Z INFO  FileRouter "File big_25MB.txt stored successfully with ID ..." (file.py:253)
mas              22:04:03.822Z ERROR database "Database session error: 413: Inline file 'big.txt' exceeds 2097152 bytes. Upload it to the knowledge store instead." (with a traceback)
mas              22:04:03.823Z INFO  http "POST /tasks/new_task/ -> 413"
```

### Recovery

Nothing to recover: no service failed, the stack stayed healthy and the next requests worked. The broken files were not stored.

### Expected against actual

| Point | Expected | Actual | Verdict |
|---|---|---|---|
| Inline file over 2 MB | 413 with the limit | 413, limit and advice in the message | as expected |
| Bad base64, missing field, no token | 400, 422, 401 | 400, 422, 401 | as expected |
| Broken PDF or DOCX in `POST /file` | error, not stored | not stored, but HTTP **200** with an `error` field, not 400 or 422 | as expected from the code, **not what the doc says** |
| Error text for the user | short and actionable | library text: `No /Root object! ...`, and for the DOCX an internal path (`documents/docx/broken.docx`) | partly: understandable for the PDF, not for the DOCX |
| Oversized upload to the knowledge store | 413 (doc) | accepted: a 25 MB text took 54 s and was indexed; no limit in this endpoint | **does not match the doc** |
| Content checked against the type | rejected | a PNG of random bytes is accepted and indexed as text (garbage summary) | **gap** |
| Rejections logged at the right level | warning or info for a client error | the 413 is logged at ERROR as `Database session error` with a traceback, although it is a validation answer and not a database fault | **misleading log** |

## Scenario C: document lists after service restarts

ATP v8 report 517 (BUG-014, TC-INFRA-008) described empty category and attachment pickers after restarting `mas`, `agent` and `knowledge_store`; report 932 did not reproduce it. This scenario checks the lists through the browser-facing gateway as well as the store itself.

### Expected

After the three services recover, the same documents and categories are available on `/knowledge-store` and in the chat's **Attach files** picker, without restarting the gateway.

### Run and observations

On 4 December 2026, a Linux mock stack built from the working tree (reported version 0.1.3) was run with `docker-compose.yml` and `docker-compose.mock.yml`. It had five existing demo documents; three were uploaded again, giving eight entries. Before the fix, the store directly returned eight documents, but `GET /api/knowledge/file` through the gateway returned 500. The gateway log showed its auth subrequest connecting to an old `mas` IP, while Docker DNS returned the current IP. Restarting the gateway changed that unauthenticated response to 401. This reproduced a stale gateway upstream, not lost document data; it does not establish that the 0.1.2 report had the same cause.

The HTTP and HTTPS gateway templates were changed to resolve Docker upstream names again. With the HTTP gateway recreated, a separate test forced `mas` and `knowledge_store` to get different IPs without restarting the gateway: the unauthenticated gateway request returned 401 instead of 500, and `nginx -t` passed.

The following restart was then run from `src/infra` with the same mock Compose files, without restarting the gateway:

```sh
export COMPOSE_FILE=docker-compose.yml:docker-compose.mock.yml
gateway_started=$(docker inspect -f '{{.State.StartedAt}}' gateway)
docker compose restart mas agent knowledge_store
docker compose ps mas agent knowledge_store
test "$gateway_started" = "$(docker inspect -f '{{.State.StartedAt}}' gateway)"
curl -fsS http://127.0.0.1:8080/categories
```

Once all three services were healthy, the categories endpoint returned eight documents: accounting 3, hr 2, legal 2 and technical 1. In the authenticated browser, `/knowledge-store` listed the same eight documents with their categories, and **Attach files** listed all eight. The category filter offered all four categories; selecting accounting showed its three documents. This was a manual check.

HTTPS was then enabled on loopback with the existing certificate and the gateway recreated. `nginx -t` passed and an unauthenticated HTTPS request to `/api/knowledge/file` returned 401. Using that certificate as a trust anchor only for the test, authenticated HTTP and HTTPS requests to `/api/knowledge/file` and `/api/knowledge/categories` returned the same eight document IDs, titles and categories and the same four category counts.

### Replay

On a mock stack with at least two documents in different categories, record their names and categories in the authenticated browser before the restart. Run the commands above, wait for the services to become healthy, then reload `/knowledge-store` and compare the list and category filter, and open **Attach files** to compare its list. Do not restart the gateway. A direct store response alone does not check the browser's gateway path. The endpoint returns 401 without a login token, so check the browser while logged in; never record the token in the report.

## What this shows

Scenarios A and B end cleanly: no crash, no hang, no data loss, and automatic recovery in about 7 s for the model server. The gaps are in the messages and limits, not in the recovery:

1. A cut-off model server is reported to the user as a knowledge store failure, with a raw exception line and an internal URL.
2. `POST /file` has no size limit and does not check the content, and it returns `200` for a rejected file; `docs/validation-and-error-handling.md` describes `400/413/422`.
3. A client error (413, 400) on `/tasks/new_task/` is logged as `Database session error` at ERROR.

These are findings from scenarios A and B; each can become its own issue. Scenario C covers a separate gateway fix.

## Stop and clean up

```
docker compose -p horus-resilience down -v --remove-orphans
```

This removed only the containers, network and volumes of the `horus-resilience` project. The five images built for it (`horus-resilience-agent`, `-mas`, `-knowledge_store`, `-web-client`, `-llm-mock`) were kept so a replay does not rebuild; remove them with `docker image rm` if the disk space is needed. No other Docker object on the machine was touched.
