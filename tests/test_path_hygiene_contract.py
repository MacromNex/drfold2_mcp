#!/usr/bin/env python3
"""Keep generated temporary work under the approved /data1024 boundary."""

from __future__ import annotations

import shutil
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "lib"))

import structure_refinement
import utils


class PathHygieneContractTest(unittest.TestCase):
    def test_shared_temp_directory_uses_project_runtime_root(self):
        temp_dir = utils.create_temp_directory("path-hygiene-")
        try:
            self.assertTrue(
                temp_dir.resolve().is_relative_to(Path("/data1024").resolve())
            )
            self.assertTrue(
                temp_dir.resolve().is_relative_to(
                    structure_refinement.RUNTIME_TMP_ROOT.resolve()
                )
            )
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_refinement_temp_root_is_under_data1024(self):
        self.assertTrue(
            structure_refinement.RUNTIME_TMP_ROOT.resolve().is_relative_to(
                Path("/data1024").resolve()
            )
        )


if __name__ == "__main__":
    unittest.main()
