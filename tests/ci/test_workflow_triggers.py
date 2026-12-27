from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

REPO = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO / ".github" / "workflows"
PULL_REQUEST_WORKFLOWS = ("ci.yml", "eval-testset.yml")
BRANCHES = ["main", "master"]
GROUP = (
    "${{ github.workflow }}-${{ github.event_name == 'pull_request' && "
    "format('pr-{0}', github.event.pull_request.number) || github.run_id }}"
)
CANCEL = "${{ github.event_name == 'pull_request' }}"
SECRETS = re.compile(r"\bsecrets\b|github\.token|GITHUB_TOKEN", re.IGNORECASE)

needs_yaml = unittest.skipUnless(yaml is not None, "needs PyYAML to read the workflows")


def load(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def triggers(workflow: dict) -> dict:
    return workflow.get("on", workflow.get(True))


def evaluate(expression: str, context: dict[str, object]) -> object:
    python = re.sub(r"github(?:\.[\w-]+)+", lambda match: repr(context[match.group(0)]), expression)
    python = re.sub(r"format\('([^']*)', ([^)]*)\)", r"'\1'.format(\2)", python)
    python = python.replace("&&", " and ").replace("||", " or ")
    return eval(python, {"__builtins__": {}})


def resolved(template: object, context: dict[str, object]) -> str:
    return re.sub(
        r"\$\{\{(.*?)\}\}", lambda match: str(evaluate(match.group(1), context)), str(template)
    )


def run(
    event: str, run_id: int, pull_request: int | None = None, workflow: str = "CI"
) -> dict[str, object]:
    return {
        "github.workflow": workflow,
        "github.event_name": event,
        "github.run_id": run_id,
        "github.event.pull_request.number": pull_request,
        "github.ref": "refs/heads/main",
        "github.head_ref": "feature" if pull_request else "",
        "github.sha": f"sha-{run_id}",
    }


@needs_yaml
class Triggers(unittest.TestCase):
    def test_ci_runs_on_main_master_pull_requests_and_by_hand(self):
        on = triggers(load("ci.yml"))
        self.assertEqual(set(on), {"push", "pull_request", "workflow_dispatch"})
        self.assertEqual(on["push"], {"branches": BRANCHES})
        self.assertIsNone(on["pull_request"])

    def test_the_evaluation_set_runs_on_the_same_branches_when_its_files_change(self):
        on = triggers(load("eval-testset.yml"))
        self.assertEqual(set(on), {"push", "pull_request", "workflow_dispatch"})
        self.assertEqual(on["push"]["branches"], BRANCHES)
        self.assertEqual(on["push"]["paths"], on["pull_request"]["paths"])
        self.assertEqual(set(on["pull_request"]), {"paths"})

    def test_no_workflow_names_a_retired_branch(self):
        for path in sorted(WORKFLOWS.glob("*.y*ml")):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path.name):
                self.assertNotIn("Sprint#1_September2026_Tek5", text)
                self.assertNotIn("pre-release-fix", text)

    def test_gpu_smoke_only_runs_for_main_pushes_in_the_original_repository(self):
        job = load("ci.yml")["jobs"]["gpu-smoke"]
        condition = job["if"]
        context = run("push", 101)
        context["github.repository"] = "Horus-EIP/horus"
        self.assertTrue(evaluate(condition, context))
        for overrides in (
            {"github.event_name": "pull_request"},
            {"github.event_name": "workflow_dispatch"},
            {"github.ref": "refs/heads/master"},
            {"github.repository": "another/horus"},
        ):
            with self.subTest(overrides):
                self.assertFalse(evaluate(condition, {**context, **overrides}))
        self.assertEqual(
            job["runs-on"],
            {
                "group": "horus-gpu-trusted",
                "labels": ["self-hosted", "linux", "x64", "horus-gpu-8gb"],
            },
        )


@needs_yaml
class Concurrency(unittest.TestCase):
    def test_a_new_commit_cancels_only_the_older_run_of_the_same_pull_request(self):
        for name in PULL_REQUEST_WORKFLOWS:
            with self.subTest(name):
                self.assertEqual(
                    load(name)["concurrency"], {"group": GROUP, "cancel-in-progress": CANCEL}
                )

    def test_two_commits_to_one_pull_request_share_a_group_and_cancel(self):
        for name in PULL_REQUEST_WORKFLOWS:
            workflow = load(name)
            group, cancel = (
                workflow["concurrency"]["group"],
                workflow["concurrency"]["cancel-in-progress"],
            )
            title = workflow["name"]
            first, second = run("pull_request", 101, 7, title), run("pull_request", 102, 7, title)
            with self.subTest(name):
                self.assertEqual(resolved(group, first), f"{title}-pr-7")
                self.assertEqual(resolved(group, first), resolved(group, second))
                self.assertEqual(resolved(cancel, second), "True")
                self.assertNotEqual(
                    resolved(group, first), resolved(group, run("pull_request", 103, 8, title))
                )

    def test_pushes_and_manual_runs_never_share_a_group_or_cancel(self):
        for name in PULL_REQUEST_WORKFLOWS:
            workflow = load(name)
            group, cancel = (
                workflow["concurrency"]["group"],
                workflow["concurrency"]["cancel-in-progress"],
            )
            title = workflow["name"]
            for event in ("push", "workflow_dispatch"):
                first, second = run(event, 101, workflow=title), run(event, 102, workflow=title)
                with self.subTest(f"{name} {event}"):
                    self.assertEqual(resolved(group, first), f"{title}-101")
                    self.assertNotEqual(resolved(group, first), resolved(group, second))
                    self.assertEqual(resolved(cancel, first), "False")


@needs_yaml
class ForkPullRequests(unittest.TestCase):
    def test_no_workflow_runs_pull_request_target(self):
        for path in sorted(WORKFLOWS.glob("*.y*ml")):
            with self.subTest(path.name):
                self.assertNotIn("pull_request_target", triggers(load(path.name)))

    def test_a_pull_request_run_reads_the_repository_and_needs_no_secret(self):
        for name in PULL_REQUEST_WORKFLOWS:
            workflow = load(name)
            with self.subTest(name):
                self.assertIn("pull_request", triggers(workflow))
                self.assertEqual(workflow["permissions"], {"contents": "read"})
                self.assertIsNone(SECRETS.search((WORKFLOWS / name).read_text(encoding="utf-8")))
                for job_name, job in workflow["jobs"].items():
                    with self.subTest(f"{name} {job_name}"):
                        self.assertNotIn("permissions", job)

    def test_only_the_pull_request_workflows_run_on_pull_requests(self):
        running = [
            path.name
            for path in sorted(WORKFLOWS.glob("*.y*ml"))
            if "pull_request" in triggers(load(path.name))
        ]
        self.assertEqual(running, list(PULL_REQUEST_WORKFLOWS))


class GpuRunnerHooks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.bin = root / "bin"
        self.bin.mkdir()
        self.state = root / "state"
        self.log = root / "systemctl.log"
        systemctl = self.bin / "systemctl"
        systemctl.write_text(
            "#!/bin/sh\n"
            'printf "%s\\n" "$2" >> "$TEST_LOG"\n'
            'case "$2" in\n'
            '  show) echo "$TEST_SERVICE_STATE" ;;\n'
            '  stop) exit "${TEST_STOP_EXIT:-0}" ;;\n'
            '  start) exit "${TEST_START_EXIT:-0}" ;;\n'
            "esac\n",
            encoding="utf-8",
        )
        systemctl.chmod(0o755)
        curl = self.bin / "curl"
        curl.write_text('#!/bin/sh\nexit "${TEST_HEALTH_EXIT:-0}"\n', encoding="utf-8")
        curl.chmod(0o755)
        sleep = self.bin / "sleep"
        sleep.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        sleep.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "HORUS_RUNNER_STATE_DIR": str(self.state),
            "TEST_LOG": str(self.log),
            "TEST_SERVICE_STATE": "active",
        }

    def hook(self, name, **env):
        return subprocess.run(
            ["bash", str(REPO / "scripts" / "ci" / "gpu-runner" / f"job-{name}.sh")],
            env={**self.env, **env},
            text=True,
            capture_output=True,
        )

    def test_running_vllm_is_stopped_and_restored(self):
        self.assertEqual(self.hook("start").returncode, 0)
        self.assertTrue((self.state / "restart-vllm").exists())
        self.assertEqual(self.hook("complete").returncode, 0)
        self.assertFalse((self.state / "restart-vllm").exists())
        self.assertEqual(self.log.read_text().splitlines(), ["show", "stop", "start"])

    def test_stopped_vllm_is_not_started(self):
        self.assertEqual(self.hook("start", TEST_SERVICE_STATE="inactive").returncode, 0)
        self.assertEqual(self.hook("complete").returncode, 0)
        self.assertEqual(self.log.read_text().splitlines(), ["show"])

    def test_failed_restart_keeps_marker_and_blocks_another_job(self):
        self.assertEqual(self.hook("start").returncode, 0)
        self.assertNotEqual(self.hook("complete", TEST_START_EXIT="1").returncode, 0)
        self.assertTrue((self.state / "restart-vllm").exists())
        self.assertNotEqual(self.hook("start").returncode, 0)
        self.assertEqual(self.hook("complete").returncode, 0)
        self.assertFalse((self.state / "restart-vllm").exists())

    def test_failed_stop_attempts_to_restore_vllm(self):
        self.assertNotEqual(self.hook("start", TEST_STOP_EXIT="1").returncode, 0)
        self.assertEqual(self.log.read_text().splitlines(), ["show", "stop", "start"])
        self.assertFalse((self.state / "restart-vllm").exists())

    def test_unhealthy_vllm_keeps_the_restart_pending(self):
        self.assertEqual(self.hook("start").returncode, 0)
        self.assertNotEqual(self.hook("complete", TEST_HEALTH_EXIT="1").returncode, 0)
        self.assertTrue((self.state / "restart-vllm").exists())


@needs_yaml
class BenchmarkKitSync(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.remote = self.root / "remote.git"
        self.work = self.root / "work"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.git(self.root, "init", "--bare", str(self.remote))
        self.git(self.root, "init", "-b", "main", str(self.work))
        self.git(self.work, "config", "user.name", "Test")
        self.git(self.work, "config", "user.email", "test@example.invalid")
        (self.work / "opensource" / "horus-bench-kit").mkdir(parents=True)
        (self.work / "opensource" / "horus-bench-kit" / "kit.txt").write_text("old")
        self.git(self.work, "add", ".")
        self.git(self.work, "commit", "-m", "main")
        self.git(self.work, "remote", "add", "origin", str(self.remote))
        self.git(self.work, "push", "-u", "origin", "main")
        self.kit = self.work / "standalone-bench-kit"
        self.git(self.root, "init", "-b", "main", str(self.kit))
        self.git(self.kit, "config", "user.name", "Test")
        self.git(self.kit, "config", "user.email", "test@example.invalid")
        (self.kit / "kit.txt").write_text("new")
        self.git(self.kit, "add", ".")
        self.git(self.kit, "commit", "-m", "kit")
        gh = self.bin / "gh"
        gh.write_text(
            "#!/bin/sh\n"
            'if [ "$2" = list ]; then printf "%s" "$TEST_PR"; '
            'elif [ "$2" = create ]; then touch "$TEST_PR_CREATED"; '
            "else exit 1; fi\n"
        )
        gh.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "REPOSITORY": "example/horus",
            "TEST_PR_CREATED": str(self.root / "pr-created"),
        }
        self.script = load("sync-bench-kit.yml")["jobs"]["sync"]["steps"][-1]["run"]

    def git(self, cwd, *args):
        return subprocess.run(
            ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
        ).stdout.strip()

    def sync(self, pr, check=True):
        return subprocess.run(
            ["bash", "-e", "-c", self.script],
            cwd=self.work,
            env={**self.env, "TEST_PR": pr},
            check=check,
            capture_output=True,
            text=True,
        )

    def fresh_checkout(self):
        self.git(self.work, "checkout", "main")
        self.git(self.work, "branch", "-D", "automation/sync-horus-bench-kit")

    def test_existing_pr_keeps_fixes_and_updates_only_when_kit_changes(self):
        self.sync("")
        self.assertTrue((self.root / "pr-created").exists())
        (self.work / "fix.txt").write_text("keep this fix")
        self.git(self.work, "add", "fix.txt")
        self.git(self.work, "commit", "-m", "fix")
        fix = self.git(self.work, "rev-parse", "HEAD")
        self.git(self.work, "push", "origin", "automation/sync-horus-bench-kit")
        self.fresh_checkout()

        self.sync("135")
        self.assertEqual(self.git(self.work, "rev-parse", "HEAD"), fix)
        self.assertEqual((self.work / "fix.txt").read_text(), "keep this fix")

        self.fresh_checkout()
        (self.kit / "kit.txt").write_text("newer")
        self.git(self.kit, "commit", "-am", "new kit")
        self.sync("135")
        self.git(self.work, "merge-base", "--is-ancestor", fix, "HEAD")
        self.assertEqual((self.work / "fix.txt").read_text(), "keep this fix")
        self.assertEqual((self.work / "opensource/horus-bench-kit/kit.txt").read_text(), "newer")
        self.assertEqual(
            self.git(self.work, "rev-parse", "HEAD"),
            self.git(
                self.root,
                "--git-dir",
                str(self.remote),
                "rev-parse",
                "refs/heads/automation/sync-horus-bench-kit",
            ),
        )

    def test_unrelated_remote_branch_is_not_overwritten(self):
        self.sync("")
        (self.work / "fix.txt").write_text("keep this fix")
        self.git(self.work, "add", "fix.txt")
        self.git(self.work, "commit", "-m", "fix")
        self.git(self.work, "push", "origin", "automation/sync-horus-bench-kit")
        original = self.git(self.work, "rev-parse", "HEAD")
        self.fresh_checkout()
        result = self.sync("", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(
            self.git(
                self.root,
                "--git-dir",
                str(self.remote),
                "rev-parse",
                "refs/heads/automation/sync-horus-bench-kit",
            ),
            original,
        )


if __name__ == "__main__":
    unittest.main()
