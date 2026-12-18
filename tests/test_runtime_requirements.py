"""Version checks fail before TOML imports or configuration writes."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import runtime_requirements


class RuntimeRequirementsTests(unittest.TestCase):
    def test_supported_versions_are_accepted(self):
        for version in ((3, 11, 0), (3, 12, 0), (3, 13, 0), (3, 15, 2)):
            with self.subTest(version=version), patch.object(sys, "version_info", version):
                self.assertIsNone(runtime_requirements.require_python())

    def test_old_versions_report_interpreter_and_recovery(self):
        for version in ((3, 9, 6), (3, 10, 19)):
            with self.subTest(version=version), patch.object(sys, "version_info", version):
                with self.assertRaises(SystemExit) as caught:
                    runtime_requirements.require_python()
                message = str(caught.exception)
                self.assertIn("Python 3.11 or newer", message)
                self.assertIn(".".join(map(str, version)), message)
                self.assertIn("brew install python@3.13", message)
                self.assertIn("existing virtual environment", message)
                self.assertIn("docs/bootstrap.md#python-version-errors", message)

    def test_entrypoints_reject_old_python_before_tomllib_or_target_writes(self):
        code = '''
import importlib.abc
from pathlib import Path
import runpy
import sys
class BlockTomllib(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "tomllib":
            raise AssertionError("tomllib was imported before the version check")
sys.meta_path.insert(0, BlockTomllib())
script = Path(sys.argv[1])
sys.path.insert(0, str(script.parent))
sys.argv = sys.argv[1:]
sys.version_info = (3, 10, 0)
runpy.run_path(str(script), run_name="__main__")
'''
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary) / "untouched-home"
            env = dict(os.environ, HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
            for name in ("configure.py", "check.py"):
                with self.subTest(script=name):
                    args = ["install", "--clients", "opencode", "--home", str(home), "--apply"] if name == "configure.py" else []
                    result = subprocess.run([sys.executable, "-c", code, str(ROOT / "scripts" / name), *args],
                                            env=env, cwd=ROOT, capture_output=True, text=True, timeout=10)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Python 3.11 or newer", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertNotIn("AssertionError", result.stderr)
                    self.assertFalse(home.exists())

    def test_recovery_documentation_uses_explicit_interpreter_and_new_environment(self):
        macos = (ROOT / "docs/install-macos.md").read_text()
        bootstrap = (ROOT / "docs/bootstrap.md").read_text()
        self.assertIn("python3.13 -m venv .local/venv", macos)
        self.assertIn("## Python version errors", bootstrap)
        self.assertIn("python3.13 -m venv .local/venv-py313", bootstrap)
        self.assertIn("source .local/venv-py313/bin/activate", bootstrap)
        self.assertIn("Do not replace Apple's system Python", bootstrap)
