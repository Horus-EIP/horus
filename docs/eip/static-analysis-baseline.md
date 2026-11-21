# Static-analysis baseline

This is a snapshot, not a fix list. It records what each static-analysis tool reports on Horus today, so later work can show progress. No tool config was changed and no finding was fixed to produce it.

| | |
|---|---|
| Date | 11/11/2026 |
| Commit analysed | `238cdae83762bfe611ea5435b3ab0194a675ecfd` (`origin/main`, merge of PR #65) |
| Where it was run | Windows, Python 3.11.17 venv (the version in `src/services/PYTHON_VERSION`; CI uses 3.13 for ruff and bandit), Node 20.20.2 and npm 10.8.2 for the web client |
| Tool versions | ruff 0.16.6, bandit 1.9.4, mypy 2.4.0 (the versions CI pins) |
| Issue | [#80](https://github.com/Horus-EIP/horus/issues/80) |

## 1. Counts per tool

| Tool | Command (as CI runs it, unless said) | In CI? | Result |
|---|---|---|---|
| ruff check | `ruff check src tests scripts installer packaging opensource` | Yes, job `lint`, blocking | 0 findings. "All checks passed!" |
| ruff format --check | `ruff format --check src tests scripts installer packaging opensource` | No ([#18](https://github.com/Horus-EIP/horus/issues/18)) | 405 files would be reformatted, 174 already formatted (579 files) |
| bandit, report | `bandit -c pyproject.toml -r src/ installer/ scripts/` | Yes, job `security`, report only (`\|\| true`) | 474 issues: 0 high, 32 medium, 442 low. 46,153 lines scanned, 0 `# nosec` |
| bandit, gate | `bandit -c pyproject.toml -lll -r src/ installer/ scripts/` | Yes, blocking | Passes: no high-severity issue |
| mypy, as CI | `MYPYPATH=src/services/mas mypy --explicit-package-bases src/services/mas/auth/` | Yes, in job `test-mas`, with `continue-on-error: true` (never blocks) | 0 errors in 4 source files |
| mypy, whole MAS (not in CI) | `MYPYPATH=src/services/mas mypy --explicit-package-bases src/services/mas` | No ([#20](https://github.com/Horus-EIP/horus/issues/20)) | 160 errors in 24 files (101 source files checked) |
| ESLint, web client | `npx eslint .` in `src/services/web-client` (`npm run lint`) | No ([#17](https://github.com/Horus-EIP/horus/issues/17)) | 30 problems: 19 errors, 11 warnings, in 12 files |
| tsc, web client | `npx tsc --noEmit -p tsconfig.json` (`npm run typecheck`) | No ([#17](https://github.com/Horus-EIP/horus/issues/17)) | 0 errors |

What CI actually runs on static analysis: `ruff check`, bandit (report, then the high-severity gate) and mypy on `mas/auth` only, which cannot fail the job. Nothing in `ci.yml` runs `ruff format --check`, ESLint or `tsc` (see `docs/ci-and-branches.md`, "Not in CI yet").

### How the numbers were produced

- Python tools ran in the venv `horus-venv311`. `ruff`, `bandit[toml]==1.9.4`, `mypy==2.4.0` and the MAS requirements were installed there, not in the repo. The mypy runs used the MAS dependencies from `src/services/mas/requirements.txt` and the stub packages of `requirements-test.txt`.
- bandit needs `PYTHONUTF8=1` on Windows (its text report fails on an emoji otherwise). The counts come from its JSON report; the text report gave the same totals.
- The web client ran from a scratch copy of `src/services/web-client` after `npm ci`, so no `node_modules` was written into the repo.
- The mypy and bandit numbers come from Python 3.11, CI uses 3.13 for bandit. Small differences are possible; the high-severity gate result is the same.

## 2. What the findings are

**bandit (474).** By rule: B101 `assert_used` 334, B105 `hardcoded_password_string` 39, B110 `try_except_pass` 22, B603 subprocess without shell 19, B310 URL open 11, B607 partial executable path 11, B404 subprocess import 10, B615 Hugging Face download without a pinned revision 10, B311 `random` 6, B113 request without timeout 4, B604 and B314 and B104 2 each, B108 and B405 1 each. Medium ones: B310 (11), B615 (10), B113 (4), B604 (2), B314 (2), B104 (2), B108 (1). 340 of the 474 findings (327 of the 334 asserts) are in `scripts/integration-checks/`, which `[tool.bandit] exclude_dirs` lists but bandit still scans here (the listed path does not match). Without that folder the count would be 134, all 32 medium ones kept.

**mypy, whole MAS (160).** Most are `arg-type` (81) and `assignment` (34), then `union-attr` (13), `return-value` (11), `attr-defined` (6), `var-annotated` (5), `import-untyped` (5), `annotation-unchecked` (4). Many come from FastAPI `responses=` dictionaries and Optional values.

**ESLint (30).** `@typescript-eslint/no-unused-vars` 10, `react/no-unescaped-entities` 8, `react-hooks/set-state-in-effect` 8, and one each of `react/jsx-key`, `react-hooks/refs`, `react-hooks/exhaustive-deps` and `react-hooks/immutability`.

## 3. Rules adopted

From `pyproject.toml`, `[tool.ruff]` and `[tool.ruff.lint]` (target `py313`, line length 100):

| Family | What it catches | Why |
|---|---|---|
| E, W | pycodestyle errors and warnings | Basic correctness and layout |
| F | pyflakes: undefined names, unused imports | Real bugs |
| I | isort import order | One import order everywhere (`known-first-party` lists the service packages) |
| B | flake8-bugbear | Likely bugs |
| C4 | flake8-comprehensions | Simpler comprehensions |

bandit: the whole default rule set, with `tests`, `*/tests/*` and `scripts/integration-checks/` excluded (`[tool.bandit]`). CI fails only at high severity (`-lll`); lower severities are reported in the run summary.

mypy: `[tool.mypy]` only loads the `pydantic.mypy` plugin; everything else is the default strictness.

ESLint: `src/services/web-client/eslint.config.mjs` extends `eslint-config-next/core-web-vitals` and `eslint-config-next/typescript`, and ignores `.next`, `out`, `build`, `coverage` and `next-env.d.ts`. `tsc` uses `tsconfig.json` of the web client.

## 4. Rules disabled, and why

The reasons are the ones written in `pyproject.toml`.

| Rule | Where | Reason in the config |
|---|---|---|
| E501 line too long | everywhere | The formatter owns line length |
| E701 several statements on one line | everywhere | Style opinion |
| E731 lambda assignment | everywhere | Style opinion |
| W291, W293 trailing whitespace | everywhere | Mostly inside docstrings, cosmetic |
| W292 no newline at end of file | everywhere | The formatter owns it |
| B007 unused loop variable | everywhere | Style opinion |
| B008 function call in default argument | everywhere | FastAPI uses `Depends()` as a default argument, which is correct |
| B904 raise without `from` | everywhere | Nice to have, a lot of false noise |
| C416 unnecessary list comprehension | everywhere | Style opinion |
| E, F401, F811, F841, B | `tests/**` and `**/tests/**` | Tests are exploratory: unused imports and variables, module-level imports after mocks, no bugbear |
| E, F, B | `scripts/integration-checks/**` | Same, for the integration checks |
| E, F, I, UP, B | `**/alembic/**`, `**/migrations/**` | Generated migration code |
| F401 | `**/__init__.py` | Re-exports |
| E402 | `**/conftest.py` | Heavy-library mocks must run before the service imports |

Other things that limit the baseline, not rules:

- bandit is meant to skip the `tests` folders and `scripts/integration-checks/` (it does not skip the second, see section 2), and CI's gate ignores everything below high severity.
- No `# nosec` is used anywhere (0 lines skipped).
- mypy runs on `mas/auth` only, and the CI step cannot fail the build.
- `.pre-commit-config.yaml` pins ruff v0.6.9 and runs `ruff --fix` and `ruff-format`, while CI pins ruff 0.16.6 and runs no format check. The two versions differ, and CI never checks the format, so 405 of 579 files differ from the formatter today.

## 5. Reproduce

```
# Python tools, from the repo root, in a venv with ruff 0.16.6, bandit[toml] 1.9.4, mypy 2.4.0 and the MAS requirements
ruff check src tests scripts installer packaging opensource
ruff format --check src tests scripts installer packaging opensource
PYTHONUTF8=1 bandit -c pyproject.toml -r src/ installer/ scripts/
bandit -c pyproject.toml -lll -r src/ installer/ scripts/
MYPYPATH=src/services/mas mypy --explicit-package-bases src/services/mas/auth/

# Web client
cd src/services/web-client && npm ci && npx eslint . && npx tsc --noEmit -p tsconfig.json
```
