#!/usr/bin/env python3
"""Ensure legacy test entrypoints propagate real failures."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TMP_ROOT = Path("/data1024/macromnex/tmp/drfold2_mcp/tests")
RUNNERS = (
    "tests/simple_integration_test.py",
    "tests/test_full_workflow.py",
    "tests/test_server.py",
    "tests/test_server_direct.py",
    "tests/test_mcp_tools.py",
    "tests/run_integration_tests.py",
)


class LegacyRunnerContractTest(unittest.TestCase):
    def setUp(self):
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp_dir = Path(
            tempfile.mkdtemp(prefix="legacy-runner-", dir=str(TMP_ROOT))
        )
        (self.temp_dir / "forced_failure_test.py").write_text(
            """
import unittest


class ForcedFailureTest(unittest.TestCase):
    def test_forced_failure(self):
        self.fail("forced contract failure")
""".lstrip()
        )

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_legacy_runners_propagate_unittest_failure(self):
        env = os.environ.copy()
        env["DRFOLD2_CONTRACT_MODULES"] = "forced_failure_test"
        env["PYTHONPATH"] = os.pathsep.join(
            [str(self.temp_dir), str(ROOT), env.get("PYTHONPATH", "")]
        )
        for runner in RUNNERS:
            with self.subTest(runner=runner):
                completed = subprocess.run(
                    [sys.executable, runner],
                    cwd=ROOT,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                output = completed.stdout + completed.stderr
                self.assertNotEqual(completed.returncode, 0, output)
                self.assertIn("FAILED (failures=1)", output)


if __name__ == "__main__":
    unittest.main()
