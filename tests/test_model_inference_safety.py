#!/usr/bin/env python3
"""Security regressions for model-output deserialization."""

from __future__ import annotations

import os
import pickle
import sys
import tempfile
import unittest
from pathlib import Path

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
        import shutil

        shutil.rmtree(self.temp_dir, ignore_errors=True)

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


if __name__ == "__main__":
    unittest.main()
