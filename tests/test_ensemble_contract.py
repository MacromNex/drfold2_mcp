#!/usr/bin/env python3
"""Contract tests for the real DRfold2 ensemble pipeline."""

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
FIXTURE = ROOT / "examples" / "data" / "test_sequence.fasta"
sys.path.insert(0, str(SCRIPTS))

import ensemble_prediction


class EnsembleContractTest(unittest.TestCase):
    def setUp(self):
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp_dir = Path(
            tempfile.mkdtemp(prefix="ensemble-contract-", dir=str(TMP_ROOT))
        )
        self.repo = self.temp_dir / "repo" / "DRfold2"
        self._build_fake_repo(self.repo)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    @staticmethod
    def _write_script(path: Path, source: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
        path.chmod(0o755)

    def _build_fake_repo(self, repo: Path) -> None:
        model_dir = repo / "model_hub" / "cfg_95"
        model_dir.mkdir(parents=True)
        for index in range(20):
            (model_dir / f"model_{index}").write_bytes(b"weight")
        rclm = repo / "model_hub" / "RCLM"
        rclm.mkdir()
        (rclm / "epoch_67000").write_bytes(b"rclm")
        (repo / "cfg_for_selection.json").write_text("{}")
        (repo / "cfg_for_folding.json").write_text("{}")
        self._write_script(
            repo / "cfg_95" / "test_modeldir.py",
            """
import sys
from pathlib import Path

prefix = Path(sys.argv[3])
Path(f"{prefix}model_0.ret").write_text("real-ret")
Path(f"{prefix}model_0.pdb").write_text(
    "HEADER    REAL DRFOLD2 CANDIDATE\\n"
    "ATOM      1  C4'   U A   1       1.000   2.000   3.000\\n"
)
""".lstrip(),
        )
        self._write_script(
            repo / "PotentialFold" / "Clust.py",
            """
import sys
from pathlib import Path

Path(sys.argv[2]).write_text("cfg_95_model_0.pdb\\n")
""".lstrip(),
        )
        self._write_script(
            repo / "PotentialFold" / "Selection.py",
            """
import sys
from pathlib import Path

Path(sys.argv[3]).write_text("selection-score")
""".lstrip(),
        )
        self._write_script(
            repo / "PotentialFold" / "Optimization.py",
            """
import sys
from pathlib import Path

Path(f"{sys.argv[2]}_from_cfg_95_model_0.ret.pdb").write_text(
    "HEADER    REAL OPTIMIZED MODEL\\n"
    "ATOM      1  C4'   U A   1       4.000   5.000   6.000\\n"
)
""".lstrip(),
        )
        self._write_script(
            repo / "Arena" / "Arena",
            """
#!/usr/bin/env python3
import sys
from pathlib import Path

Path(sys.argv[2]).write_text(
    "HEADER    REAL ARENA RELAXED MODEL\\n"
    "ATOM      1  P     U A   1       7.000   8.000   9.000\\n"
)
""".lstrip(),
        )

    def _run(self) -> dict:
        output = self.temp_dir / "ensemble"
        with patch.object(ensemble_prediction, "REPO_PATH", self.repo):
            return ensemble_prediction.run_ensemble_prediction(
                input_file=FIXTURE,
                output_dir=output,
                config={
                    "use_mock": False,
                    "max_models": 1,
                    "device": "cpu",
                    "timeout": 30,
                },
            )

    def test_real_ensemble_uses_pipeline_output_not_mock_pdb(self):
        result = self._run()

        self.assertTrue(result["success"], result)
        self.assertEqual(result["result"]["prediction_method"], "drfold2")
        final_files = sorted(
            (Path(result["output_dir"]) / "relax").glob("*.pdb")
        )
        self.assertEqual(len(final_files), 1)
        content = final_files[0].read_text()
        self.assertIn("REAL ARENA RELAXED MODEL", content)
        self.assertNotIn("MOCK", content)
        self.assertTrue((Path(result["output_dir"]) / "folds" / "sel_1").exists())
        self.assertTrue(
            list((Path(result["output_dir"]) / "folds").glob("opt_1_from_*.pdb"))
        )

    def test_real_ensemble_fails_when_arena_does_not_create_output(self):
        arena = self.repo / "Arena" / "Arena"
        self._write_script(
            arena,
            """
#!/usr/bin/env python3
""".lstrip(),
        )

        result = self._run()

        self.assertFalse(result["success"], result)
        self.assertIsNone(result["output_dir"])
        self.assertFalse(
            list((self.temp_dir / "ensemble" / "relax").glob("*.pdb"))
        )

    def test_real_ensemble_rejects_mock_arena_output(self):
        arena = self.repo / "Arena" / "Arena"
        self._write_script(
            arena,
            """
#!/usr/bin/env python3
import sys
from pathlib import Path

Path(sys.argv[2]).write_text(
    "HEADER    RNA STRUCTURE MOCK\\n"
    "ATOM      1  P     U A   1       1.000   2.000   3.000\\n"
)
""".lstrip(),
        )

        result = self._run()

        self.assertFalse(result["success"], result)
        self.assertIsNone(result["output_dir"])
        self.assertFalse(
            list((self.temp_dir / "ensemble" / "relax").glob("*.pdb"))
        )


if __name__ == "__main__":
    unittest.main()
