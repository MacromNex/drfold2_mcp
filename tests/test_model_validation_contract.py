#!/usr/bin/env python3
"""Model and Arena readiness must require complete runnable artifacts."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
TMP_ROOT = Path("/data1024/macromnex/tmp/drfold2_mcp/tests")
sys.path.insert(0, str(SCRIPTS))

import basic_prediction
import model_inference
from lib import drfold2


class ModelValidationContractTest(unittest.TestCase):
    def setUp(self) -> None:
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp_dir = Path(
            tempfile.mkdtemp(prefix="model-validation-", dir=str(TMP_ROOT))
        )
        self.repo = self.temp_dir / "repo" / "DRfold2"
        for config in ("cfg_95", "cfg_96", "cfg_97", "cfg_99"):
            (self.repo / "model_hub" / config).mkdir(parents=True)
            script = self.repo / config / "test_modeldir.py"
            script.parent.mkdir(parents=True)
            script.write_text("# model placeholder\n", encoding="utf-8")
        (self.repo / "model_hub" / "RCLM").mkdir()
        (self.repo / "Arena").mkdir()
        (self.repo / "Arena" / "Arena").write_text(
            "not executable\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_empty_model_and_arena_paths_are_not_reported_available(self):
        basic_status = basic_prediction.check_drfold2_availability(
            repo_path=self.repo,
            model_config="cfg_95",
        )
        with patch.object(model_inference, "REPO_PATH", self.repo):
            inference_status = model_inference.check_model_availability(
                "cfg_95"
            )
        library_status = drfold2.check_drfold2_availability(
            base_path=self.temp_dir
        )
        library_info = drfold2.get_model_info(
            "cfg_95",
            base_path=self.temp_dir,
        )

        self.assertFalse(basic_status["model_available"])
        self.assertFalse(basic_status["arena_available"])
        self.assertFalse(inference_status["available"])
        self.assertEqual(library_status["available_models"], [])
        self.assertFalse(library_status["arena_available"])
        self.assertFalse(library_info["available"])

    def test_complete_model_tree_is_reported_available(self):
        for config in ("cfg_95", "cfg_96", "cfg_97", "cfg_99"):
            model_dir = self.repo / "model_hub" / config
            for index in range(20):
                (model_dir / f"model_{index}").write_bytes(b"weight")
        rclm = self.repo / "model_hub" / "RCLM"
        (rclm / "epoch_67000").write_bytes(b"rclm")
        arena = self.repo / "Arena" / "Arena"
        arena.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        arena.chmod(0o755)

        basic_status = basic_prediction.check_drfold2_availability(
            repo_path=self.repo,
            model_config="cfg_95",
        )
        with patch.object(model_inference, "REPO_PATH", self.repo):
            inference_status = model_inference.check_model_availability(
                "cfg_95"
            )
        library_status = drfold2.check_drfold2_availability(
            base_path=self.temp_dir
        )

        self.assertTrue(basic_status["model_available"])
        self.assertTrue(basic_status["arena_available"])
        self.assertTrue(inference_status["available"])
        self.assertEqual(
            library_status["available_models"],
            ["cfg_95", "cfg_96", "cfg_97", "cfg_99"],
        )
        self.assertTrue(library_status["arena_available"])


if __name__ == "__main__":
    unittest.main()
