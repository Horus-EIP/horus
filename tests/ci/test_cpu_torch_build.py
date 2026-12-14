from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

REPO = Path(__file__).resolve().parents[2]
SERVICES = REPO / "src" / "services"
INFRA = REPO / "src" / "infra"
CI_WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"
SCRIPT = REPO / "scripts" / "ci" / "check-cpu-image.py"

sys.path.insert(0, str(REPO / "installer"))
import profiles  # noqa: E402

spec = importlib.util.spec_from_file_location("check_cpu_image", SCRIPT)
check_cpu_image = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_cpu_image)

CPU_TORCH_INDEX = "https://download.pytorch.org/whl/cpu"
DEFAULT_INDEX = "https://pypi.org/simple"
CPU_IMAGE_JOB = "cpu-images"
CPU_REQUIREMENTS = "requirements.txt"
GPU_REQUIREMENTS = "requirements-gpu.txt"
CPU_LOCK = "requirements.lock"
GPU_LOCK = "requirements-gpu.lock"

TORCH_SERVICES = {
    "mas": SERVICES / "mas",
    "agent": SERVICES / "agent",
    "knowledge_store": SERVICES / "knowledge-store",
}

CPU_REQUIREMENT_FILES = (
    *(context / CPU_REQUIREMENTS for context in TORCH_SERVICES.values()),
    SERVICES / "mas" / "requirements-cpu.txt",
)
GPU_REQUIREMENT_FILES = tuple(context / GPU_REQUIREMENTS for context in TORCH_SERVICES.values())
TEST_REQUIREMENTS = "requirements-test.txt"
REQUIREMENT_FILES = tuple(
    sorted(path for path in SERVICES.glob("*/requirements*.txt") if path.name != TEST_REQUIREMENTS)
)
TEST_TOOLS = {"pytest", "pytest-cov", "pytest-asyncio", "pytest-html", "coverage", "fakeredis"}
LOCK_ENTRY = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:==(\S+)|\s+@\s+(\S+))")
EXACT_PIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[^\]]*\])?==(\S+)")

NEEDS_TORCH = {
    "torch",
    "sentence-transformers",
    "transformers",
    "accelerate",
    "bitsandbytes",
    "en-core-web-trf",
    "spacy-curated-transformers",
}

FASTEMBED_SERVICES = ("mas", "knowledge_store")

COMMON_INSTRUMENTATIONS = {
    "asgi",
    "asyncio",
    "click",
    "dbapi",
    "exceptions",
    "fastapi",
    "grpc",
    "logging",
    "requests",
    "sqlite3",
    "starlette",
    "threading",
    "tortoiseorm",
    "urllib",
    "urllib3",
    "wsgi",
}
SERVICE_INSTRUMENTATIONS = {
    "agent": {"httpx", "jinja2", "pika", "redis"},
    "mas": {"pika", "psycopg2", "redis", "sqlalchemy", "structlog"},
    "knowledge_store": {"aiohttp-client", "aiohttp-server", "httpx", "jinja2"},
}

TEST_JOBS = {
    "test-mas": ("src/services/mas/requirements.txt", 85, None),
    "test-agent": ("src/services/agent/requirements-gpu.txt", 90, CPU_TORCH_INDEX),
    "test-knowledge-store": ("src/services/knowledge-store/requirements.txt", 85, None),
}

EXACT_PUBLIC_TORCH_PIN = re.compile(r"torch==\d+(?:\.\d+)*")

REINSTALLING_PIP_OPTIONS = {
    "-U",
    "--upgrade",
    "--force-reinstall",
    "-I",
    "--ignore-installed",
    "-i",
    "--index-url",
    "--extra-index-url",
}

REQUIREMENTS_CHOICE = re.compile(
    r'case "\$TORCH_INDEX_URL" in\s+(\S+)\)\s+cp\s+(\S+)\s+(\S+)\s*;;'
    r"\s*\*\)\s+cp\s+(\S+)\s+(\S+)\s*;;\s*esac"
)

needs_yaml = unittest.skipUnless(yaml is not None, "needs PyYAML to read the compose and CI files")


def project_name(requirement: str) -> str:
    match = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", requirement)
    return re.sub(r"[-_.]+", "-", match.group(0)).lower() if match else ""


def requirement_lines(path: Path) -> list[str]:
    lines = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split(" #", 1)[0].strip()
        if line and not line.startswith("#"):
            lines.append(line)
    return lines


def projects(path: Path) -> set[str]:
    return {project_name(line) for line in requirement_lines(path) if not line.startswith("-")}


def included(path: Path) -> list[str]:
    return [line.split(None, 1)[1] for line in requirement_lines(path) if line.startswith("-r ")]


def declared(path: Path) -> list[str]:
    lines = []
    for line in requirement_lines(path):
        if line.startswith("-r "):
            lines += declared(path.parent / line.split(None, 1)[1])
        elif not line.startswith("-"):
            lines.append(line)
    return lines


def lock_entries(path: Path) -> dict[str, dict]:
    entries: dict[str, dict] = {}
    current = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.startswith("#"):
            continue
        if raw[0] not in " \t":
            match = LOCK_ENTRY.match(raw)
            if match is None:
                raise AssertionError(f"{path.name}: cannot read {raw!r}")
            current = project_name(match.group(1))
            entries[current] = {"version": match.group(2) or match.group(3), "hashes": 0}
        elif "--hash=sha256:" in raw:
            entries[current]["hashes"] += 1
    return entries


def torch_requirements(path: Path) -> list[str]:
    return [
        line.replace(" ", "")
        for line in requirement_lines(path)
        if not line.startswith("-") and project_name(line) == "torch"
    ]


def instructions(dockerfile: Path) -> list[tuple[int, str, str]]:
    text = re.sub(r"\\\r?\n", " ", dockerfile.read_text(encoding="utf-8"))
    stage = 0
    found = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        keyword, _, rest = line.partition(" ")
        if keyword.upper() == "FROM":
            stage += 1
        found.append((stage, keyword.upper(), rest.strip()))
    return found


def pip_installs(steps: list[tuple[int, str, str]]) -> list[tuple[int, int, str]]:
    return [
        (index, stage, rest)
        for index, (stage, keyword, rest) in enumerate(steps)
        if keyword == "RUN" and "pip install" in rest
    ]


def requirements_install(steps) -> tuple[int, int, str]:
    for index, stage, rest in pip_installs(steps):
        if re.search(r"\s-r\s+\S*requirements-image\.txt", rest):
            return index, stage, rest
    raise AssertionError("no `pip install -r` step")


def torch_install(steps) -> tuple[int, int, str]:
    for index, stage, rest in pip_installs(steps):
        if "TORCH_INDEX_URL" in rest:
            return index, stage, rest
    raise AssertionError("no `pip install` step reads TORCH_INDEX_URL")


def requirements_choice(steps) -> tuple[int, int, re.Match]:
    for index, (stage, keyword, rest) in enumerate(steps):
        match = REQUIREMENTS_CHOICE.search(rest) if keyword == "RUN" else None
        if match:
            return index, stage, match
    raise AssertionError("no step picks the requirement set from TORCH_INDEX_URL")


def torch_index_default(steps, stage: int) -> tuple[int, str]:
    for index, (arg_stage, keyword, rest) in enumerate(steps):
        name, _, value = rest.partition("=")
        if keyword == "ARG" and arg_stage == stage and name == "TORCH_INDEX_URL":
            return index, value
    raise AssertionError("no ARG TORCH_INDEX_URL in the stage that installs torch")


def requirements_path(install: str) -> str:
    return re.search(r"\s-r\s+(\S+)", install).group(1)


def chosen_requirements(context: Path, index_url: str) -> str:
    match = requirements_choice(instructions(context / "Dockerfile"))[2]
    cpu_index, cpu_source, _, gpu_source, _ = match.groups()
    return Path(cpu_source if index_url == cpu_index else gpu_source).name


def build_args(spec: dict) -> dict[str, str]:
    args = (spec.get("build") or {}).get("args") or {}
    if isinstance(args, list):
        return dict(item.split("=", 1) for item in args)
    return {key: str(value) for key, value in args.items()}


def compose_tag(loader, _tag: str, node):
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    return loader.construct_scalar(node)


def load_yaml(path: Path) -> dict:
    loader = type("ComposeLoader", (yaml.SafeLoader,), {})
    loader.add_multi_constructor("!", compose_tag)
    return yaml.load(path.read_text(encoding="utf-8"), Loader=loader)


def run_check(
    packages: str, requirements: str | None = "fastapi\ntorch==2.14.1\n"
) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        listing = Path(tmp) / "packages.txt"
        listing.write_text(packages, encoding="utf-8")
        argv = [str(listing)]
        if requirements is not None:
            path = Path(tmp) / "requirements.txt"
            path.write_text(requirements, encoding="utf-8")
            argv += ["--requirements", str(path)]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check_cpu_image.main(argv)
    return code, out.getvalue()


def check(packages: str) -> tuple[int, str]:
    return run_check(packages)


def check_cpu_set(packages: str) -> tuple[int, str]:
    return run_check(packages, "fastapi\nfastembed==0.8.1\n")


class RequirementSets(unittest.TestCase):
    def test_the_cpu_requirements_need_no_torch(self):
        for path in CPU_REQUIREMENT_FILES:
            with self.subTest(str(path.relative_to(REPO))):
                self.assertEqual(projects(path) & NEEDS_TORCH, set())

    def test_every_gpu_requirement_file_pins_one_exact_public_torch_version(self):
        for path in GPU_REQUIREMENT_FILES:
            with self.subTest(str(path.relative_to(REPO))):
                pins = torch_requirements(path)
                # vLLM-only services (e.g., MAS) may have no torch; others must have exactly one
                if pins:
                    self.assertEqual(len(pins), 1, pins)
                    self.assertIsNotNone(
                        EXACT_PUBLIC_TORCH_PIN.fullmatch(pins[0]),
                        f"{pins[0]} is not torch==X, which both indexes serve",
                    )

    def test_at_least_one_gpu_requirement_file_pins_torch(self):
        self.assertTrue(any(torch_requirements(path) for path in GPU_REQUIREMENT_FILES))

    def test_a_gpu_image_installs_everything_a_cpu_image_does(self):
        for path in GPU_REQUIREMENT_FILES:
            with self.subTest(str(path.relative_to(REPO))):
                self.assertEqual(included(path), [CPU_REQUIREMENTS])

    def test_the_mas_cpu_requirements_are_the_cpu_set(self):
        self.assertEqual(included(SERVICES / "mas" / "requirements-cpu.txt"), [CPU_REQUIREMENTS])

    def test_no_image_installs_sentence_transformers(self):
        for path in (*CPU_REQUIREMENT_FILES, *GPU_REQUIREMENT_FILES):
            with self.subTest(str(path.relative_to(REPO))):
                self.assertNotIn("sentence-transformers", projects(path))

    def test_the_embedders_run_on_a_pinned_fastembed(self):
        for name in FASTEMBED_SERVICES:
            with self.subTest(name):
                pins = [
                    line
                    for line in requirement_lines(TORCH_SERVICES[name] / CPU_REQUIREMENTS)
                    if project_name(line) == "fastembed"
                ]
                self.assertEqual(len(pins), 1, pins)
                self.assertRegex(pins[0], r"^fastembed==\d+(?:\.\d+)*$")


class LockFiles(unittest.TestCase):
    def test_lock_script_uses_each_services_python_and_build_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            uv = Path(tmp) / "uv"
            uv.write_text('#!/bin/sh\nprintf "%s\\t%s\\n" "$PWD" "$*"\n', encoding="utf-8")
            uv.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = f"{tmp}{os.pathsep}{env['PATH']}"
            result = subprocess.run(
                ["bash", str(REPO / "scripts" / "dev" / "lock-requirements.sh")],
                cwd=REPO,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )

        calls = [line.split("\t", 1) for line in result.stdout.splitlines() if "\t" in line]
        for service in ("mas", "agent", "knowledge-store"):
            service_calls = [
                shlex.split(args) for path, args in calls if Path(path).name == service
            ]
            with self.subTest(service=service):
                self.assertGreaterEqual(len(service_calls), 2)
                version_file = SERVICES / service / "PYTHON_VERSION"
                if not version_file.is_file():
                    version_file = SERVICES / "PYTHON_VERSION"
                version = version_file.read_text(encoding="utf-8").strip()
                for args in service_calls:
                    self.assertEqual(args[args.index("--python-version") + 1], version)
                    self.assertIn("--only-binary", args)
                    self.assertEqual("--no-binary" in args, service == "agent")
                    if service == "agent":
                        self.assertEqual(args[args.index("--no-binary") + 1], "curated-tokenizers")

    def test_every_requirements_file_has_a_lock_next_to_it(self):
        for path in REQUIREMENT_FILES:
            with self.subTest(str(path.relative_to(REPO))):
                self.assertTrue(path.with_suffix(".lock").is_file())

    def test_every_locked_package_is_pinned_and_hashed(self):
        for path in REQUIREMENT_FILES:
            lock = path.with_suffix(".lock")
            for name, entry in lock_entries(lock).items():
                with self.subTest(f"{lock.relative_to(REPO)} {name}"):
                    self.assertTrue(entry["version"])
                    self.assertGreater(entry["hashes"], 0)

    def test_each_lock_holds_what_its_requirements_file_asks_for(self):
        for path in REQUIREMENT_FILES:
            entries = lock_entries(path.with_suffix(".lock"))
            for line in declared(path):
                name = project_name(line)
                with self.subTest(f"{path.relative_to(REPO)} {name}"):
                    self.assertIn(name, entries)
                    pin = EXACT_PIN.fullmatch(line.replace(" ", ""))
                    if pin:
                        self.assertEqual(entries[name]["version"], pin.group(1))

    def test_the_cpu_and_gpu_locks_agree_on_every_shared_package(self):
        for context in TORCH_SERVICES.values():
            gpu = lock_entries(context / GPU_LOCK)
            for lock in sorted(context.glob("requirements*.lock")):
                if lock.name == GPU_LOCK:
                    continue
                for name, entry in lock_entries(lock).items():
                    with self.subTest(f"{lock.relative_to(REPO)} {name}"):
                        self.assertIn(name, gpu)
                        self.assertEqual(entry["version"], gpu[name]["version"])


class ProductionImages(unittest.TestCase):
    def test_no_test_tool_is_locked_for_an_image(self):
        for context in TORCH_SERVICES.values():
            for lock in (context / CPU_LOCK, context / GPU_LOCK):
                with self.subTest(str(lock.relative_to(REPO))):
                    self.assertEqual(set(lock_entries(lock)) & TEST_TOOLS, set())

    def test_every_service_keeps_its_test_tools_apart(self):
        for context in TORCH_SERVICES.values():
            with self.subTest(context.name):
                self.assertTrue(projects(context / TEST_REQUIREMENTS) & TEST_TOOLS)
                self.assertNotIn(
                    TEST_REQUIREMENTS, (context / "Dockerfile").read_text(encoding="utf-8")
                )

    def test_no_compiler_is_installed_in_a_final_stage(self):
        for name, context in TORCH_SERVICES.items():
            steps = instructions(context / "Dockerfile")
            final = max(stage for stage, _, _ in steps)
            installs = " ".join(
                rest for stage, keyword, rest in steps if stage == final and keyword == "RUN"
            )
            with self.subTest(name):
                self.assertIsNone(
                    re.search(r"\b(build-essential|gcc|g\+\+|python3-dev|make)\b", installs),
                    installs,
                )

    def test_pip_resolves_the_locks_with_its_default_resolver(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                self.assertNotIn(
                    "legacy-resolver", (context / "Dockerfile").read_text(encoding="utf-8")
                )


@needs_yaml
class CiTestJobs(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.jobs = load_yaml(CI_WORKFLOW)["jobs"]

    def runs(self, job: str) -> list[str]:
        return [step.get("run", "") for step in self.jobs[job]["steps"]]

    def step_running(self, job: str, text: str) -> int:
        for index, run in enumerate(self.runs(job)):
            if text in run:
                return index
        raise AssertionError(f"{job} has no step running {text!r}")

    def requirements_install(self, job: str) -> str:
        requirements, _, _ = TEST_JOBS[job]
        for run in self.runs(job):
            for line in run.splitlines():
                if f"-r {requirements}" in line:
                    return line
        raise AssertionError(f"{job} does not install {requirements}")

    def test_only_the_jobs_that_need_torch_read_the_cpu_torch_index(self):
        for job, (_, _, index) in TEST_JOBS.items():
            with self.subTest(job):
                install = self.requirements_install(job)
                self.assertIsNone(re.search(r"\s(?:-i|--index-url)[\s=]", install), install)
                if index is None:
                    self.assertNotIn("--extra-index-url", install)
                else:
                    self.assertIn(f"--extra-index-url {index}", install)

    def test_the_test_jobs_install_the_test_requirements_with_the_service(self):
        for job, (requirements, _, _) in TEST_JOBS.items():
            folder = requirements.rsplit("/", 1)[0]
            with self.subTest(job):
                self.assertIn(f"-r {folder}/{TEST_REQUIREMENTS}", self.requirements_install(job))

    def test_the_installed_packages_are_checked_before_the_tests_run(self):
        for job, (requirements, _, _) in TEST_JOBS.items():
            with self.subTest(job):
                check = self.runs(job)[self.step_running(job, "scripts/ci/check-cpu-image.py")]
                self.assertIn("pip list --format=freeze", check)
                self.assertIn(f"--requirements {requirements}", check)
                self.assertLess(
                    self.step_running(job, "scripts/ci/check-cpu-image.py"),
                    self.step_running(job, "pytest -c"),
                )
                self.assertGreater(
                    self.step_running(job, "scripts/ci/check-cpu-image.py"),
                    self.step_running(job, f"-r {requirements}"),
                )

    def test_the_jobs_without_torch_check_against_a_set_that_pins_none(self):
        for job, (requirements, _, index) in TEST_JOBS.items():
            with self.subTest(job):
                pins = torch_requirements(REPO / requirements)
                self.assertEqual(bool(pins), index is not None, pins)

    def test_the_coverage_gates_are_kept(self):
        for job, (_, gate, _) in TEST_JOBS.items():
            with self.subTest(job):
                tests = self.runs(job)[self.step_running(job, "pytest -c")]
                self.assertIn(f"--cov-fail-under={gate}", tests)


class DockerfileRequirementSets(unittest.TestCase):
    def test_each_image_declares_a_torch_index_build_arg_defaulting_to_pypi(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                steps = instructions(context / "Dockerfile")
                _, stage, _ = torch_install(steps)
                self.assertEqual(torch_index_default(steps, stage)[1], DEFAULT_INDEX)

    def test_both_requirement_sets_are_copied_into_the_build(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                copies = [
                    rest
                    for _, keyword, rest in instructions(context / "Dockerfile")
                    if keyword == "COPY" and GPU_LOCK in rest
                ]
                self.assertEqual(len(copies), 1, copies)
                self.assertIn(CPU_LOCK, copies[0].split())

    def test_the_cpu_torch_index_picks_the_cpu_set_and_any_other_the_gpu_set(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                self.assertEqual(chosen_requirements(context, CPU_TORCH_INDEX), CPU_LOCK)
                self.assertEqual(chosen_requirements(context, DEFAULT_INDEX), GPU_LOCK)
                self.assertEqual(
                    chosen_requirements(context, "https://download.pytorch.org/whl/cu128"),
                    GPU_LOCK,
                )

    def test_the_chosen_set_is_what_torch_and_the_requirements_are_installed_from(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                steps = instructions(context / "Dockerfile")
                choice_at, choice_stage, match = requirements_choice(steps)
                _, _, cpu_target, _, gpu_target = match.groups()
                torch_at, torch_stage, torch_run = torch_install(steps)
                reqs_at, reqs_stage, reqs_run = requirements_install(steps)
                self.assertEqual(cpu_target, gpu_target)
                self.assertEqual(requirements_path(reqs_run), cpu_target)
                self.assertIn(f"grep -q '^torch==' {cpu_target}", torch_run)
                self.assertIn(f" {cpu_target} > /tmp/torch.lock", torch_run)
                self.assertEqual({choice_stage, torch_stage, reqs_stage}, {torch_stage})
                self.assertLess(choice_at, torch_at)
                self.assertLess(torch_at, reqs_at)

    def test_torch_is_installed_from_the_index_only_when_the_set_pins_it(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                torch_run = torch_install(instructions(context / "Dockerfile"))[2]
                self.assertIn("--no-deps", torch_run)
                self.assertIn("--require-hashes", torch_run)
                self.assertRegex(
                    torch_run, r'--index-url\s+"\$TORCH_INDEX_URL"\s+-r\s+/tmp/torch.lock'
                )

    def test_torch_extraction_keeps_only_the_locked_hashes(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                run = torch_install(instructions(context / "Dockerfile"))[2]
                command = re.search(r"(sed -n .+?) > /tmp/torch\.lock", run).group(1)
                lock = context / GPU_LOCK
                command = command.replace("/app/requirements-image.txt", str(lock))
                command = command.replace("requirements-image.txt", str(lock))
                extracted = subprocess.run(
                    command, shell=True, check=True, capture_output=True, text=True
                ).stdout
                with tempfile.TemporaryDirectory() as folder:
                    extracted_lock = Path(folder) / "torch.lock"
                    extracted_lock.write_text(extracted, encoding="utf-8")
                    entries = lock_entries(extracted_lock)
                expected = lock_entries(lock)
                self.assertEqual(
                    entries, {"torch": expected["torch"]} if "torch" in expected else {}
                )

    def test_torch_install_rejects_an_unmatched_hash(self):
        run = torch_install(instructions(TORCH_SERVICES["agent"] / "Dockerfile"))[2]
        command = re.search(r"(sed -n .+?) > /tmp/torch\.lock", run).group(1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            wheel = path / "torch-1.0-py3-none-any.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("torch/__init__.py", "")
                archive.writestr("torch-1.0.dist-info/METADATA", "Name: torch\nVersion: 1.0\n")
                archive.writestr(
                    "torch-1.0.dist-info/WHEEL",
                    "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
                )
                archive.writestr("torch-1.0.dist-info/RECORD", "")
            digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
            source = path / "requirements-image.txt"
            extracted = path / "torch.lock"
            for hash_value, expected_returncode in ((digest, 0), ("0" * 64, 1)):
                source.write_text(
                    f"torch==1.0 \\\n    --hash=sha256:{hash_value}\n", encoding="utf-8"
                )
                result = subprocess.run(
                    command.replace("/app/requirements-image.txt", str(source)),
                    shell=True,
                    check=True,
                    capture_output=True,
                    text=True,
                )
                extracted.write_text(result.stdout, encoding="utf-8")
                install = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "pip",
                        "install",
                        "--no-index",
                        "--find-links",
                        folder,
                        "--no-deps",
                        "--require-hashes",
                        "--target",
                        str(path / "installed"),
                        "-r",
                        str(extracted),
                    ],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(install.returncode, expected_returncode, install.stderr)
                if expected_returncode:
                    self.assertIn("THESE PACKAGES DO NOT MATCH THE HASHES", install.stderr)

    def test_instrumentation_is_not_installed_dynamically(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                dockerfile = (context / "Dockerfile").read_text(encoding="utf-8")
                self.assertNotIn("opentelemetry-bootstrap", dockerfile)
                expected = {
                    f"opentelemetry-instrumentation-{instrumentation}"
                    for instrumentation in COMMON_INSTRUMENTATIONS | SERVICE_INSTRUMENTATIONS[name]
                }
                for lock in (CPU_LOCK, GPU_LOCK):
                    self.assertLessEqual(expected, lock_entries(context / lock).keys())

    def test_base_python_tools_are_locked(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                for lock in (CPU_LOCK, GPU_LOCK):
                    entries = lock_entries(context / lock)
                    for package in ("pip", "setuptools", "wheel"):
                        self.assertIn(package, entries)
                        self.assertGreater(entries[package]["hashes"], 0)

    def test_the_requirements_install_keeps_the_torch_already_installed(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                install = requirements_install(instructions(context / "Dockerfile"))[2]
                options = {token.split("=", 1)[0] for token in install.split()}
                self.assertFalse(options & REINSTALLING_PIP_OPTIONS, install)

    def test_the_requirements_install_checks_every_hash(self):
        for name, context in TORCH_SERVICES.items():
            with self.subTest(name):
                install = requirements_install(instructions(context / "Dockerfile"))[2]
                self.assertIn("--require-hashes", install.split())

    def test_the_embedders_are_baked_in_with_fastembed(self):
        for name in FASTEMBED_SERVICES:
            with self.subTest(name):
                dockerfile = (TORCH_SERVICES[name] / "Dockerfile").read_text(encoding="utf-8")
                self.assertIn("ENV FASTEMBED_CACHE_PATH=", dockerfile)
                self.assertIn("from fastembed import TextEmbedding", dockerfile)
                self.assertNotIn("sentence_transformers", dockerfile)


class CpuImageCheck(unittest.TestCase):
    def test_a_cpu_only_environment_with_its_pinned_torch_passes(self):
        code, out = check("fastapi==0.128.0\ntorch==2.14.1+cpu\nnumpy==1.26.4\n")
        self.assertEqual(code, 0, out)
        self.assertIn("torch 2.14.1+cpu", out)

    def test_an_nvidia_package_fails_and_is_named(self):
        code, out = check("torch==2.14.1+cpu\nnvidia-cudnn-cu13==9.24.0.43\n")
        self.assertEqual(code, 1)
        self.assertIn("nvidia-cudnn-cu13", out)

    def test_package_names_are_compared_like_pip_compares_them(self):
        code, out = check("torch==2.14.1+cpu\nNVIDIA_cublas.CU12==12.8.4.1\n")
        self.assertEqual(code, 1)
        self.assertIn("NVIDIA_cublas.CU12", out)

    def test_the_cuda_runtime_and_triton_fail(self):
        for package in ("cuda-toolkit==13.0.3", "cuda-bindings==13.0.3", "triton==3.8.0"):
            with self.subTest(package):
                code, out = check(f"torch==2.14.1+cpu\n{package}\n")
                self.assertEqual(code, 1)
                self.assertIn(package.split("==")[0], out)

    def test_a_cuda_build_of_torch_fails(self):
        for torch in ("torch==2.14.1", "torch==2.14.1+cu130"):
            with self.subTest(torch):
                code, out = check(f"{torch}\n")
                self.assertEqual(code, 1)
                self.assertIn("not the CPU build", out)

    def test_a_torch_other_than_the_pinned_one_fails(self):
        code, out = check("torch==2.13.0+cpu\n")
        self.assertEqual(code, 1)
        self.assertIn("pins torch==2.14.1", out)

    def test_direct_url_lines_are_read_by_name(self):
        code, out = check(
            "torch==2.14.1+cpu\n"
            "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/"
            "en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl\n"
        )
        self.assertEqual(code, 0, out)

    def test_an_empty_package_list_fails_instead_of_passing_silently(self):
        code, out = check("\n")
        self.assertEqual(code, 1)
        self.assertIn("no packages", out)

    def test_a_cpu_image_without_torch_passes(self):
        code, out = check_cpu_set("fastapi==0.128.0\nfastembed==0.8.1\nonnxruntime==1.30.0\n")
        self.assertEqual(code, 0, out)
        self.assertIn("no torch", out)

    def test_any_torch_in_a_cpu_image_fails_even_the_cpu_build(self):
        for torch in ("torch==2.14.1+cpu", "torch==2.14.1"):
            with self.subTest(torch):
                code, out = check_cpu_set(f"fastapi==0.128.0\n{torch}\n")
                self.assertEqual(code, 1)
                self.assertIn("is in a CPU image", out)
                self.assertIn("pins no torch", out)

    def test_sentence_transformers_in_a_cpu_image_fails(self):
        code, out = check_cpu_set("fastapi==0.128.0\nsentence_transformers==3.4.1\n")
        self.assertEqual(code, 1)
        self.assertIn("sentence_transformers==3.4.1 is in a CPU image", out)

    def test_without_a_requirements_file_torch_is_not_allowed(self):
        code, out = run_check("fastapi==0.128.0\ntorch==2.14.1+cpu\n", requirements=None)
        self.assertEqual(code, 1)
        self.assertIn("is in a CPU image", out)


@needs_yaml
class ComposeCpuOverlay(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.base = load_yaml(INFRA / profiles.BASE_COMPOSE)["services"]
        cls.overlay = load_yaml(INFRA / profiles.CPU_OVERLAY)["services"]

    def test_the_cpu_overlay_builds_every_torch_service_from_the_cpu_index(self):
        for name in TORCH_SERVICES:
            with self.subTest(name):
                self.assertEqual(
                    build_args(self.overlay[name]).get("TORCH_INDEX_URL"), CPU_TORCH_INDEX
                )

    def test_the_overlay_only_adds_build_args_to_the_base_build(self):
        for name in TORCH_SERVICES:
            with self.subTest(name):
                self.assertEqual(set(self.overlay[name]["build"]), {"args"})

    def test_the_base_compose_leaves_torch_on_the_dockerfile_default(self):
        for name in TORCH_SERVICES:
            with self.subTest(name):
                self.assertNotIn("TORCH_INDEX_URL", build_args(self.base[name]))

    def resolved_index(self, profile: str, name: str, context: Path) -> str:
        layers = {
            profiles.BASE_COMPOSE: self.base,
            profiles.CPU_OVERLAY: self.overlay,
        }
        files = profiles.env_for(profile, {"os": {"platform": "linux"}})["COMPOSE_FILE"].split(":")
        steps = instructions(context / "Dockerfile")
        index = torch_index_default(steps, torch_install(steps)[1])[1]
        for file in files:
            index = build_args(layers[file].get(name) or {}).get("TORCH_INDEX_URL", index)
        return index

    def test_each_profile_builds_torch_from_the_index_its_hardware_needs(self):
        for profile in profiles.PROFILE_ORDER:
            expected = CPU_TORCH_INDEX if profiles.is_cpu_profile(profile) else DEFAULT_INDEX
            for name, context in TORCH_SERVICES.items():
                with self.subTest(f"{profile} {name}"):
                    self.assertEqual(self.resolved_index(profile, name, context), expected)

    def test_cpu_profiles_install_no_torch_and_gpu_profiles_keep_it(self):
        for profile in profiles.PROFILE_ORDER:
            cpu = profiles.is_cpu_profile(profile)
            for name, context in TORCH_SERVICES.items():
                with self.subTest(f"{profile} {name}"):
                    chosen = chosen_requirements(
                        context, self.resolved_index(profile, name, context)
                    )
                    self.assertEqual(chosen, CPU_LOCK if cpu else GPU_LOCK)
                    # CPU images must have no torch; GPU images should have torch
                    # except for vLLM-only services like MAS (B-108)
                    has_torch = bool(torch_requirements(context / chosen))
                    if cpu:
                        self.assertFalse(has_torch, f"{name} CPU should not have torch")
                    elif name != "mas":
                        self.assertTrue(has_torch, f"{name} GPU should have torch")


@needs_yaml
class CiCpuImageJob(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.job = load_yaml(CI_WORKFLOW)["jobs"][CPU_IMAGE_JOB]
        cls.matrix = cls.job["strategy"]["matrix"]["include"]
        cls.script = "\n".join(step.get("run", "") for step in cls.job["steps"])

    def test_the_job_builds_every_torch_service(self):
        self.assertEqual({entry["service"] for entry in self.matrix}, set(TORCH_SERVICES))

    def test_each_matrix_entry_names_the_build_context_of_its_service(self):
        for entry in self.matrix:
            with self.subTest(entry["service"]):
                self.assertEqual(SERVICES / entry["context"], TORCH_SERVICES[entry["service"]])

    def test_the_images_are_built_through_the_cpu_overlay(self):
        self.assertRegex(
            self.script,
            rf"-f {re.escape(profiles.BASE_COMPOSE)} -f {re.escape(profiles.CPU_OVERLAY)}"
            r"\s*\\?\s*build \$\{\{ matrix\.service \}\}",
        )

    def test_every_built_image_is_checked_for_cuda_packages_and_torch(self):
        self.assertIn("pip list --format=freeze", self.script)
        self.assertIn("scripts/ci/check-cpu-image.py", self.script)
        self.assertIn(f"src/services/${{{{ matrix.context }}}}/{CPU_REQUIREMENTS}", self.script)

    def test_the_requirements_the_job_checks_against_pin_no_torch(self):
        for entry in self.matrix:
            with self.subTest(entry["service"]):
                self.assertEqual(
                    torch_requirements(SERVICES / entry["context"] / CPU_REQUIREMENTS), []
                )

    def test_the_job_waits_for_the_wiring_checks(self):
        self.assertIn("cpu-build-wiring", self.job.get("needs", []))


if __name__ == "__main__":
    unittest.main()
