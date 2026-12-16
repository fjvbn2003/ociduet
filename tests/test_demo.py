"""Check the exact first-run command and output in both READMEs."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class FirstRun(unittest.TestCase):
    def assert_clean_home(self, env):
        def directories(home):
            result = []
            for path in Path(home).rglob("*"):
                self.assertFalse(path.is_symlink(), path)
                self.assertTrue(path.is_dir(), path)
                result.append(path.relative_to(home))
            return sorted(result)

        observed = directories(env["HOME"])
        if observed:
            # Rosetta can create empty cache directories for any executable.
            # Compare with an empty Python process in a separate fresh home.
            with tempfile.TemporaryDirectory() as control:
                subprocess.run(
                    [sys.executable, "-B", "-S", "-c", "pass"],
                    env=dict(env, HOME=control, TMPDIR=control),
                    cwd=ROOT,
                    check=True,
                    timeout=10,
                )
                self.assertEqual(observed, directories(control))

    def test_no_account_or_existing_data_required(self):
        for lang in ("en", "ko"):
            with self.subTest(lang=lang), tempfile.TemporaryDirectory(prefix="first run ") as tmp:
                args = ["-B", "tests/demo.py"] + (["--lang", "ko"] if lang == "ko" else [])
                env = {
                    "HOME": tmp,
                    "TMPDIR": tmp,
                    "PATH": os.environ["PATH"],
                    "PYTHONUTF8": "1",
                    "PYTHONNOUSERSITE": "1",
                    "PYTHONDONTWRITEBYTECODE": "1",
                }
                p = subprocess.run(
                    [sys.executable, *args],
                    cwd=ROOT,
                    env=env,
                    text=True,
                    encoding="utf-8",
                    capture_output=True,
                    timeout=45,
                )
                self.assertEqual(p.returncode, 0, p.stderr[-500:])
                self.assertEqual(p.stderr, "")
                self.assert_clean_home(env)
                path = ROOT / ("README.ko.md" if lang == "ko" else "README.md")
                text = path.read_text(encoding="utf-8")
                command = "```sh\npython3 " + " ".join(args) + "\n```"
                self.assertIn(command, text)
                self.assertTrue(p.stdout.endswith("\n"))
                self.assertGreaterEqual(len(p.stdout.splitlines()), 3)
                self.assertIn("```text\n" + p.stdout + "```", text.split(command, 1)[1][:800])
