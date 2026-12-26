from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import image_verification  # noqa: E402
import images  # noqa: E402
from common import InstallError, Log, Result  # noqa: E402


class VerifyImages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.log = Log(self.root / "install.log")
        self.addCleanup(self.log.close, 0)
        (self.root / image_verification.COMMIT_FILE).write_text("a" * 40, encoding="ascii")
        self.services = {
            service: {"image": images.image_name("ghcr.io/horus-eip", service, "1.2.3", "cpu")}
            for service in images.APP_SERVICES
        }

    def run_verify(self, signature_ok=True, digest=True):
        calls = []

        def fake_run(cmd, log, **kwargs):
            calls.append(cmd)
            if cmd[0] == "docker":
                repository, _ = images.split_tag(cmd[-1])
                value = [repository + "@sha256:" + "b" * 64] if digest else []
                return Result(0, json.dumps(value), "")
            return Result(0 if signature_ok else 1, "", "invalid signature")

        with (
            mock.patch.object(image_verification, "_cosign", return_value=Path("/cosign")),
            mock.patch.object(image_verification, "run", side_effect=fake_run),
        ):
            image_verification.verify(self.log, self.root, self.services, "1.2.3")
        return calls

    def test_verifies_each_pulled_digest_against_release_identity_and_commit(self):
        calls = self.run_verify()
        checks = [cmd for cmd in calls if cmd[0] == "/cosign"]
        self.assertEqual(len(checks), len(images.APP_SERVICES))
        for cmd in checks:
            self.assertIn(image_verification.WORKFLOW + "@refs/tags/v1.2.3", cmd)
            self.assertIn("a" * 40, cmd)
            self.assertTrue(cmd[-1].endswith("@sha256:" + "b" * 64))

    def test_missing_digest_or_invalid_signature_stops(self):
        for kwargs in ({"digest": False}, {"signature_ok": False}):
            with self.subTest(kwargs=kwargs), self.assertRaises(InstallError):
                self.run_verify(**kwargs)

    def test_missing_service_or_commit_stops(self):
        del self.services["agent"]
        with self.assertRaises(InstallError):
            self.run_verify()
        (self.root / image_verification.COMMIT_FILE).write_bytes(b"\xff")
        with self.assertRaises(InstallError):
            self.run_verify()
        (self.root / image_verification.COMMIT_FILE).unlink()
        with self.assertRaises(InstallError):
            self.run_verify()


if __name__ == "__main__":
    unittest.main()
