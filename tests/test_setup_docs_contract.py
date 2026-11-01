#!/usr/bin/env python3
"""Contracts for reproducible setup and secure download documentation."""

from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DRFOLD2_COMMIT = "3667d6ac44c5b14cff94c36e0371224acb2cdae5"
MODEL_MD5 = "6129d55397f1c5dd8604f90db59297d9"


class SetupDocsContractTest(unittest.TestCase):
    def test_requirements_pin_the_mcp_runtime(self):
        requirements = ROOT / "requirements.txt"
        self.assertTrue(requirements.is_file())
        pins = set(requirements.read_text().splitlines())
        for expected in (
            "fastmcp==2.14.1",
            "mcp==1.24.0",
            "pydantic-settings==2.16.1",
            "torch==2.9.1",
        ):
            self.assertIn(expected, pins)

    def test_quick_setup_clones_pinned_source_and_uses_requirements(self):
        script = (ROOT / "quick_setup.sh").read_text()
        self.assertIn("git clone", script)
        self.assertIn(DRFOLD2_COMMIT, script)
        self.assertIn("requirements.txt", script)
        self.assertIn("curl --fail", script)
        self.assertIn("md5sum -c", script)
        self.assertLess(script.index("md5sum -c"), script.index("tar -x"))
        self.assertNotIn("if [ -d repo/DRfold2 ]; then", script)
        self.assertIn('echo "Setup complete for DRFold2 MCP!"', script)

    def test_quick_setup_selects_available_cxx_for_arena(self):
        script = (ROOT / "quick_setup.sh").read_text()
        self.assertIn("command -v clang++", script)
        self.assertIn("CC=g++", script)

    def test_quick_setup_revalidates_existing_model_tree(self):
        script = (ROOT / "quick_setup.sh").read_text()
        self.assertIn("scripts/lib/model_validation.py", script)
        self.assertLess(
            script.index("scripts/lib/model_validation.py"),
            script.index("make -C \"$REPO_DIR/Arena\" Arena"),
        )

    def test_troubleshooting_uses_tls_and_checksum_verification(self):
        docs = "\n".join(
            [
                (ROOT / "README.md").read_text(),
                (ROOT / "reports" / "step4_execution.md").read_text(),
            ]
        )
        self.assertNotIn("zhanggroup.org.com", docs)
        self.assertNotIn("--no-check-certificate", docs)
        self.assertNotIn("curl -k", docs)
        self.assertIn("https://zhanggroup.org/DRfold2/res/model_hub.tar.gz", docs)
        self.assertIn(MODEL_MD5, docs)
        self.assertIn("md5sum -c", docs)


if __name__ == "__main__":
    unittest.main()
