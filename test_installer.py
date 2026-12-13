"""Exercise the same prerequisite check that blocks package installation in Setup."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class InstallerTests(unittest.TestCase):
    def test_release_has_a_named_download_and_matching_hash_link(self):
        import re

        import updates

        for doc in ("README.md", "TESTER.md"):
            links = re.findall(
                r"\]\((https://github.com/rbrtbiehl/FocalCircuit/releases/download/[^)]+)\)",
                Path(doc).read_text(encoding="utf-8"),
            )
            url = f"{updates.RELEASES}/download/v{updates.VERSION}/FocalCircuit-Setup-{updates.VERSION}-x64.exe"
            self.assertIn(url, links)
            self.assertIn(url + ".sha256", links)

    def test_python_gate_rejects_incompatible_builds(self):
        import setup_runtime as runtime

        for args in (
            ((3, 11), "win-amd64", False),
            ((3, 15), "win-amd64", False),
            ((3, 14), "win32", False),
            ((3, 13), "win-arm64", False),
            ((3, 14), "win-amd64", True),
        ):
            with self.subTest(args=args):
                self.assertFalse(runtime.compatible(*args))
        for minor in (12, 13, 14):
            self.assertTrue(runtime.compatible((3, minor), "win-amd64", False))

    def test_missing_media_and_runtime_are_distinct(self):
        import setup_runtime as runtime

        def missing(name):
            raise OSError("missing " + name)

        self.assertEqual(runtime.check_libraries(missing), 11)
        self.assertEqual(runtime.check_libraries(missing, diagnose=True), 11)

        def media_only(name):
            if not name.lower().startswith("mf"):
                missing(name)

        self.assertEqual(runtime.check_libraries(media_only), 0)
        self.assertEqual(runtime.check_libraries(media_only, diagnose=True), 12)
        self.assertEqual(runtime.check_libraries(lambda name: None, diagnose=True), 0)

    @unittest.skipUnless(sys.platform == "win32", "Windows command interpreter")
    def test_retry_without_launcher_or_path_and_no_install_side_effects(self):
        with tempfile.TemporaryDirectory(prefix="Setup test ") as tmp:
            root = Path(tmp)
            for name in ("Setup.cmd", "setup_runtime.py"):
                (root / name).write_bytes(Path(name).read_bytes())
            env = dict(os.environ, PATH=os.environ["SystemRoot"] + r"\System32")
            cmd = [os.environ["COMSPEC"], "/d", "/c", "Setup.cmd", "--check"]
            env["FC_PYTHON"] = str(root / "missing python.exe")
            result = subprocess.run(cmd, cwd=root, env=env, timeout=30, check=False)
            self.assertEqual(result.returncode, 10)
            env["FC_PYTHON"] = sys.executable
            self.assertEqual(
                subprocess.run(
                    cmd, cwd=root, env=env, timeout=30, check=False
                ).returncode,
                0,
            )
            self.assertFalse((root / ".venv").exists())
