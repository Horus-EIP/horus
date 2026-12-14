# EIP Tech 5: objectives audit

**Source guide:** *EIP Student Guide, Technical Track, Tech 5 (2026/2027)*
**Audited:** 03/12/2026, on `main` at `d86f303`
**Scope:** the two mandatory objectives: 1, open the project; 2, ensure quality.
**Status:** ✅ done · ⚠️ partly done · ❌ not done

The Tech 4 audit (Points 1, 2, A and D of the 2025/2026 guide) is in the history of this file, up to commit `d86f303`.

What is open: Horus is closed source ([ADR-004](../adr/ADR-004-closed-source-licence.md)); its benchmark kit is open source under Apache-2.0, in its own public repository, [Horus-EIP/horus-bench-kit](https://github.com/Horus-EIP/horus-bench-kit) ([ADR-007](../adr/ADR-007-open-source-benchmark-kit.md)). Outside contributors work on Horus by invitation, after signing the Contributor Agreement ([CONTRIBUTING.md](../../CONTRIBUTING.md#1-before-you-start)).

---

## What is left

| Item | Objective | What to do |
|---|---|---|
| 2 outside contributions | 1 | 1 of 2 so far (@grovlet, horus-bench-kit#6). One more: a pull request, a documentation fix, a bug report with steps, a third-party review, a translation or a test |
| Record of a reasoned rejection or of requested changes | 1 | None yet: the one contribution was accepted as sent |
| Plan for after the EIP | 1 | Not written: who maintains Horus and the kit after the EIP, under what conditions, or how they are archived |
| No secrets in the history | 1 | No secret scan of the whole history is recorded |

---

## Objective 1: open the project

| Guide item | Status | Evidence |
|---|---|---|
| Explicit choice of what to open, and why | ✅ | [ADR-004](../adr/ADR-004-closed-source-licence.md) (Horus stays closed), [ADR-007](../adr/ADR-007-open-source-benchmark-kit.md) (the kit is open), [diffusion-strategy.md](diffusion-strategy.md) |
| Opened component bounded, reusable, in its own repository | ✅ | [Horus-EIP/horus-bench-kit](https://github.com/Horus-EIP/horus-bench-kit), synced into `opensource/horus-bench-kit/` |
| Licence chosen and justified | ✅ | ADR-004 (Horus licence), ADR-007 (Apache-2.0 for the kit) |
| Licence file, correct and complete | ✅ | [LICENSE](../../LICENSE); the kit's `LICENSE` and `NOTICE` |
| Dependency licences checked | ✅ | [THIRD_PARTY_NOTICES](../../THIRD_PARTY_NOTICES), `scripts/licences/`, the `Licences` CI job; the kit's README, "Dependencies and licences" |
| Who owns what is published | ✅ | ADR-004; the copyright line of the kit's README; [CONTRIBUTORS.md](../../CONTRIBUTORS.md) |
| Landing document, with what it does not do and screenshots | ✅ | [README.md](../../README.md): "What Horus is not", "What it looks like" |
| Installation instructions | ✅ | README "Install", [getting-started.md](../getting-started.md), [operations.md](../operations.md) |
| Contribution instructions, with reply time | ✅ | [CONTRIBUTING.md](../../CONTRIBUTING.md): commit norm, how to send a change, how we merge, "How fast we reply" (3 to 7 days) |
| Reproducibility test by an outsider | ✅ | [reproducibility-test.md](reproducibility-test.md), run 2: two peer testers installed the ZIP alone, in about 48 minutes each from the first try; the disk-check blocker and the README install time and disk figures that changed are recorded |
| Configuration out of the code, no secrets in the repository | ⚠️ | The installer generates `src/infra/.env` from `.env.example` and git ignores it. No scan of the whole history is recorded |
| At least 5 open issues, 3 for a newcomer | ✅ | Horus: 48 open on 03/12/2026, 12 of them `good first issue`: #3, #5, #85, #126, #140, #148, #151 to #156 (the ATP v8 bugs are #136 to #157). Kit: #1, #2, #3, all `good first issue` |
| What is open to proposals and what is not | ✅ | CONTRIBUTING.md §7 "How we decide"; ADR-004 |
| README readable in three minutes, folders, labels | ✅ | README "Repository structure"; labels for bugs, enhancements, `good first issue` and each area |
| 8 to 10 venues, at least 5 calls, follow-up, tracking log | ✅ | [community-outreach.md](community-outreach.md): 15 venues, posts dated 02/10/2026, re-checked 15/10/2026, with the replies and what we did with them |
| At least 2 outside contributions received and handled | ⚠️ | 1: [horus-bench-kit#6](https://github.com/Horus-EIP/horus-bench-kit/pull/6) by @grovlet, merged 24/11/2026 |
| Full record of each contribution | ✅ | Issue #4, pull request #6 and its two reviews, on GitHub |
| Reasoned rejection or requested changes | ❌ | None yet |
| Contributors credited | ✅ | [CONTRIBUTORS.md](../../CONTRIBUTORS.md#external-contributors) |
| Decision rules: approvals, disagreements, releases | ✅ | CONTRIBUTING.md §7 ("Two of three", "All three", "Every decision is a pull request"); [VERSIONING.md](../../VERSIONING.md) |
| Public roadmap | ✅ | [VERSIONING.md](../../VERSIONING.md) §6; the open issues |
| Plan for after the EIP | ❌ | Not written |
| Measure the opening | ✅ | [opening-metrics.md](opening-metrics.md) |

## Objective 2: ensure quality

| Guide item | Status | Evidence |
|---|---|---|
| Critical path identified | ✅ | [TESTING.md](../../TESTING.md) §1 |
| Test strategy: which test for which part, automatic and manual | ✅ | TESTING.md §2 |
| Coverage target, justified, with the critical-path share | ✅ | TESTING.md "Coverage", "Why these targets", "Critical-path share" |
| Team conventions: where tests live, names, when to write them | ✅ | TESTING.md §3 to §5 |
| Automated tests on the critical path on every change | ✅ | `ci.yml`, 17 required jobs ([ci-and-branches.md](../ci-and-branches.md)) |
| Coverage figure, with the critical-path share | ✅ | TESTING.md: 94.13 % on the critical path without the installer, 90.04 % with it |
| At least one integration test of a full flow | ✅ | The `End to end · mock AI` job: the whole stack with the mock model server ([mock-ai.md](../mock-ai.md)) |
| At least 3 regressions caught by the tests, documented | ✅ | [regressions.md](regressions.md): 24/10, 29/10 and 21/11/2026 |
| Outside data checked, invalid data handled and tested | ✅ | [validation-and-error-handling.md](../validation-and-error-handling.md) |
| Failure cases: what the system does, what the user sees, what is logged | ✅ | [failure-cases.md](failure-cases.md) |
| Behaviour when a dependency is down | ✅ | [retries.md](../retries.md), [failure-cases.md](failure-cases.md) |
| At least 2 resilience scenarios, expected and actual | ✅ | [resilience.md](resilience.md) |
| Usable logs | ✅ | [logging.md](../logging.md) |
| CI on every commit or pull request: analysis, format, tests, build | ✅ | `ci.yml`: ruff, `ruff format --check`, bandit, web client lint and type check, the test jobs, the CPU image builds |
| Browsable CI history | ✅ | [Actions](https://github.com/Horus-EIP/horus/actions) of Horus-EIP/horus |
| Merges blocked on failure | ✅ | CONTRIBUTING.md "How we merge"; [ci-and-branches.md](../ci-and-branches.md#what-github-enforces) |
| A case where the pipeline stopped a broken change | ✅ | [ci-and-branches.md](../ci-and-branches.md#ci-stopped-a-broken-change): #47 |
| Analysis tools configured and run in the pipeline | ✅ | `pyproject.toml`, `eslint.config.mjs`, `ci.yml` |
| Baseline and final measurement | ✅ | [static-analysis-baseline.md](static-analysis-baseline.md) (11/11/2026), [static-analysis-final.md](static-analysis-final.md) (03/12/2026) |
| Rules adopted and disabled, with reasons | ✅ | static-analysis-baseline.md §3 and §4 |
| Technical debt log | ✅ | [ADR-005](../adr/ADR-005-accepted-quality-debt.md), status on 03/12/2026 |
| No merge without review by another member | ✅ | CONTRIBUTING.md "How we merge" |
| Evidence of review: comments and change requests | ✅ | The pull requests of Horus-EIP/horus |
| At least 5 pull requests reviewed, across the team | ✅ | 53 merged pull requests since September 2026, 49 with a review |
| A review that led to a change before the merge | ✅ | 14 pull requests had changes requested, for example #47 and #61 to #73 |
