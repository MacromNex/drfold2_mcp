#!/usr/bin/env python3
"""Security regressions for model-output deserialization."""

from __future__ import annotations

import importlib
import os
import pickle
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
EXAMPLES = ROOT / "examples"
TMP_ROOT = Path("/data1024/macromnex/tmp/drfold2_mcp/tests")
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(EXAMPLES))

import model_inference
import use_case_4_model_inference


class EvilPickle:
    def __init__(self, sentinel: Path):
        self.sentinel = str(sentinel)

    def __reduce__(self):
        return (os.system, (f"touch {self.sentinel}",))


class ModelInferenceSafetyTest(unittest.TestCase):
    def setUp(self) -> None:
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp_dir = Path(
            tempfile.mkdtemp(prefix="inference-safety-", dir=str(TMP_ROOT))
        )
        self.sentinel = self.temp_dir / "executed"
        self.evil_path = self.temp_dir / "cfg_95_evil.pkl"
        self.evil_path.write_bytes(
            pickle.dumps(EvilPickle(self.sentinel), protocol=4)
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _write_fake_model_tree(self, script_source: str) -> Path:
        repo = self.temp_dir / "fake-repo"
        for config in ("cfg_95", "cfg_96", "cfg_97", "cfg_99"):
            model_dir = repo / "model_hub" / config
            model_dir.mkdir(parents=True)
            for index in range(20):
                (model_dir / f"model_{index}").write_bytes(b"weight")
            script = repo / config / "test_modeldir.py"
            script.parent.mkdir(parents=True)
            script.write_text("# fake model script\n", encoding="utf-8")
        rclm = repo / "model_hub" / "RCLM"
        rclm.mkdir()
        (rclm / "epoch_67000").write_bytes(b"rclm")
        (repo / "Arena").mkdir()
        arena = repo / "Arena" / "Arena"
        arena.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        arena.chmod(0o755)
        (repo / "cfg_95" / "test_modeldir.py").write_text(
            script_source,
            encoding="utf-8",
        )
        return repo

    def test_analysis_does_not_load_preexisting_untrusted_pickle(self):
        result = model_inference.run_model_inference(
            input_file=ROOT / "examples" / "data" / "test_sequence.fasta",
            output_dir=self.temp_dir,
            config={"use_mock": True, "analyze_output": True},
        )

        self.assertTrue(result["success"])
        self.assertFalse(self.sentinel.exists())
        analysis = result["result"]["output_analysis"]
        self.assertNotIn("cfg_95_evil.pkl", analysis["files_found"])

    def test_restricted_loader_rejects_disallowed_global(self):
        loader = getattr(model_inference, "safe_pickle_load", None)
        self.assertIsNotNone(loader, "safe_pickle_load must exist")
        with self.assertRaises((ValueError, pickle.UnpicklingError)):
            loader(self.evil_path)
        self.assertFalse(self.sentinel.exists())

    def test_restricted_loader_accepts_numpy_prediction_data(self):
        loader = getattr(model_inference, "safe_pickle_load", None)
        self.assertIsNotNone(loader, "safe_pickle_load must exist")
        benign = {
            "coor": np.zeros((3, 3, 3), dtype=np.float32),
            "plddt": np.ones((3, 3), dtype=np.float32),
        }
        path = self.temp_dir / "benign.ret"
        path.write_bytes(pickle.dumps(benign, protocol=4))

        loaded = loader(path)

        self.assertEqual(set(loaded), {"coor", "plddt"})
        self.assertEqual(loaded["coor"].shape, (3, 3, 3))
        self.assertTrue(np.isfinite(loaded["plddt"]).all())

    def test_example_analysis_rejects_untrusted_ret_pickle(self):
        evil_ret = self.temp_dir / "cfg_95_evil.ret"
        evil_ret.write_bytes(
            pickle.dumps(EvilPickle(self.sentinel), protocol=4)
        )

        use_case_4_model_inference.analyze_model_outputs(
            str(self.temp_dir), "cfg_95"
        )

        self.assertFalse(self.sentinel.exists())

    def test_stale_output_does_not_make_real_inference_succeed(self):
        fake_repo = self._write_fake_model_tree(
            "import sys\n"
            "print('no output written')\n"
            "raise SystemExit(0)\n"
        )
        output_dir = self.temp_dir / "real-output"
        output_dir.mkdir()
        (output_dir / "cfg_95_stale.ret").write_text(
            "preexisting\n",
            encoding="utf-8",
        )

        with patch.object(model_inference, "REPO_PATH", fake_repo):
            result = model_inference.run_model_inference(
                input_file=ROOT / "examples" / "data" / "test_sequence.fasta",
                output_dir=output_dir,
                config={
                    "model_config": "cfg_95",
                    "use_mock": False,
                    "analyze_output": False,
                },
            )

        self.assertFalse(result["success"])
        self.assertIsNone(result["output_dir"])

    def test_relative_input_is_resolved_before_real_subprocess(self):
        fake_repo = self._write_fake_model_tree(
            "import sys\n"
            "from pathlib import Path\n"
            "input_path = Path(sys.argv[2])\n"
            "if not input_path.is_absolute() or not input_path.is_file():\n"
            "    raise SystemExit(9)\n"
            "Path(sys.argv[3] + 'model_0.ret').write_text('new output')\n"
        )
        output_dir = self.temp_dir / "relative-output"
        previous = Path.cwd()
        try:
            os.chdir(ROOT)
            with patch.object(model_inference, "REPO_PATH", fake_repo):
                result = model_inference.run_model_inference(
                    input_file="examples/data/test_sequence.fasta",
                    output_dir=output_dir,
                    config={
                        "model_config": "cfg_95",
                        "use_mock": False,
                        "analyze_output": False,
                    },
                )
        finally:
            os.chdir(previous)

        self.assertTrue(result["success"], result)
        self.assertEqual(
            result["result"]["inference_method"],
            "drfold2",
        )

    def test_mcp_model_inference_rejects_stale_only_output(self):
        fake_repo = self._write_fake_model_tree(
            "print('no output written')\n"
            "raise SystemExit(0)\n"
        )
        output_dir = self.temp_dir / "mcp-stale-output"
        output_dir.mkdir()
        (output_dir / "cfg_95_stale.ret").write_text(
            "preexisting\n",
            encoding="utf-8",
        )
        with patch.object(model_inference, "REPO_PATH", fake_repo):
            server = importlib.import_module("src.server")
            payload = server.run_model_inference.fn(
                input_file=str(
                    ROOT / "examples" / "data" / "test_sequence.fasta"
                ),
                output_dir=str(output_dir),
                model_config="cfg_95",
                use_mock=False,
                analyze_output=False,
            )

        self.assertEqual(payload["status"], "error")
        self.assertIn("no new output", payload["error"])


if __name__ == "__main__":
    unittest.main()
