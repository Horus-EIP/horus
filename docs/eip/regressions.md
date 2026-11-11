# Regression log

Every regression gets a failing test first, a docstring saying what broke, how the test checks it and when it was found and fixed, and a row in this file.

| ID | Backlog | What broke | Found in | Regression test (file::name) | Fix commit | Status |
|---|---|---|---|---|---|---|
| F25 | B-48 | `/tasks/new` and the chat file picker crashed ("Duplicate options are not supported") when two knowledge-store documents shared a filename, because the picker used the title as the option value | ATP v7, 18/09/2026 | `tests/mas/api/test_tasks_routes_coverage.py::TestAttachedKnowledgeStoreRefs::test_f25_same_name_documents_dispatch_with_their_doc_ids`, `::TestAttachedKnowledgeStoreRefs::test_f25_filename_only_ref_still_dispatches`, `::TestBuildFilesPayload::test_f25_blank_doc_id_is_not_forwarded`; `src/services/web-client/__tests__/file-attachments.test.tsx` "regression F25 duplicate knowledge-store file names" (9 tests); `tests/agent/unit/test_consumers_coverage.py::TestResolveAttachedFiles::test_knowledge_store_ref_with_doc_id_is_resolved_by_its_doc_id` | `0b93375` | Fixed on `Sprint#1_September2026_Tek5`, in review |
| F28 | B-49 | Total Tasks in the task stats counted subtasks, so it disagreed with the Recent tasks list; the stats also had an always-zero `timeout` count | ATP v7, 18/09/2026 | `tests/mas/api/test_tasks_routes_coverage.py::TestQueueStatsHelper::test_f28_queue_stats_count_root_tasks_not_subtasks` | `ff82920` | Fixed on `Sprint#1_September2026_Tek5`, in review |
| F7 | B-50 | Back after logout showed the logged-in view again: the navbar logged out without the auth context, the login redirect kept the protected page in the history, and a page restored from the back-forward cache did not check the session | ATP v7, 18/09/2026 | `src/services/web-client/__tests__/navbar-logout.test.tsx` "regression F7 navbar logout", "regression F7 back-forward cache restore" | `905cedb` | Fixed on `Sprint#1_September2026_Tek5`, in review |

For these three the test and the fix are in the same commit, so the history cannot show the test failing first. Run them with `pytest -m regression` for MAS, and by their `describe` names in the web client.

## Regressions caught by CI runs

The three rows above were found by the acceptance tests (ATP), not by CI. This section lists cases where a test job of the `CI` workflow failed on a change and went green after the fix. They were looked for in the pull-request check runs and in the commit history (issue #87, 11/11/2026).

How much can be proved: the failed and green runs and their commits are real and linked. GitHub no longer serves the job logs of these runs (HTTP 502), so the name of the failing test is not recoverable for the first two cases, and the cause is the one given by the fix commit's message and diff. A case is kept only when a failed run, a fix commit and a later green run all exist.

| Date (UTC) | Job that failed | Pull request | What broke (cause as stated by the fix) | Failed run | Fix commit | Green run |
|---|---|---|---|---|---|---|
| 24/10/2026 | `End to end · mock AI` | #72 (licence key, still open) | Three runs in a row failed while the licence process was being added: the end-to-end mock stack has no valid licence. The fix installs an ephemeral test licence in the job (`generate_test_license.py`, a pinned `cryptography`). | [40114660457](https://github.com/Horus-EIP/horus/actions/runs/40114660457) at `d976f5b` (also [40117693519](https://github.com/Horus-EIP/horus/actions/runs/40117693519) at `805c288`, [40120132202](https://github.com/Horus-EIP/horus/actions/runs/40120132202) at `cb6af3a`) | `cb6af3a`, then `77f5940` | [40121960195](https://github.com/Horus-EIP/horus/actions/runs/40121960195) at `77f5940` |
| 29/10/2026 | `Tests · Agent` and `Tests · Knowledge Store` | #65 and #61 (the same failure on both) | The unpinned `pytest` moved to 9.2.0 and broke the agent and knowledge-store test suites. The fix pins `pytest==9.0.3` in each `requirements-test.txt`. | [40873687588](https://github.com/Horus-EIP/horus/actions/runs/40873687588) at `6e12986` (#61), [40874737736](https://github.com/Horus-EIP/horus/actions/runs/40874737736) at `2d0f1de` and [40875517893](https://github.com/Horus-EIP/horus/actions/runs/40875517893) at `873be08` (#65) | `ab715f9` (commit message), carried by `0340ee4` and `503af17` | [40877681955](https://github.com/Horus-EIP/horus/actions/runs/40877681955) at `0340ee4` (#61), [40877787914](https://github.com/Horus-EIP/horus/actions/runs/40877787914) at `503af17` (#65) |

### Failed CI run that was a stale test, not a product regression

| Date (UTC) | Job that failed | Pull request | What broke | Failed run | Fix commit | Green run |
|---|---|---|---|---|---|---|
| 26/10/2026 | `Tests · MAS` | #61 | `tests/mas/unit/test_answer_ai_provider_migration.py` asserted that the migration `d2e6b8f4a1c9` is the single Alembic head. After `main` was merged into the branch, the head was `f8a03b219c7d`, so the test no longer matched the migration chain. The test now names the current head and checks its parent. | [40397147274](https://github.com/Horus-EIP/horus/actions/runs/40397147274) at `0a56249` | `1c3f319` | [40402568010](https://github.com/Horus-EIP/horus/actions/runs/40402568010) at `1c3f319` |

### Not counted

- Lint failures (`Lint (ruff)` on #73 at `6b9e51a`, 06/11/2026) and the bench-kit and version-number failures on the sync PR #78: they are style and sync checks, not tests catching a behaviour regression.
- The failed `CI` runs of 26/10/2026 on `main` after merges #49 and #60 (all jobs failed at once and no step is marked failed; the runs for #58 and #59 could not be read): an infrastructure failure, not a test result.
- `tests/mas/unit/test_app_wiring_coverage.py::test_included_route_flows_through_instrumentator_without_crash`: its docstring says the FastAPI 0.137 change "shipped unnoticed", so it is a test written after a regression, not one that caught it. It comes from the import commit `61ce28a` (24/09/2026), which gives no date or pull request for the original find.

Result: two CI-caught cases, one stale-test case, and none with a recoverable test name. Future cases should follow the rule at the top of this file (failing test first, docstring, row here) and carry the run link.
