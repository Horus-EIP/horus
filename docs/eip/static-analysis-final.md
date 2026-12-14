# Static-analysis final measurement

This is the end-of-term measurement that goes with the [baseline of 11/11/2026](static-analysis-baseline.md). It runs the same tools, with the same commands and versions, on the current `main`, and says what changed in between and what is still open. No tool config was changed and no finding was fixed to produce it.

| | |
|---|---|
| Date | 03/12/2026 |
| Commit analysed | `d86f30365f2016dbde510217f26d4eed6cd11ed5` (`origin/main`, merge of PR #134) |
| Baseline it is compared with | 11/11/2026, `238cdae83762bfe611ea5435b3ab0194a675ecfd` (merge of PR #65) |
| Where it was run | Windows 11, Python 3.11.17 venv (the version in `src/services/PYTHON_VERSION`), Node 26.13.1 and npm 11.20.0 for the web client |
| Tool versions | ruff 0.16.6, bandit 1.9.4, mypy 2.4.0 (the versions CI pins) |

## 1. Baseline and final, per tool

The commands are the ones of the baseline, section 1.

| Tool | Baseline (11/11/2026) | Final (03/12/2026) | Change |
|---|---|---|---|
| ruff check | 0 findings | 0 findings. "All checks passed!" | none |
| ruff format --check | 405 files would be reformatted, 174 already formatted (579 files) | 0 to reformat, 545 already formatted | **-405** |
| bandit, report | 474 issues: 0 high, 32 medium, 442 low. 46,153 lines | 575 issues: 0 high, 32 medium, 543 low. 50,474 lines | +101, all low, all in `scripts/integration-checks/` (see section 2) |
| bandit, report without `scripts/integration-checks/` | 134 | 134 | none |
| bandit, gate (`-lll`) | passes | passes | none |
| mypy, as CI (`src/services/mas/auth/`) | 0 errors in 4 source files | 1 error in 1 file (5 source files checked) | **+1** (see section 2) |
| mypy, whole MAS (not in CI) | 160 errors in 24 files (101 source files) | 167 errors in 28 files (122 source files) | +7 errors, +21 source files |
| ESLint, web client | 30 problems: 19 errors, 11 warnings | 1 problem: 0 errors, 1 warning | **-29** |
| tsc, web client | 0 errors | 0 errors | none |

### How the numbers were produced

- The Python tools ran in a venv outside the repository, created with `uv` on Python 3.11.17. `ruff==0.16.6`, `bandit[toml]==1.9.4`, `mypy==2.4.0`, the MAS requirements (`src/services/mas/requirements.txt`) and the stub packages of `requirements-test.txt` were installed there.
- bandit ran with `PYTHONUTF8=1`, as in the baseline. The counts come from its JSON report.
- The web client ran from a scratch copy of `src/services/web-client` after `npm ci`, so no `node_modules` was written into the repo.
- Two differences with the baseline run. Node is 26.13.1 here, 20.20.2 for the baseline, and CI used Node 20 at the time. npm 11 skipped the install script of `unrs-resolver`; ESLint and tsc ran without it.

## 2. What changed, and why

**ruff format: 405 files to 0.** Issue [#18](https://github.com/Horus-EIP/horus/issues/18), pull request [#67](https://github.com/Horus-EIP/horus/pull/67), merged 21/11/2026. It formatted the codebase with Ruff 0.16.6 (`2a22533`, then `8d77c69` for the files merged from `main` in the meantime), listed both commits in `.git-blame-ignore-revs` so `git blame` skips them (`8957afa`, `ef1e11b`), and added `ruff format --check` to the CI job `Lint (ruff)` (`ebeec8a`). The file count went from 579 to 545 because the same pull request excluded the synced bench kit from the root Ruff config (`bd31762`); the kit has its own checks.

**ESLint: 30 problems to 1.** Issue [#17](https://github.com/Horus-EIP/horus/issues/17), pull request [#68](https://github.com/Horus-EIP/horus/pull/68), merged 21/11/2026. `cf10893` fixed the ESLint findings, `283b1ec` added the CI job `Web client quality` (ESLint, `tsc`, Vitest), and `4bf9ca5` answered the review. The one warning left is `@typescript-eslint/no-unused-vars` on `ApiResponse` in `src/services/web-client/lib/users/api.ts`, line 5. It came with pull request #106 (13/11/2026). A warning does not fail `npm run lint`, so CI stays green.

**bandit: +101 low findings, no new medium or high.** All 101 are in `scripts/integration-checks/`: 441 findings there now (433 of them B101 `assert_used`), 340 in the baseline. Pull request [#114](https://github.com/Horus-EIP/horus/pull/114) (24/11/2026) made those checks runnable and added asserts to them. The folder is listed in `[tool.bandit] exclude_dirs`, but bandit still scans it, as the baseline already noted: the listed path does not match. Outside that folder the count is 134, as in the baseline, and the 32 medium findings are the same rules: B310 (11), B615 (10), B113 (4), B604 (2), B314 (2), B104 (2), B108 (1).

**mypy as CI: 0 errors to 1.** The error is `src/services/mas/core/config.py:68`, "Decorators on top of @property are not supported [prop-decorator]": `@computed_field` on top of `@property` for `trusted_license_keys`. It came with pull request #106 (`7796fb7`, 13/11/2026), the licence key check. mypy reports it because `auth` imports the settings. The step runs with `continue-on-error: true`, so CI did not stop it. The fifth source file checked is `auth/passwords.py`, added by pull request #69 (bcrypt instead of passlib).

**mypy, whole MAS: 160 errors to 167.** MAS grew by 21 Python files (101 to 122 checked). The error kinds are the same as in the baseline: `arg-type` 84, `assignment` 36, `return-value` 14, `union-attr` 13, `attr-defined` 6, `var-annotated` 5, `annotation-unchecked` 4, `import-untyped` 3, `import-not-found` 2, and one each of `dict-item`, `index`, `prop-decorator` and `str-bytes-safe`. Nothing was done on this: whole-MAS mypy was never planned for this term (ADR-005, A2).

## 3. What CI runs, then and now

| Check | Baseline `ci.yml` (`238cdae`) | Final `ci.yml` (`d86f303`) |
|---|---|---|
| `ruff check` | Yes, job `Lint (ruff)`, blocking | Yes, same |
| `ruff format --check` | No | Yes, job `Lint (ruff)`, blocking (#67) |
| bandit report | Yes, job `Security (bandit)`, report only | Yes, same |
| bandit high-severity gate | Yes, blocking | Yes, same |
| mypy on `mas/auth` | Yes, in `Tests · MAS`, `continue-on-error: true` | Yes, same, never blocks |
| ESLint, web client | No | Yes, job `Web client quality`, fails on errors (#68) |
| `tsc`, web client | No | Yes, job `Web client quality` (#68) |
| Vitest, web client | No | Yes, job `Web client quality` (#68) |

`Web client quality` is not in the list of required jobs in [CI and branches](../ci-and-branches.md). That list is not enforced by GitHub while the repository is private; the team holds it by hand.

## 4. Still open

| What | Why it is open | Where it is tracked |
|---|---|---|
| mypy on the whole of MAS: 167 errors | Turning it on means fixing many FastAPI `responses=` and Optional types first. Accepted for this term. | [ADR-005](../adr/ADR-005-accepted-quality-debt.md), A2 |
| The mypy step never blocks, so the `prop-decorator` error on `core/config.py` went in unseen | It is non-blocking on purpose while the type checking is new (issue #20) | ADR-005, A2 |
| bandit scans `scripts/integration-checks/` although `exclude_dirs` lists it | The listed path does not match how bandit compares paths; 441 low findings, all in test scripts | Baseline, section 2; not fixed |
| 32 medium bandit findings | CI fails only on high severity; the medium ones are reported in the job summary | Baseline, section 2; not fixed |
| One ESLint warning (unused `ApiResponse` import) | A warning does not fail the job | Not tracked; a one-line fix |
| The narrow ruff rule set (bug rules only) | Deliberate: a lint failure should mean a real bug | ADR-005, A4 |

Issues [#17](https://github.com/Horus-EIP/horus/issues/17), [#18](https://github.com/Horus-EIP/horus/issues/18), [#20](https://github.com/Horus-EIP/horus/issues/20) and [#80](https://github.com/Horus-EIP/horus/issues/80) are closed.

## 5. Reproduce

The commands of the [baseline, section 5](static-analysis-baseline.md#5-reproduce), on commit `d86f303`.
