"""Tests for scripts/ci/check-docstring-length.py (the pre-commit docstring cap)."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "ci" / "check-docstring-length.py"

spec = importlib.util.spec_from_file_location("check_docstring_length", SCRIPT)
check_docstring_length = importlib.util.module_from_spec(spec)
sys.modules["check_docstring_length"] = check_docstring_length
spec.loader.exec_module(check_docstring_length)


def _docstring_module(lines: int) -> str:
    body = "\n".join(f"line {n}" for n in range(1, lines - 1))
    return f'"""Title\n{body}\n"""\n\nVALUE = 1\n'


class CheckDocstringLengthTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def _run(self, argv: list[str]) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check_docstring_length.main(argv)
        return code, out.getvalue()

    def test_docstring_under_the_limit_passes(self):
        path = self._write("short.py", _docstring_module(5))

        code, out = self._run([str(path)])

        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_docstring_at_the_limit_passes(self):
        path = self._write("exact.py", _docstring_module(5))

        code, _ = self._run([str(path), "--max-lines", "5"])

        self.assertEqual(code, 0)

    def test_block_over_the_limit_fails_and_names_file_and_line(self):
        path = self._write(
            "long.py",
            "import os\n\n\ndef f():\n" + '    """Doc\n' + "    more\n" * 6 + '    """\n',
        )

        code, out = self._run([str(path), "--max-lines", "5"])

        self.assertEqual(code, 1)
        self.assertIn(f"{path}:5:", out)
        self.assertIn("is 8 lines (limit 5)", out)
        self.assertIn("1 docstring/comment block(s) exceed the cap.", out)

    def test_default_limit_is_40_lines(self):
        ok = self._write("forty.py", _docstring_module(40))
        too_long = self._write("forty_one.py", _docstring_module(41))

        self.assertEqual(self._run([str(ok)])[0], 0)
        code, out = self._run([str(too_long)])
        self.assertEqual(code, 1)
        self.assertIn("(limit 40)", out)

    def test_file_with_a_syntax_error_is_skipped(self):
        path = self._write("broken.py", _docstring_module(50) + "def oops(:\n")

        code, out = self._run([str(path), "--max-lines", "5"])

        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_directory_argument_skips_excluded_folders(self):
        self._write("pkg/migrations/0001_initial.py", _docstring_module(50))
        self._write("pkg/node_modules/lib/x.py", _docstring_module(50))
        self._write("pkg/ok.py", _docstring_module(3))

        code, out = self._run([str(self.root / "pkg"), "--max-lines", "5"])

        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_directory_argument_still_checks_other_folders(self):
        self._write("pkg/migrations/0001_initial.py", _docstring_module(50))
        flagged = self._write("pkg/services/long.py", _docstring_module(50))

        code, out = self._run([str(self.root / "pkg"), "--max-lines", "5"])

        self.assertEqual(code, 1)
        self.assertIn(f"{flagged}:1:", out)
        self.assertNotIn("migrations", out)

    def test_non_python_file_argument_is_ignored(self):
        path = self._write("notes.txt", _docstring_module(50))

        code, out = self._run([str(path), "--max-lines", "5"])

        self.assertEqual(code, 0)
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()
