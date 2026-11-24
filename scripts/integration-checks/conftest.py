"""Shared setup for the integration checks.

Two kinds of checks live here:

* **Live checks**, marked ``requires_stack``: they talk to a running stack over
  HTTP, WebSocket or Postgres. The stack is probed once; when it does not answer,
  every live check fails with the reason (it is never skipped).
* **Hermetic checks**: they import MAS or agent code in this process and mock the
  services around it, as the suites under ``tests/`` do. MAS code runs in
  ``TEST_MODE=1`` (in-memory SQLite), as it did when these files lived in
  ``tests/mas/``.

The service under test comes from the file name: ``test_mas_*.py`` imports MAS
(``src/services/mas``), ``test_agent_*.py`` the agent (``src/services/agent/app``),
``test_ks_*.py`` nothing (it only calls the knowledge store over HTTP). MAS and the
agent both have a top-level ``core`` package (and ``main``, ``bootstrap_llm``), so
only the service of the current file is on ``sys.path``, and the modules of the
names they share are swapped in and out of ``sys.modules`` between files.

Settings, all optional (README.md):

    TEST_BASE_URL     MAS               http://localhost:8000
    TEST_WS_BASE_URL  MAS WebSocket     derived from TEST_BASE_URL
    TEST_KS_URL       knowledge store   http://localhost:8080
    TEST_ADMIN_USER   MAS admin         SUPER_USER_USERNAME (shell, then src/infra/.env), else admin
    TEST_ADMIN_PASS   its password      SUPER_USER_PASSWORD (shell, then src/infra/.env)
    TEST_DB_HOST      Postgres host     127.0.0.1
    TEST_DB_PORT      Postgres port     DB_PORT, else 5432

Safety: the live checks write to the stack, so they refuse a target that is not
on this machine (TEST_ALLOW_REMOTE_STACK=1 lifts it) or not in mock AI mode
(TEST_ALLOW_REAL_AI_STACK=1 lifts it), and test_mas_db_models.py writes to
Postgres only once it holds the probed MAS's site ID.
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
INFRA_ENV = REPO_ROOT / "src" / "infra" / ".env"

SERVICE_ROOTS: dict[str, Path] = {
    "mas": REPO_ROOT / "src" / "services" / "mas",
    "agent": REPO_ROOT / "src" / "services" / "agent" / "app",
}


# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #


def _infra_env() -> dict[str, str]:
    """The KEY=value lines of src/infra/.env, without interpreting anything else."""
    values: dict[str, str] = {}
    if not INFRA_ENV.is_file():
        return values
    for line in INFRA_ENV.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip("'\"")
    return values


_ENV_FILE = _infra_env()

os.environ.setdefault("TEST_BASE_URL", "http://localhost:8000")
os.environ.setdefault(
    "TEST_WS_BASE_URL",
    os.environ["TEST_BASE_URL"].replace("https://", "wss://").replace("http://", "ws://"),
)
os.environ.setdefault("TEST_KS_URL", "http://localhost:8080")


def _stack_setting(key: str) -> str | None:
    # Docker Compose takes a shell variable over the one in .env; so do we.
    return os.environ.get(key) or _ENV_FILE.get(key)


os.environ.setdefault("TEST_ADMIN_USER", _stack_setting("SUPER_USER_USERNAME") or "admin")
if _stack_setting("SUPER_USER_PASSWORD"):
    os.environ.setdefault("TEST_ADMIN_PASS", _stack_setting("SUPER_USER_PASSWORD"))
os.environ.setdefault("TEST_DB_HOST", "127.0.0.1")
os.environ.setdefault(
    "TEST_DB_PORT", os.environ.get("DB_PORT") or _ENV_FILE.get("DB_PORT") or "5432"
)

# In-process MAS code runs hermetically, as under tests/mas/ (see its conftest.py).
os.environ["TEST_MODE"] = "1"
os.environ["LLM_AUTOINIT"] = "0"
os.environ["llm_autoinit"] = "0"
os.environ["OTEL_ENABLED"] = "false"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ.setdefault("OTEL_TRACES_EXPORTER", "none")


# --------------------------------------------------------------------------- #
# One service on sys.path at a time
# --------------------------------------------------------------------------- #


def _top_level_names(root: Path) -> set[str]:
    names = set()
    for entry in root.iterdir():
        if entry.name.startswith((".", "_")):
            continue
        if entry.is_dir():
            names.add(entry.name)
        elif entry.suffix == ".py":
            names.add(entry.stem)
    return names


_SHARED_NAMES = set.intersection(*(_top_level_names(root) for root in SERVICE_ROOTS.values()))
_stashed_modules: dict[str, dict[str, object]] = {service: {} for service in SERVICE_ROOTS}
_active_service: str | None = None


def service_of(path: Path) -> str | None:
    """``mas``, ``agent`` or None (no service code), from the test file's name."""
    name = Path(path).name
    for service in SERVICE_ROOTS:
        if name.startswith(f"test_{service}_"):
            return service
    return None


def activate_service(service: str | None) -> None:
    """Put ``service`` on sys.path, with its own modules for the shared names."""
    global _active_service
    if service is None or service == _active_service:
        return
    if _active_service is not None:
        leaving = {
            name: module
            for name, module in sys.modules.items()
            if name.partition(".")[0] in _SHARED_NAMES
        }
        for name in leaving:
            del sys.modules[name]
        _stashed_modules[_active_service] = leaving
        root = str(SERVICE_ROOTS[_active_service])
        while root in sys.path:
            sys.path.remove(root)
    sys.path.insert(0, str(SERVICE_ROOTS[service]))
    sys.modules.update(_stashed_modules[service])
    importlib.invalidate_caches()
    _active_service = service


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector):
    # A test module is imported while it is collected.
    if isinstance(collector, pytest.Module):
        activate_service(service_of(collector.path))
    return (yield)


# --------------------------------------------------------------------------- #
# The live stack
# --------------------------------------------------------------------------- #

_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
_stack_problem: str | None | bool = False  # False: not probed yet


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes"}


def _probe_stack() -> str | None:
    """None when the targets are a reachable, local, mock-AI Horus stack.

    The live checks create and delete users, agents, conversations, tasks and
    documents, so they only run against a throwaway stack: on this machine
    (TEST_ALLOW_REMOTE_STACK=1 lifts it) and in mock AI mode, which no working
    install uses (TEST_ALLOW_REAL_AI_STACK=1 lifts it).
    """
    problems = []
    if not _flag("TEST_ALLOW_REMOTE_STACK"):
        for name in ("TEST_BASE_URL", "TEST_KS_URL"):
            host = urlparse(os.environ[name]).hostname
            if host not in _LOOPBACK_HOSTS:
                problems.append(f"{name} points at {host}, not this machine")
        if os.environ["TEST_DB_HOST"] not in _LOOPBACK_HOSTS:
            problems.append(f"TEST_DB_HOST is {os.environ['TEST_DB_HOST']}, not this machine")
    if problems:
        return "; ".join(problems) + " (set TEST_ALLOW_REMOTE_STACK=1 if it is a test stack)"

    mas = os.environ["TEST_BASE_URL"].rstrip("/")
    targets = {
        "MAS": f"{mas}/health",
        "knowledge store": os.environ["TEST_KS_URL"].rstrip("/") + "/health",
    }
    for name, url in targets.items():
        try:
            response = httpx.get(url, timeout=10.0)
        except httpx.HTTPError as exc:
            problems.append(f"{name} at {url}: {exc!r}")
            continue
        if response.status_code != 200:
            problems.append(f"{name} at {url}: HTTP {response.status_code}")
    if problems:
        return "not reachable: " + "; ".join(problems)

    if not _flag("TEST_ALLOW_REAL_AI_STACK"):
        try:
            mode = httpx.get(f"{mas}/system/ai", timeout=10.0).json()
        except (httpx.HTTPError, ValueError) as exc:
            return f"MAS at {mas} does not say its AI mode (/system/ai): {exc!r}"
        if not isinstance(mode, dict) or "mode" not in mode:
            return f"{mas} does not answer /system/ai like MAS: is TEST_BASE_URL right?"
        if mode["mode"] != "mock" or mode.get("simulated") is not True:
            return (
                f"MAS at {mas} runs in {mode['mode']!r} AI mode, so it is likely a working "
                "install, not a throwaway test stack; start a mock-AI stack, or set "
                "TEST_ALLOW_REAL_AI_STACK=1"
            )
    if not os.environ.get("TEST_ADMIN_PASS"):
        return "no admin password: set TEST_ADMIN_PASS or SUPER_USER_PASSWORD"
    return None


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    """Activate the item's service, then refuse a live check before its fixtures run."""
    global _stack_problem
    # Code that imports lazily at run time must find the same service.
    activate_service(service_of(item.path))
    if item.get_closest_marker("requires_stack") is None:
        return
    if _stack_problem is False:
        _stack_problem = _probe_stack()
    if _stack_problem:
        pytest.fail(
            f"Refusing to run the live check: {_stack_problem}. Start a stack as described in "
            "scripts/integration-checks/README.md, or deselect the live checks with "
            '-m "not requires_stack".',
            pytrace=False,
        )


@pytest.fixture(scope="session")
def stack_site_id() -> str:
    """The site ID of the probed MAS (GET /license/status, as the admin)."""
    mas = os.environ["TEST_BASE_URL"].rstrip("/")
    login = httpx.post(
        f"{mas}/auth/token",
        data={"username": os.environ["TEST_ADMIN_USER"], "password": os.environ["TEST_ADMIN_PASS"]},
        timeout=10.0,
    )
    assert login.status_code == 200, f"Login failed: {login.status_code} {login.text}"
    status = httpx.get(
        f"{mas}/license/status",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        timeout=10.0,
    )
    assert status.status_code == 200, f"/license/status: {status.status_code} {status.text}"
    return status.json()["site_id"]
