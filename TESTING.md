# Horus test strategy

How we test, where tests live, how we name them, and when a test is required.

**Status:** proposal, not yet reviewed by the team. Written on 24/09/2026 for Tek5 Objective 2 (action 10), checked against the code on 07/10/2026.

---

## 1. What must never break

### The critical path

If any step fails, Horus is of no use to the customer.

```
Install -> Log in -> Upload a document -> Search it -> Ask a question
  -> Grounded answer that names its source (or an honest "the documents do not say")
  -> Task routed to the agent with the right skill -> Result pushed over WebSocket
```

`installer/smoke.py` walks most of this path at the end of every install (see 2.10).

### Sensitive parts

These need their own, stricter tests.

| Area | Why it is sensitive | Minimum tests | Where today |
|---|---|---|---|
| **Auth**: login, JWT, refresh, logout | A flaw means a full takeover | Unit + API: wrong password -> 401, expired token -> 401, logout ends the session (ATP F7) | `tests/mas/api/test_auth.py`; F7 in `src/services/web-client/__tests__/navbar-logout.test.tsx` |
| **Access control and data isolation** | User A must never see user B's conversations, tasks or documents | API tests for each role (admin, manager, user) and a two-user test | `tests/mas/api/test_task_access.py`, `test_conversations.py`; role fixtures `as_admin`, `as_manager`, `as_user` in `tests/mas/api/conftest.py` |
| **Password policy** | Same rule at sign-up, in the admin panel and on the server | API test: weak password -> 422 with a readable message (ATP F5) | `check_password_policy` in `src/services/mas/schemas/schemas.py` |
| **Document deletion** | A deleted document must leave search *and* chat (ATP F15) | API test + a check on a live stack | `tests/knowledge_store/api/test_document_deletion_flow.py` |
| **Grounding and refusal** | The core promise: never invent an answer | The evaluation set (section 6) before each release | `tests/eval/testset.yaml`, `scripts/eval/run-eval.py` |
| **Installer preflight** | A wrong check wastes hours of a tester's time | Disk, ports, hardware and profile choice | `installer/tests/` (`test_preflight_requirements.py`, `test_hardware_decision.py`, `test_profile_tuning.py`) |
| **Licence key** | A bug blocks paying customers or gives Horus away | `tests/mas/unit/test_licensing.py` covers JWS/Ed25519 verification, payload validation, time states, user-cap reporting and clock rollback; `test_issue_license.py` covers encrypted signer loading, permissions, trusted-key matching, issuance and rotation | `scripts/issue_license.py` issues verified licences using an encrypted offline key; actual maintainer approval, offline provisioning and restore drill remain prerequisites. See `docs/eip/licensing-issuer-operations.md`. |

---

## 2. Which type of test covers which part

| # | Type | What it covers | Where it lives | Tool | When it runs |
|---|---|---|---|---|---|
| 2.1 | **Unit (Python)** | Pure logic: schemas, routing rules, tools, helpers; external systems mocked | `tests/<service>/unit/` | pytest, pytest-asyncio (`asyncio_mode = auto`), fakeredis (MAS), mocks in `conftest.py` | CI (`ci.yml`), with coverage gates |
| 2.2 | **API (Python)** | FastAPI endpoints through a test client: status codes, auth, validation, response shape | `tests/<service>/api/` | pytest, FastAPI `TestClient` / httpx | CI (`ci.yml`) |
| 2.3 | **Web client** | API clients, hooks, components with logic | `src/services/web-client/__tests__/` | Vitest, Testing Library, jsdom | Locally only. Not in CI |
| 2.4 | **Installer** | Preflight, hardware and profile choice, consent, model manager, smoke-test parsing, bundle | `installer/tests/` | `unittest` | `ci.yml` (`test-installer`, with pytest and coverage) on every push and pull request; `desktop-release.yml` and `images.yml` on a `v*` tag or by hand |
| 2.5 | **CI wiring** | Version numbers, CPU build wiring, release images, repository wiring, third-party notices | `tests/ci/` | `unittest` | CI (`ci.yml` jobs `versions`, `licences` and `cpu-build-wiring`; `images.yml`) |
| 2.6 | **Evaluation set checks** | The 100-question set itself, the eval runner's scoring and reports, the benchmark tooling | `tests/eval/` | pytest, hermetic | `eval-testset.yml`, when `demo_assets/`, `tests/eval/`, `scripts/eval/`, `scripts/benchmarks/` or the two reused `scripts/perf/` scripts change |
| 2.7 | **Grounding evaluation** | Answers are correct, cite the right document, and out-of-corpus questions are refused | `tests/eval/testset.yaml` + `scripts/eval/run-eval.py` | Runner against a live stack; results in `benchmarks/` | By hand, before each release (section 6) |
| 2.8 | **Integration checks** | Two or more real services together (MAS, RabbitMQ, Postgres, agent, knowledge store) | `scripts/integration-checks/` | pytest (`requires_stack` for the live ones) | By hand. Not in CI (section 7) |
| 2.9 | **MAS client scripts** | Manual calls to a running MAS on `localhost:8000` | `tests/mas/client_tests/` | python | By hand. pytest does not collect them (file names start with `client_`) |
| 2.10 | **End-to-end smoke** | Knowledge store health, unauthenticated call refused, admin login, token accepted, a worker agent registers, the demo document is ingested, a question about it, the answer is grounded, a negative control question | `installer/smoke.py` (9 steps) | Run by the installer, or `python installer/smoke.py` on a running stack | End of every install (unless `--skip-smoke`); every release candidate on a clean CPU machine and on a GPU machine; every push and pull request with no model at all (`ci.yml` job `e2e-mock`, [mock AI mode](docs/mock-ai.md)) |
| 2.11 | **Acceptance (manual)** | Real users following written scenarios | `docs/eip_pool_tek5/Horus_ATP_v7.xlsx` in the team's private repository (37 scenarios, F1 to F37) | Testers and the results sheet | Before each beta or MINOR release |
| 2.12 | **Performance and load** | Latency, throughput, retrieval quality, llama.cpp speed | `scripts/perf/` (locust, benchmarks), `scripts/benchmarks/` | locust, Python scripts | Before a MINOR release, and after a performance change. See `scripts/perf/README.md` and `benchmarks/README.md` |
| 2.13 | **Static checks** | Lint, import order, likely bugs | Repo-wide | ruff 0.16.6 (CI), pre-commit (ruff `--fix`, `ruff-format`, docstring length), bandit 1.9.4 (CI) | ruff and bandit in CI, on every push and pull request; bandit's report is in the job summary, and the job fails on a high-severity finding ([docs/ci-and-branches.md](docs/ci-and-branches.md)) |
| 2.14 | **Model contract** | Every structured reply valid against its schema, no factual question answered directly (F20), answers cite a source, out-of-corpus questions refused, on the requests MAS and the agent really send; on the embeddings requests MAS and the knowledge store send, one vector per text at the size the service needs, the same vector for the same text, and each question closest to a passage of the document that answers it | `tests/contract/` | pytest | CI on the mock (`test-llm-mock`); by hand on a real model (`-m real_llm`) and on real embeddings servers (`-m real_embeddings`) |

**What counts as a regression test:** any test written *because a bug happened* (section 4). It can be of any type above.

---

## 3. Where tests live

```
tests/
  mas/
    unit/  api/              # hermetic, run in CI
    client_tests/            # manual scripts against a live MAS
    data/router_testset.yaml # router questions
    conftest.py  pytest.ini
  agent/
    unit/  api/  conftest.py  pytest.ini
  knowledge_store/
    unit/  api/  conftest.py  pytest.ini
  eval/                      # testset.yaml, README.md, tests of the eval and benchmark tools
  ci/                        # unittest: versions, CPU build, release images, repository wiring, notices
installer/tests/             # installer, unittest
src/services/web-client/__tests__/   # Vitest
scripts/integration-checks/          # live-stack checks, by hand
scripts/eval/run-eval.py             # evaluation runner, live stack
scripts/perf/  scripts/benchmarks/   # load tests and benchmarks
installer/smoke.py                   # end-to-end smoke test
```

**One rule:** Python tests live under `tests/<service>/`, never inside `src/`.

---

## 4. Naming conventions

### Python

| What | Convention | Example from the repo |
|---|---|---|
| **File** | `test_<module or feature>.py`, after the module it tests | `tests/mas/unit/test_schemas.py`, `test_tracing.py`, `test_rabbitmq_tool.py` |
| **Unit or API** | Same name; the folder (`unit/` or `api/`) says which | `tests/mas/unit/test_<module>.py`, `tests/mas/api/test_<router>.py` |
| **Function** | `test_<what>_<condition>_<result>`, a sentence you can read | `test_an_uploaded_document_is_gone_from_the_list_and_the_disk` |
| **Class** (optional, to group) | `Test<Thing>` | `class TestQueueStats:` |
| **Regression test** | `test_<ATP id>_<what>`, in lower case, marked `@pytest.mark.regression`, with a docstring saying what broke, how the test checks it, and when it was found and fixed. Add a row to `docs/eip/regressions.md` | `test_f28_queue_stats_count_root_tasks_not_subtasks` |
| **Fixture** | A noun for what you get | `as_admin`, `make_client`, `mock_db` |

**Do not name tests after coverage.** `docs/contributing.md` bans new files ending in `_coverage.py`. Old ones remain, for example `tests/mas/unit/test_registry_tool_functions_coverage.py`. Name a test after the behaviour it checks.

**Regression docstring, as used in `tests/mas/api/test_tasks_routes_coverage.py`:**

```python
@pytest.mark.regression
def test_f28_queue_stats_count_root_tasks_not_subtasks(self, sqlite_session):
    """Regression F28 (B-49).

    What: the task stats counted subtasks, so Total Tasks disagreed with
    the Recent tasks list, which shows root tasks only.
    How: store one root task with two subtasks in an in-memory SQLite
    database and check the stats count one task.
    When: found in ATP v7 (18/09/2026), fixed in ff82920.
    """
```

### Markers (pytest)

These are the markers registered today. Register a new one in the service's `pytest.ini` before you use it.

| Marker | Registered in | Meaning | In CI |
|---|---|---|---|
| *(none)* | | Unit or API test: fast, no external service | Yes |
| `regression` | `tests/mas/pytest.ini` | Written for a past bug; the ATP id is in the name. Used by 4 MAS tests | Yes |
| `requires_model` | MAS and knowledge-store `pytest.ini` | Needs a real embedding model on disk and never downloads it. MAS: the MiniLM embedder, for `tests/mas/unit/test_router_model.py`, skipped when it is missing. Knowledge store: BGE through FastEmbed, for `tests/knowledge_store/unit/test_real_fastembed.py`; `HORUS_REQUIRE_MODEL_TESTS=1` turns a missing model into a failure | MAS: skipped. Knowledge store: runs (the job downloads BGE and sets `HORUS_REQUIRE_MODEL_TESTS=1`) |
| `real_llm`, `real_embeddings` | `tests/contract/pytest.ini` | Run the model contract on a real model server or on real embeddings servers (the `HORUS_CONTRACT_*` URLs) | No: deselected by default; run by hand with `-m real_llm` or `-m real_embeddings` |
| `requires_stack` | MAS, agent and knowledge-store `pytest.ini` | Needs the live Docker stack. No test uses it yet | The MAS job deselects it (`-m "not requires_stack"`) |

`regression` is registered for MAS only, so `pytest -m regression` finds MAS tests only. The agent's F25 test (`tests/agent/unit/test_consumers_coverage.py::TestResolveAttachedFiles::test_knowledge_store_ref_with_doc_id_is_resolved_by_its_doc_id`) is not marked.

### Web client (Vitest)

- File: `<module-or-component>.test.ts` or `.test.tsx` in `__tests__/` (Vitest only collects `__tests__/**/*.{test,spec}.{ts,tsx}`). Examples: `api-client.test.ts`, `use-web-socket.test.tsx`, `error-boundary.test.tsx`.
- Inside: `describe('<component or module>')` and `it('<does X> when <Y>')`.
- Regression: start the `describe` with `regression <ATP id>`, for example `describe("regression F7 navbar logout", ...)`.

---

## 5. When a test must be written

These are rules, not suggestions. The reviewer checks them before approving a PR.

1. **Every bug fix starts with a failing test** that reproduces the bug (a regression test), then the fix. Mark it and log it as in section 4. This is how we produce the "3 regressions documented" deliverable (`docs/eip/regressions.md`).
2. **Every new or changed endpoint** gets API tests for:
   - the success case
   - no token or an invalid one (401)
   - the wrong role (403)
   - invalid input (422)

   Which layer validates what, and the error format, are in [`docs/validation-and-error-handling.md`](docs/validation-and-error-handling.md).
3. **Every new piece of business logic** gets unit tests: the normal case and at least one edge case (empty, duplicate, too large, not allowed).
4. **Any change in a sensitive part** (section 1) needs tests *and* a second look from the reviewer at those tests.
5. **A web component with logic** (state, API calls, error handling) gets a Vitest test. Pure layout does not.
6. **A PR without tests for new behaviour is not approved**, unless its description says why (docs only, config, or a refactor already covered by tests).
7. **Before a release** (version rules and release checklist: [VERSIONING.md](VERSIONING.md)):
   - `installer/smoke.py` on a clean CPU machine and on a GPU machine
   - the grounding evaluation (section 6)
   - for a MINOR release, the ATP scenarios of the changed features

---

## 6. How to run the tests

Install each service's requirements and its `requirements-test.txt` (pytest and the other test tools, kept out of the images) as `.github/workflows/ci.yml` does. CI runs the agent and LLM mock tests on their service-specific `PYTHON_VERSION` files (3.15.2 for the agent, 3.15.3 for the LLM mock), the MAS and knowledge-store tests on their own `PYTHON_VERSION` files (3.14.10), and the installer tests on `src/services/PYTHON_VERSION` (3.11.17). The bench kit runs on 3.10 and 3.13; the other jobs run tools, on Python 3.13.

```bash
# Python, from the repository root (each service has its own pytest.ini)
bash src/infra/init-env.sh   # creates src/infra/.env only when missing, with a generated JWT_SECRET_KEY and REDIS_PASSWORD: some MAS tests read settings
pytest -c tests/mas/pytest.ini tests/mas -m "not requires_stack"
pytest -c tests/agent/pytest.ini tests/agent
pytest -c tests/knowledge_store/pytest.ini tests/knowledge_store
./scripts/test/run-all.sh                  # all three; installs bcrypt 5.0.0 first

# Regression tests (MAS)
pytest -c tests/mas/pytest.ini tests/mas -m regression

# Coverage, as CI measures it (MAS example; agent gate 90, knowledge store 85)
pytest -c tests/mas/pytest.ini tests/mas -m "not requires_stack" \
  --cov=src/services/mas --cov-branch --cov-fail-under=85 --cov-report=term-missing

# Evaluation set and benchmark tools (hermetic)
python -m pytest tests/eval -q -p no:cacheprovider

# CI wiring
python -m unittest discover -s tests/ci -v

# Installer
python -m unittest discover -s installer/tests -t .    # what the release workflows run
pytest installer/tests                                 # also works

# Lint, as CI runs it
pip install ruff==0.16.6
ruff check src tests scripts installer packaging

# Web client
cd src/services/web-client
npm run lint        # eslint .
npm run typecheck   # tsc --noEmit -p tsconfig.json
npm test            # vitest run
```

Use `run-all.sh`. `scripts/test/run-mas.sh`, `run-agent.sh` and `run-knowledge-store.sh` change to `scripts/` instead of the repository root, so they cannot find `tests/`.

### Known failures on Windows

Five agent tests fail on Windows only. CI runs on Linux. All are in `tests/agent/unit/test_reasoning_agents_coverage.py`:

- `test_resolve_local_model_dir_explicit` (it compares a POSIX path string)
- `test_returns_decoded_generation`
- `test_no_attn_mask_and_no_cuda_and_empty_bad_words`
- `test_decide_causal_path_no_injected_model`
- `test_decide_truncates_long_context_in_causal_path`

### Coverage

Measured on 11/11/2026 at commit `238cdae` (`main`, merge of PR #65). This is the commit of the latest successful CI run on `main`: [run 42213357963](https://github.com/Horus-EIP/horus/actions/runs/42213357963), 06/11/2026, event `push`, all jobs green including `Coverage summary`.

**The figures below are a local run, not read from that CI run.** GitHub's jobs and logs API returned HTTP 502 for that run every time it was tried on 11/11/2026, and a green run uploads no coverage artifact (see below), so its summary could not be read from here. The local run uses the CI commands, the CI gates and `scripts/ci/coverage-line.py`, on Windows with Python 3.11.17 (`src/services/PYTHON_VERSION`). It matches CI closely: the LLM mock gives exactly the figures of the 13/10 CI run (98.0 % and 97.40 %), and MAS, agent and knowledge store differ by 0.1 to 0.3 points. Replace this table with the run's own summary once it can be read (open the run, then the `Coverage summary` job).

| Service | CI gate (`--cov-fail-under`, with `--cov-branch`) | Lines | Lines and branches | Tests (local run) |
|---|---:|---:|---:|---|
| MAS | 85 % | 93.8 % | 92.62 % | 1728 passed, 2 skipped |
| Agent | 90 % | 94.8 % | 94.01 % | 809 passed, 2 skipped |
| Knowledge store | 85 % | 92.3 % | 90.93 % | 374 passed, 1 skipped (the real FastEmbed test; CI downloads the model and runs it) |
| Installer | none | 79.5 % | 77.28 % | 785 passed, 21 skipped, 1 failed (`test_valkey_password.py::TheTemplateShipsNoPassword::test_init_env_can_enable_lan_access`, a Windows run) |
| LLM mock | 90 % | 98.0 % | 97.40 % | 164 passed |

These replace the figures of 13/10/2026 (run #274 on `Sprint#1_September2026_Tek5`, commit `047fd47`), which were stale: MAS 92.69 %, agent 94.06 %, knowledge store 90.72 %, installer 77.00 %, LLM mock 97.40 % (lines and branches). The README still publishes that older table.

Each test job's summary gives two figures. Lines is the line rate of the coverage report. Lines and branches is the total a job's gate compares with its minimum (`test-installer` has no gate): with `--cov-branch` it counts lines and branches together, which usually makes it the lower of the two, and it is the same as the job log's `Total coverage`. `scripts/ci/coverage-line.py` computes it from the coverage report as (lines covered + branches covered) / (lines + branches), and `tests/ci/test_coverage_line.py` checks it against a real pytest-cov gate. The gate rounds it to a whole percent before comparing, since no `precision` is set: 84.6 % passes a gate of 85, although pytest-cov's log line then says the 85 % was not reached. What counts as code is set in `pyproject.toml` (`[tool.coverage.*]`: tests, alembic and migrations are left out). Each CI run writes a coverage table to its summary (job `coverage-summary`). A MAS, agent or knowledge-store job that fails also uploads its reports, the HTML one included, as `coverage-mas`, `coverage-agent` or `coverage-knowledge-store`, kept 3 days; a green run uploads nothing.

#### Why these targets

- The gates are a floor, not a goal. They sit 5 to 8 points under what is measured: MAS 85 against 92.62, agent 90 against 94.01, knowledge store 85 against 90.93, LLM mock 90 against 97.40. A change that drops a service by more than that fails CI; a small drop does not.
- The agent gets the highest gate (90) because its tests cover the in-process model and routing code, which is mostly logic with no network or database to mock. MAS and the knowledge store get 85 because both drive a database, Redis, RabbitMQ or Chroma, whose start-up and error paths are hard to reach in unit tests. The LLM mock (90) is small and has no external system.
- The installer has no gate because part of it can only run on a real machine: `preflight.py` (60.5 %), `hardware.py` (48.9 %) and `smoke.py` (54.7 %) read disks, ports, GPUs and a running stack. A number there would measure the CI runner, not the code.
- No document records why the numbers are exactly 85 and 90; the repository only says they are fixed per service and that gates were a fast way to force testing (ADR-005, A7). The reasons above are read from the measured figures and the code, not from a decision record.
- The numbers do not tell if the tests check anything. ADR-005 A7 accepts the gates and names the weakness: some tests were written to raise the number, and the acceptance tests still found two unusable features while coverage was high. This is why the next section looks at the critical path on its own.
- The gate values are kept by `tests/ci/test_cpu_torch_build.py` (`test_the_coverage_gates_are_kept`), so lowering one in `ci.yml` fails a test.

#### Critical-path share

The critical path and the sensitive parts are defined in section 1. The table maps them to the code and gives their coverage, from the same local run (lines and branches together, as the gate counts them).

| Part of the critical path or sensitive area | Code | Lines | Lines and branches |
|---|---|---:|---:|
| Auth and access control (login, JWT, roles, data isolation) | MAS `auth/`, `users/`, `conversations/`, `tasks/task_access.py` | 92.9 % | 90.52 % |
| Task routing and chat | MAS `tasks/` (without `task_access.py`), `chat/` | 97.3 % | 95.95 % |
| Document upload, search, deletion | Knowledge store `app/api/`, `app/chroma_db/` | 93.1 % | 92.34 % |
| Agent execution and routing | Agent `app/agent_server/`, `app/ai_agents/` | 94.9 % | 94.08 % |
| **Critical path without the installer** | the four rows above | | **94.13 %** |
| Installer preflight, hardware and profile choice | `installer/preflight.py`, `hardware.py`, `profiles.py` | 66.8 % | 63.38 % |
| **Critical path with the installer** | all five rows | | **90.04 %** |
| Everything else measured (the four suites above, installer included) | | | 85.51 % |
| All four suites together | | | 88.06 % |

The critical code is 56 % of the lines and branches measured in the four suites (12,350 of 21,901), and it is covered better than the rest (90.04 % against 85.51 %). Three points to read from it:

- The part of the critical path that gets the least coverage is the installer: its preflight, hardware choice and smoke test are 49 to 61 % covered, and `installer/smoke.py`, which walks the whole path at the end of an install, is 54.7 %. That code needs a real machine; the reproducibility test and the end-to-end CI job (`e2e-mock`) are what check it.
- In auth, `auth/routes.py` is the weak file: 78.0 % of lines and 25.0 % of branches. `auth/auth_tool_functions.py` has 91.9 % of lines and 70.5 % of branches. The branches of the login and token code are where a missing test matters most. This is not covered by any gate.
- The licence key is not built yet (section 1), so it has no coverage to report.

Method: coverage XML of the four runs, files grouped by path, (lines covered + branches covered) / (lines + branches) per group. The grouping is ours; it is not a CI check. The LLM mock is left out because it is test tooling. The coverage reports were made with the commands of the CI jobs (`--cov=src/services/mas`, `agent`, `knowledge-store`, `--cov=installer`, with `--cov-branch`).

### Grounding evaluation

`tests/eval/testset.yaml` holds 100 questions on the five documents of `demo_assets/`: 47 lookup, 22 numeric, 15 multi-hop, 10 not in the corpus (the answer must say the documents do not contain it) and 6 direct answers. An answer is correct when every `answer_patterns` regex matches; the source must be `expected_source`. Details: `tests/eval/README.md`.

`scripts/eval/run-eval.py` asks them on a live stack and writes `benchmarks/<label>-<date>.json`. Full options and the report format: `benchmarks/README.md`.

```bash
pip install httpx websockets pyyaml
python scripts/eval/run-eval.py --label eval-cpu16-standard --reference cpu16 --sample-resources
python scripts/eval/run-eval.py --mode retrieval --label eval-cpu16-retrieval   # knowledge store only, no LLM
```

- The stack must be up, with each `demo_assets/` file in the knowledge store exactly once. The runner checks this and stops otherwise.
- It logs in with `SUPER_USER_USERNAME` and `SUPER_USER_PASSWORD` from the environment, or `--username` and `--password`.
- `--label` is required.
- Compare two runs with `python scripts/benchmarks/compare-benchmarks.py BEFORE.json AFTER.json`, and only runs with the same test set version.

---

## 7. Integration checks

`scripts/integration-checks/` holds the checks that go beyond one service. CI does not run them; run them by hand before a merge that touches several services, and before a release. How to start a stack for them, their settings and what to do when they fail: [scripts/integration-checks/README.md](scripts/integration-checks/README.md).

```bash
pytest scripts/integration-checks/ -v                          # needs the live stack (mock AI mode is enough)
pytest scripts/integration-checks/ -v -m "not requires_stack"  # the hermetic ones only
```

- The folder has its own `pytest.ini` and `conftest.py`: files follow the `test_<service>_*.py` naming convention, and the conftest configures the appropriate service import path (MAS and the agent both have a top-level `core` package). No manual `PYTHONPATH` configuration is required.
- The **live** checks are marked `requires_stack`. When MAS or the knowledge store does not answer, each fails with the reason; none is skipped. They write to the stack, so they also refuse a target that is not on this machine or not in mock AI mode, and the Postgres check writes only to the database holding the probed MAS's site ID.
- The **hermetic** ones run MAS or agent code in-process, mocked, as the suites under `tests/` do.
- Passed on 18/11/2026 against a mock-AI stack: 200 passed, 2 skipped (two decomposition tests that need torch and a GPU).

---

## 8. What CI enforces

**`ci.yml`** runs on every pull request, on pushes to `main` and to the Epitech repository's `master`, and by hand. A new commit on a pull request cancels that pull request's run still in progress; runs on `main` and `master` are never cancelled.

| Job | What it runs |
|---|---|
| `lint` | `ruff check src tests scripts installer packaging opensource`, ruff 0.16.6 |
| `security` | bandit 1.9.4 (`bandit -c pyproject.toml`) on `src/`, `installer/` and `scripts/`: the full report goes to the job summary, then the job fails on a high-severity finding (`-lll`) |
| `versions` | `python -m unittest discover -s tests/ci -v`, then `python scripts/ci/check-versions.py` |
| `licences` | The licence scripts' tests, `scripts/licences/third_party_notices.py --check`, then `scripts/licences/check_licences.py`: fails on GPL, AGPL or SSPL in the Python packages, the web client's production dependencies or the desktop app's crates (LGPL is a warning) |
| `bench-kit` | On Python 3.10 and 3.13: installs `opensource/horus-bench-kit` alone in a fresh venv, runs its tests against the installed package, builds its zip (`make-zip.py`), then `tests.ci.test_bench_kit` checks the kit holds no Horus content |
| `cpu-build-wiring` | `python -m unittest discover -s tests/ci -p "test_cpu_torch_build.py" -v` |
| `cpu-images` | Builds the mas, agent and knowledge-store images through the CPU overlay; fails on any CUDA package or torch (`scripts/ci/check-cpu-image.py`) |
| `test-mas` | MAS tests, `-m "not requires_stack"`, coverage at least 85 % |
| `test-agent` | Agent tests, coverage at least 90 % |
| `test-knowledge-store` | Knowledge-store tests, coverage at least 85 %. It downloads the BGE model first (cached between runs) and sets `HORUS_REQUIRE_MODEL_TESTS=1`, so `tests/knowledge_store/unit/test_real_fastembed.py` runs real search with FastEmbed instead of skipping |
| `test-installer` | `pytest installer/tests` with coverage, no gate |
| `test-llm-mock` | `tests/llm_mock`, coverage at least 90 %, then `tests/contract` on the mock |
| `coverage-summary` | Collects the coverage line of the five test jobs (lines, and lines and branches, the figure the four gated jobs check); needs no artifact |
| `e2e-mock` | Builds every image of the stack and starts it with `docker-compose.mock.yml` and `docker-compose.monitoring-off.yml`, so no model runs: `llm-mock` answers and embeds, spaCy and monitoring are off. Uploads `demo_assets/`, runs `installer/smoke.py` and requires its 9 steps, checks that `/system/ai` says mock, mock embeddings, spaCy off and monitoring off, and fails if any service logged a model load (`scripts/ci/no-model-loads.py`); reports its duration |

**`eval-testset.yml`** runs `pytest tests/eval -q` on the same pushes and pull requests, when the evaluation files change (section 2.6).

**`desktop-release.yml`** and **`images.yml`** run the installer tests on a `v*` tag or by hand.

| Check | Today | Target |
|---|---|---|
| `ruff check` | Yes | |
| Python tests with coverage gates (MAS 85, agent 90, knowledge store 85) | Yes | |
| Coverage table on every run; the MAS, agent and knowledge-store reports when that job fails | Yes; the figures in this file are those of 11/11/2026, the README still publishes those of 13/10/2026 | |
| Evaluation set checks | Yes, when its files change | |
| Web client: `npm run lint`, `npm run typecheck`, `npm test` | No | Add a CI job |
| Installer tests on every PR | Yes | |
| `ruff format --check` | No (pre-commit only, ruff v0.6.9 there) | Add to CI |
| Type checking (mypy) | No | Start with MAS auth and new code |
| bandit | Yes, fails on high severity | Fail on medium too, once the 32 medium findings are fixed |
| Smoke test | Yes, on the mock model server (`e2e-mock`) | On a real model by hand before a release |
| Integration checks, grounding evaluation | No (live stack) | Run by hand before a release |

Details of each job: "CI pipeline" in `docs/operations.md`. The workflow files remain the source of truth.

---

## 9. Test data and models

- **Only fictional data:** the five documents in `demo_assets/` and the ATP test accounts. Never real customer documents.
- **Unit and API tests mock the heavy libraries and the services.** `tests/mas/conftest.py` replaces torch, transformers and bitsandbytes and uses an in-memory SQLite database; fakeredis stands in for Redis and RabbitMQ is mocked. `tests/knowledge_store/conftest.py` replaces spaCy, ChromaDB and FastEmbed, except for `unit/test_real_fastembed.py`, which runs the real BGE model in a process of its own. Otherwise real models run only in the evaluation, the integration checks and the smoke test of a real install: CI's smoke test runs with no model.
- **LLM checks test facts, not wording:**
  - the cited source file name is present
  - the key figures are present (regex patterns, `\b` before numbers)
  - out-of-corpus questions get the refusal
- **Keep the answer cache off for evaluations and timing runs.** It is off unless `AGENT_RESPONSE_CACHE` is set to `1`. Its key does not include the model file, so with the cache on a run could score answers cached for another model.
