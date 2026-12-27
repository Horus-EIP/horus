# CI and branches

How a change travels from a branch to the Epitech repository, and what CI checks on the way.\
How to send a change is in [CONTRIBUTING.md](../CONTRIBUTING.md); how the maintainers decide is in its section 7.

A pull request that adds, removes or changes a CI job, a workflow or a branch rule updates this page in the same pull request.

---

## The repositories and their branches

| Repository | Branch | What it is | How it changes |
|---|---|---|---|
| `Horus-EIP/horus` (private) | `main` | The working branch: every change lands here first. | Pull requests only, merged by a maintainer. |
| | `issue-<number>-<short-description>` | One branch per issue, in the repository or in a contributor's fork. | Its author pushes to it. GitHub deletes it after the merge (branches in a fork are deleted by their owner). |
| `EpitechPromo2027/G-EIP-600-BAR-6-1-eip-loup.marquez` (Epitech) | `master` | The graded copy: what the jury and the mentor read. | Sync pull requests from `main` only (below). Nobody commits there directly. |
| | `archive/Year_2025-2026` | The branches of the 2025–2026 school year, gathered into one when the repository was cleaned up in September 2026. | Nobody: it is frozen. |
| `Horus-EIP/horus-bench-kit` (public) | `main` | The open-source benchmark and evaluation kit. | Pull requests; its ruleset makes GitHub enforce one approval and green CI ([The benchmark kit](../CONTRIBUTING.md#the-benchmark-kit)). |

In a clone, `origin` is `Horus-EIP/horus` and `epitech` is the Epitech repository.

```mermaid
flowchart LR
    I[Issue] --> B["issue-N branch"]
    B -->|"pull request: CI green, 1 approval, merge commit"| M["main (Horus-EIP/horus)"]
    M -->|"sync pull request, merge commit"| E["master (Epitech repository)"]
```

---

## Merge commits, never squash

Every pull request, in every repository, is merged with **Create a merge commit**. Squash and rebase merging are turned off in `Horus-EIP/horus`.

- **The changelog cites commit ids.** A squash merge writes a new commit and leaves the pull request's own commits out of the branch, so the ids `CHANGELOG.md` cites would no longer be in its history.
- **It keeps who wrote what.** Every commit keeps its author, which `CONTRIBUTORS.md` and the who-made-what documents rely on.
- **It's why we stopped squashing.** Until September 2026 the Epitech repository squash-merged its pull requests; the commits of those pull requests are now reachable only through the pull requests themselves.

---

## From `main` to the Epitech `master`: the sync pull request

After a batch of merged work (for example after the weekly meeting, or before a follow-up with the mentor), one maintainer sends `main` to the Epitech repository:

```bash
git switch main
git pull --ff-only origin main
git push epitech main:sync/2026-10-20
```

1. In the Epitech repository, open a pull request from `sync/<date>` to `master`. Its description lists the pull requests of `Horus-EIP/horus` it brings.
2. Another maintainer reviews it, as for any pull request; CI runs in the Epitech repository too.
3. Merge it with **Create a merge commit**, then delete the `sync/<date>` branch.

The sync merge commit stays in `master`: it carries no change of its own, so `main` doesn't need it, and the next sync pull request merges cleanly without it. `main` changes only through pull requests in `Horus-EIP/horus`.

---

## What CI runs

The workflows are in `.github/workflows/`; each sync pull request brings the same files to the Epitech `master`.

| Workflow | Runs on | What for |
|---|---|---|
| `ci.yml` | Every push to `main` or `master`, every pull request, and by hand | The jobs below, including Semgrep's security report; SonarQube analysis runs on `main` pushes when configured. |
| `gitleaks.yml` | Every push to `main` or `master`, every pull request, weekly, and by hand | Gitleaks scans commits introduced by pushes and pull requests, scans the complete Git history weekly, and scans current files on a manual run. |
| `trivy.yml` | Every push to `main` or `master`, every pull request, weekly, and by hand | Reports high/critical infrastructure misconfigurations and dependency vulnerabilities; blocks fixable high/critical dependency vulnerabilities. |
| `eval-testset.yml` | The same, but only when the evaluation files change: `demo_assets/`, `tests/eval/`, `scripts/eval/`, `scripts/benchmarks/`, the two benchmark scripts in `scripts/perf/`, the bench kit or the workflow itself | **Tests · Eval test set:** the test set, its runner and the bench kit's tests |
| `images.yml`, `desktop-release.yml` | A `v*` tag, and by hand | The release: Trivy reports high/critical vulnerabilities and blocks images with fixable ones before push; then service images, source bundles and the desktop app are released ([VERSIONING.md](../VERSIONING.md)); RC tags also run the full GPU evaluation on a `horus-gpu-8gb` self-hosted runner when one is registered |

On a pull request, a new push cancels the run still going for that pull request; runs on `main` and `master` are never cancelled. A pull request from a fork waits until a maintainer clicks **Approve workflows to run**, at every push.

### Dependency update PRs

Dependabot is configured in `.github/dependabot.yml` and checks weekly for updates to GitHub Actions, Python packages, npm packages, Cargo crates and Docker base images. Minor and patch updates are grouped; major updates remain separate. Enable **Dependabot alerts** and **Dependabot security updates** in the repository's **Settings → Code security and analysis** to receive security alerts and automatic security-fix PRs.

### Code-analysis reports

- **Semgrep · Security report** runs in `ci.yml` on pushes and pull requests. It writes text, JSON and SARIF reports, shows the text report in the job summary, and uploads all three for seven days. The local equivalent is `pip install semgrep==1.188.0`, then `bash scripts/ci/run-semgrep.sh`; registry telemetry is disabled.
- **SonarQube · Quality report** analyzes the `main` branch and imports Python and web-client coverage. SonarQube Community Build does not analyze pull requests or multiple branches, so it runs only after a push to `main`. For PRs, Ruff, ESLint, TypeScript, unit tests and Semgrep still run in CI.

To run SonarQube locally, copy `src/infra/.env.sonar.example` to `src/infra/.env.sonar`, set a long database password, and start the server:

```bash
docker compose --env-file src/infra/.env.sonar -f src/infra/docker-compose.sonar.yml up -d sonarqube
```

Wait for `http://localhost:9000`, create the project with key `Horus-EIP_horus`, generate a project analysis token, and put it in `SONAR_TOKEN` in `src/infra/.env.sonar`. Then run `bash scripts/ci/run-sonar-local.sh`. The script starts the local server if needed, imports any coverage reports already present, and scans the repository. `src/infra/.env.sonar` is ignored by Git; do not commit it.

For CI, set the GitHub Actions variable `SONAR_HOST_URL` and secret `SONAR_TOKEN`. The server must be reachable over HTTPS from GitHub-hosted runners; the Compose file in `src/infra` binds port 9000 to localhost, so put a TLS reverse proxy in front rather than exposing port 9000 directly. The Sonar job is skipped until `SONAR_HOST_URL` is set. SonarQube needs at least 4 GB of RAM to start and 8 GB is recommended for production; check the existing VM's available resources before deploying it. This repository change does not install or start anything on that VM.

CodeQL is not configured. GitHub's [code-scanning alerts for private repositories](https://docs.github.com/en/code-security/concepts/code-scanning/codeql/codeql-code-scanning) require GitHub Code Security; Semgrep is used here to provide a downloadable SAST report without that prerequisite.

### The jobs of `ci.yml`

| Job | What it checks |
|---|---|
| Lint (ruff) | `ruff check` (ruff 0.16.6) on `src`, `tests`, `scripts`, `installer`, `packaging` and `opensource`. |
| Security (bandit) | bandit 1.9.4 on `src/`, `installer/` and `scripts/`, without the tests and `scripts/integration-checks/`. Every finding goes to the job summary; the job fails on a high-severity one. |
| Semgrep · Security report | Semgrep 1.188.0 scans applicable languages with the `p/security-audit` ruleset and metrics disabled. The report is visible in the job summary and downloadable as text, JSON and SARIF artifacts. Findings are reported but do not fail the job. |
| Version numbers match VERSION | The `tests/ci` suite, then every version number in the repository against `VERSION`. |
| Licences | `THIRD_PARTY_NOTICES` is up to date, and there is no GPL, AGPL or SSPL licence among the Python packages, the web client and the desktop app. |
| Web client quality | In `src/services/web-client`, on Ubuntu 24.04 with Node.js 24: `npm ci`, then `npm run format:check` (Prettier), `npm run lint` (ESLint), `npm run typecheck` (`tsc --noEmit`) and `npm run test:coverage` (vitest). It checks formatting, lint, types and unit tests, and uploads LCOV coverage for SonarQube. |
| Bench kit (standalone, Python 3.10 and 3.13) | The kit installed on its own, its tests, its zip, and no Horus content in it. |
| CPU build wiring | The torch pin, the Dockerfiles, the CPU overlay and the image job. |
| CPU image · mas, agent, knowledge_store | Each image builds through the CPU overlay, with no CUDA package and no torch; its size and build time go to the job summary. |
| Tests · MAS, Agent, Knowledge Store, Installer, LLM mock | Each part's tests with coverage, on its image's Python (the service's own `PYTHON_VERSION`, or `src/services/PYTHON_VERSION` for the installer). Minimum coverage, lines and branches: 85 %, 90 %, 85 %, none and 90 % ([TESTING.md](../TESTING.md)). LLM mock also runs the contract tests. All five upload coverage XML and JUnit reports for SonarQube, kept 3 days; MAS, Agent and Knowledge Store also upload HTML coverage reports. |
| End to end · mock AI | The whole stack in mock AI mode, with no model: the demo documents uploaded and `installer/smoke.py` run ([docs/mock-ai.md](mock-ai.md)). It took 7 to 10 minutes in our runs; the job is stopped after 40 (`timeout-minutes`). |
| Coverage summary | One table with the coverage of the five test suites, in the run's summary. |
| SonarQube · Quality report | On pushes to `main` only, when `SONAR_HOST_URL` and `SONAR_TOKEN` are configured: analyzes Python and TypeScript and imports the coverage reports from the test jobs. The report link is added to the job summary. |

### Not in CI yet

| Check | Issue |
|---|---|
| `ruff format --check` | B-41, [#18](https://github.com/Horus-EIP/horus/issues/18) |
| mypy | B-43, [#20](https://github.com/Horus-EIP/horus/issues/20) |
| The integration checks in `scripts/integration-checks/`, which need a live stack | B-115, [#23](https://github.com/Horus-EIP/horus/issues/23) |

### What GitHub enforces

> **Update, 11 November 2026, evening:** the repository was switched to private. On GitHub's free plan, rulesets are not enforced on private repositories, so the rules below are set up but not active. Meanwhile the team keeps them by hand, as before: no merge without an approval and a green CI.

Since 11 November 2026 a ruleset on `main` of `Horus-EIP/horus`, "Main: pull request, 1 approval, CI green", makes GitHub refuse a merge into `main` unless:

- the change comes through a pull request with **1 approval**, and
- these 17 jobs of `ci.yml` have passed: Lint (ruff), Security (bandit), Version numbers match VERSION, Licences, Bench kit (standalone, Python 3.10), Bench kit (standalone, Python 3.13), CPU build wiring, CPU image · mas, CPU image · agent, CPU image · knowledge_store, Tests · MAS, Tests · Agent, Tests · Knowledge Store, Tests · Installer, Tests · LLM mock, End to end · mock AI, Coverage summary.

Only jobs that run on every pull request are required. `Eval test set` runs only when the evaluation files change, so it is not required: a pull request that doesn't touch them would wait for it forever. A job added to `ci.yml` is not required until someone adds it to the ruleset (Settings, Rules, Rulesets). Add a new all-PR job to the ruleset when it should gate merges and ruleset enforcement is available. Nobody can bypass the ruleset. A second ruleset, "Block Force Push Everywhere", refuses force pushes on every branch.

The standalone `Gitleaks · secret scan` and `Trivy · source` checks are not part of those 17 `ci.yml` jobs. Add them as required status checks in the ruleset when the repository plan enforces rulesets for private repositories.

`Semgrep · Security report` runs as a `ci.yml` job but is not currently a required status check. Add it to the ruleset if the team wants the report job itself to block merges when ruleset enforcement becomes available.

What the ruleset does not enforce: the second approval for changes to authentication, permissions or the installer's security checks, and review by the owners named in `.github/CODEOWNERS`. Those two stay our own rule ([How we merge](../CONTRIBUTING.md#how-we-merge)). On the public bench kit, its own ruleset enforces one approval and green CI.

Before the ruleset, nothing was enforced and we held ourselves to the rule; [a case where it failed is below](#when-a-merge-went-through-red).

---

## CI stopped a broken change

**Pull request [#47](https://github.com/Horus-EIP/horus/pull/47), "bandit security scan in CI" (issue #19), 14 October 2026.**

- **What happened.** The pull request added the bandit job and fixed what it reported. Its first full run on the pull request, [run 38527572357](https://github.com/Horus-EIP/horus/actions/runs/38527572357) (commit `b004260`, 07:19 UTC), failed on one job: [Tests · MAS](https://github.com/Horus-EIP/horus/actions/runs/38527572357/job/115731455348). The sixteen other jobs passed. The job log is no longer readable (GitHub's API answers HTTP 502), and it reports only "Process completed with exit code 1".
- **Cause (from the fix, not from the log).** The change to the bandit findings altered how `alembic_helper` runs its commands, from a shell string to an argument list with no shell. The MAS unit tests of that helper still expected the old call.
- **Fix.** Commit `2364f18`, before the merge, updated `tests/mas/unit/test_crud_users_setup_coverage.py` (the `run_command` and `main` tests now expect `["alembic", "current"]` and `shell=False`) and the other bandit fixes (`installer/smoke.py`, `pyproject.toml`, `scripts/licences/fetch-gpl-sources.py`, `ci.yml`).
- **Result.** [Run 38544419308](https://github.com/Horus-EIP/horus/actions/runs/38544419308) on `2364f18` (09:43 UTC) was green. The pull request was merged at 10:08 UTC (merge commit `dc10d9f`).

The red run is what kept the broken tests out of `main`: the change was fixed on its branch and merged green.

### When a merge went through red

**Pull request [#54](https://github.com/Horus-EIP/horus/pull/54), 21 October 2026.** It was merged while 14 of its CI jobs were red, during the GitHub billing outage of that day (the CPU image jobs were skipped). Nothing stopped it, because GitHub did not enforce checks. This is why the ruleset above exists: today GitHub would have refused that merge.

---


## The benchmark kit sync (`sync-bench-kit.yml`)

Every day at 06:23 UTC, and by hand, this workflow copies `Horus-EIP/horus-bench-kit` (`main`) into `opensource/horus-bench-kit/` with `rsync --delete`, so a file removed from the kit is removed here. It never pushes to `main`: it force-pushes the branch `automation/sync-horus-bench-kit` and opens or updates one pull request. Nothing changes in `main` until a maintainer merges that pull request.

| Question | Decision |
|---|---|
| Who owns `HORUS_SYNC_TOKEN`, and what can it write? | One maintainer of `Horus-EIP`, who creates it as a fine-grained personal access token and stores it as a repository secret. It is limited to the repository `Horus-EIP/horus`, with **Contents: read and write** and **Pull requests: read and write**, and nothing else. It expires within 90 days and its owner renews it. A leaked token could push branches, never merge: `main` changes only through a reviewed pull request. |
| Does it replace the subtree process? | Yes. This workflow is now the normal way the kit comes back into `Horus-EIP/horus`. The `git subtree pull` in [CONTRIBUTING.md](../CONTRIBUTING.md#the-benchmark-kit) stays as a manual fallback when the workflow is down. The kit is still changed in its own repository first, never in `opensource/`. |
| Who reviews the sync pull requests? | The pull request is opened with the token, so it is authored by the token's owner, who cannot approve it. Another maintainer reviews and merges it ([How we merge](../CONTRIBUTING.md#how-we-merge)): they read the diff of `opensource/horus-bench-kit/`, check that it only brings changes already merged in the kit repository, and wait for green CI. |

The commit is made as `github-actions[bot]` and names the upstream kit commit in its message; it has no co-author.
