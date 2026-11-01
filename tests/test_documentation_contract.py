#!/usr/bin/env python3
"""Executable documentation examples must reference supported paths/flags."""

from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class DocumentationContractTest(unittest.TestCase):
    def test_readme_uses_existing_test_entrypoint(self):
        readme = (ROOT / "README.md").read_text()
        self.assertNotIn("python test_mcp_tools.py", readme)
        self.assertTrue((ROOT / "tests" / "test_mcp_tools.py").is_file())

    def test_config_docs_do_not_advertise_unsupported_verbose_flag(self):
        config_docs = (ROOT / "configs" / "README.md").read_text()
        self.assertNotIn("--verbose --input", config_docs)

    def test_shared_library_imports_match_documentation(self):
        from scripts.lib import (
            check_drfold2_availability,
            load_fasta,
            load_json,
            validate_rna_sequence,
        )

        self.assertTrue(callable(load_fasta))
        self.assertTrue(callable(load_json))
        self.assertTrue(callable(validate_rna_sequence))
        self.assertTrue(callable(check_drfold2_availability))
        scripts_docs = (ROOT / "scripts" / "README.md").read_text()
        self.assertNotIn("`io.py`", scripts_docs)

    def test_execution_report_reflects_completed_validation(self):
        report = (ROOT / "reports" / "step4_execution.md").read_text()
        self.assertIn("Current Validation", report)
        self.assertNotIn("**Successful**: 0", report)
        self.assertNotIn(
            "While none of the use cases executed successfully",
            report,
        )


if __name__ == "__main__":
    unittest.main()
