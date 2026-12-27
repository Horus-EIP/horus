from __future__ import annotations

import unittest
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"


@unittest.skipIf(yaml is None, "needs PyYAML to read the workflow")
class AnalysisReportWorkflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]

    def test_semgrep_emits_and_uploads_reports_without_gating_on_findings(self):
        job = self.jobs["semgrep"]
        scan = next(step for step in job["steps"] if step.get("name") == "Scan and write reports")
        upload = next(step for step in job["steps"] if "upload-artifact" in step.get("uses", ""))

        self.assertEqual(scan["run"], "bash scripts/ci/run-semgrep.sh")
        self.assertEqual(upload["with"]["name"], "semgrep-report")
        self.assertEqual(upload["with"]["path"], ".reports/semgrep/")
        self.assertEqual(upload["if"], "always()")
        script = (REPO / "scripts" / "ci" / "run-semgrep.sh").read_text(encoding="utf-8")
        self.assertIn("--config p/security-audit", script)
        self.assertIn("--metrics=off", script)

    def test_sonarqube_community_build_runs_only_on_main_push_with_a_configured_server(self):
        job = self.jobs["sonar"]
        condition = job["if"]

        self.assertIn("github.event_name == 'push'", condition)
        self.assertIn("github.ref == 'refs/heads/main'", condition)
        self.assertIn("vars.SONAR_HOST_URL != ''", condition)
        self.assertNotIn("pull_request", condition)

        scan = next(
            step for step in job["steps"] if "sonarqube-scan-action@" in step.get("uses", "")
        )
        self.assertEqual(len(scan["uses"].split("@")[1].split()[0]), 40)
        self.assertEqual(scan["env"]["SONAR_HOST_URL"], "${{ vars.SONAR_HOST_URL }}")
        self.assertEqual(scan["env"]["SONAR_TOKEN"], "${{ secrets.SONAR_TOKEN }}")

    def test_sonarqube_downloads_coverage_reports_before_scanning(self):
        job = self.jobs["sonar"]
        download = next(
            step for step in job["steps"] if "download-artifact" in step.get("uses", "")
        )
        scan_index = next(
            index
            for index, step in enumerate(job["steps"])
            if "sonarqube-scan-action@" in step.get("uses", "")
        )
        download_index = job["steps"].index(download)

        self.assertEqual(download["with"]["pattern"], "coverage-*")
        self.assertEqual(download["with"]["path"], ".sonar/coverage")
        self.assertIs(download["with"]["merge-multiple"], True)
        self.assertLess(download_index, scan_index)

    def test_local_sonarqube_is_not_bound_to_a_public_interface(self):
        compose = yaml.safe_load(
            (REPO / "src" / "infra" / "docker-compose.sonar.yml").read_text(encoding="utf-8")
        )
        self.assertEqual(compose["services"]["sonarqube"]["ports"], ["127.0.0.1:9000:9000"])
        self.assertEqual(compose["services"]["scanner"]["profiles"], ["scan"])


if __name__ == "__main__":
    unittest.main()
