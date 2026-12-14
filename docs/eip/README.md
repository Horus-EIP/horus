# EIP Tech 5: jury deliverables

This folder is the index of what the EIP Technical Track jury looks at, for the *EIP Student Guide, Technical Track, Tech 5 (2026/2027)*. Start with [objectives-audit.md](objectives-audit.md): it checks every item of the guide and links its evidence.

---

## Map: objective → documents

| Objective | What the guide asks for | Where it lives |
|---|---|---|
| **1. Open the project:** open source, documentation and community | What to open and why, the licence, documentation for newcomers, a reproducibility test, issues for newcomers, calls for contributions, outside contributions, governance and what comes next, measuring the opening | [ADR-004](../adr/ADR-004-closed-source-licence.md) and [ADR-007](../adr/ADR-007-open-source-benchmark-kit.md) + [Horus-EIP/horus-bench-kit](https://github.com/Horus-EIP/horus-bench-kit) + [README](../../README.md) + [CONTRIBUTING.md](../../CONTRIBUTING.md) + [CONTRIBUTORS.md](../../CONTRIBUTORS.md) + [VERSIONING.md](../../VERSIONING.md) + [reproducibility-test.md](reproducibility-test.md) + [community-outreach.md](community-outreach.md) + [opening-metrics.md](opening-metrics.md) |
| **2. Ensure quality:** testing, robustness and ownership of the code | Testing policy, coverage, regressions caught, input validation and failure handling, resilience scenarios, CI, code-quality measurement, technical debt, code review | [TESTING.md](../../TESTING.md) + [regressions.md](regressions.md) + [failure-cases.md](failure-cases.md) + [resilience.md](resilience.md) + [validation-and-error-handling.md](../validation-and-error-handling.md) + [retries.md](../retries.md) + [logging.md](../logging.md) + [ci-and-branches.md](../ci-and-branches.md) + [static-analysis-baseline.md](static-analysis-baseline.md) + [static-analysis-final.md](static-analysis-final.md) + [ADR-005](../adr/ADR-005-accepted-quality-debt.md) |

---

## Files in this folder

### Tech 5

| File | What it is | Status |
|---|---|---|
| [objectives-audit.md](objectives-audit.md) | **Start here.** Every item of the Tech 5 guide, its status and its evidence, and what is left. | Live: update before each mentor session and before the defence |
| [reproducibility-test.md](reproducibility-test.md) | Protocol and form for someone outside Epitech who installs Horus from the README and the installer, and the runs so far. | Run 2 (ATP v8 peer testers, 26 to 29/11/2026) done; a run watched with a timer is still to do |
| [community-outreach.md](community-outreach.md) | Where we called for contributions, with each post, its date and the replies. | Live |
| [opening-metrics.md](opening-metrics.md) | Traffic of the two repositories, outsiders who interacted and contributions received, in dated snapshots. | Live: add a snapshot before each session |
| [regressions.md](regressions.md) | Regressions found by the acceptance tests and caught by CI, with the failing test or job, the fix and the runs. | Live |
| [failure-cases.md](failure-cases.md) | Table of failure cases: what the system does, what the user sees, what is logged, and which test covers it. | Live |
| [resilience.md](resilience.md) | Two failure scenarios run on the mock stack: expected, actual, what the user saw, what was logged, recovery. | Live |
| [static-analysis-baseline.md](static-analysis-baseline.md) | What each analysis tool reported on 11/11/2026, the rules adopted and the rules disabled. | Frozen snapshot |
| [static-analysis-final.md](static-analysis-final.md) | The same tools on 03/12/2026, compared with the baseline, and what was fixed in between. | Frozen snapshot |
| [licensing-issuer-operations.md](licensing-issuer-operations.md) | Offline issuer roles, encrypted key custody and backup, restore drills, signing, rotation and compromise response. | Procedure drafted; complete the ceremony before production issuance |
| [licensing-rules.md](licensing-rules.md), [licensing-development.md](licensing-development.md), [license-key-format.md](license-key-format.md) | How the licence key works, for users and for developers. | Live |

### From Tech 4 (2025/2026), kept as evidence

| File | What it is |
|---|---|
| [tech-watch.md](tech-watch.md) | Sources we follow and technologies evaluated. |
| [community-contributions.md](community-contributions.md) | Log of upstream contributions and ready-to-post drafts. |
| [protection-plan.md](protection-plan.md) | Protection inventory, legal and technical layers. |
| [diffusion-strategy.md](diffusion-strategy.md) | What is public, what is under NDA and what stays internal. |
| [performance.md](performance.md) | KPIs, benchmark scripts and the optimisation log. |
| [code-vs-docs-audit.md](code-vs-docs-audit.md) | Audit of documentation drift, May 2026. Archived: already acted upon. |

The Tech 4 objectives audit is in the history of [objectives-audit.md](objectives-audit.md).

---

## Files that live elsewhere

| Artifact | Where |
|---|---|
| `CHANGELOG.md`, `CONTRIBUTING.md`, `CONTRIBUTORS.md`, `TESTING.md`, `VERSIONING.md` | Repository root, where GitHub shows them |
| ADRs, one per decision | [../adr/](../adr/) |
| The open-source benchmark kit | [Horus-EIP/horus-bench-kit](https://github.com/Horus-EIP/horus-bench-kit), synced into `opensource/horus-bench-kit/` |
| CI history | [Actions](https://github.com/Horus-EIP/horus/actions) of Horus-EIP/horus |
| Signed NDAs and Contributor Agreements, the OpenTimestamps proof | The team's private folder: they hold personal data |
| ATP results and tester feedback | Kept outside this repository: they hold the testers' names |
| The EIP guides we are graded against | The team's private repository: they are Epitech's documents |

---

## Maintenance

- Update [objectives-audit.md](objectives-audit.md) before each mentor session (deliverables go to the mentor 48 hours before) and before the defence.
- Add a dated snapshot to [opening-metrics.md](opening-metrics.md) at the same time: GitHub keeps traffic for 14 days only.
- The static-analysis reports and `code-vs-docs-audit.md` are frozen; write a new report rather than editing one.
