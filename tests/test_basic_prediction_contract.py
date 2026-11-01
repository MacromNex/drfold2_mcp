#!/usr/bin/env python3
"""Contract tests for basic prediction path, pipeline, and configuration."""

from __future__ import annotations

import os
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

import basic_prediction


class BasicPredictionContractTest(unittest.TestCase):
    def setUp(self):
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp_dir = Path(
            tempfile.mkdtemp(prefix="basic-contract-", dir=str(TMP_ROOT))
        )
        self.repo = self.temp_dir / "repo" / "DRfold2"
        self.command_log = self.repo / "commands.log"
        self._build_fake_repo(self.repo)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    @staticmethod
    def _write_script(path: Path, source: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
        path.chmod(0o755)

    def _append_command(self, name: str) -> str:
        return (
            "from pathlib import Path\n"
            f"with Path({str(self.command_log)!r}).open('a') as handle:\n"
            f"    handle.write({name!r} + '\\n')\n"
        )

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
            "import sys\nfrom pathlib import Path\n"
            + self._append_command("inference")
            + """
input_file = Path(sys.argv[2])
if not input_file.is_absolute() or not input_file.is_file():
    raise SystemExit(2)
prefix = Path(sys.argv[3])
Path(f"{prefix}model_0.ret").write_text("real-ret")
Path(f"{prefix}model_0.pdb").write_text(
    "HEADER    REAL DRFOLD2 CANDIDATE\\n"
    "ATOM      1  C4'   U A   1       1.000   2.000   3.000\\n"
)
""".lstrip(),
        )
        self._write_script(
            repo / "PotentialFold" / "Selection.py",
            "import sys\nfrom pathlib import Path\n"
            + self._append_command("selection")
            + 'Path(sys.argv[3]).write_text("selection-score")\n',
        )
        self._write_script(
            repo / "PotentialFold" / "Optimization.py",
            "import sys\nfrom pathlib import Path\n"
            + self._append_command("optimization")
            + """
Path(f"{sys.argv[2]}_from_cfg_95_model_0.ret.pdb").write_text(
    "HEADER    REAL OPTIMIZED MODEL\\n"
    "ATOM      1  C4'   U A   1       4.000   5.000   6.000\\n"
)
""".lstrip(),
        )
        self._write_script(
            repo / "Arena" / "Arena",
            "#!/usr/bin/env python3\nimport sys\nfrom pathlib import Path\n"
            + self._append_command("arena")
            + """
Path(sys.argv[2]).write_text(
    "HEADER    REAL ARENA RELAXED MODEL\\n"
    "ATOM      1  P     U A   1       7.000   8.000   9.000\\n"
)
""".lstrip(),
        )

    def _run(self, input_file: str | Path, config: dict) -> dict:
        output = self.temp_dir / "basic.pdb"
        with patch.object(basic_prediction, "REPO_PATH", self.repo):
            return basic_prediction.run_basic_prediction(
                input_file=input_file,
                output_file=output,
                config=config,
            )

    def test_relative_input_is_absolute_before_repo_cwd(self):
        previous = Path.cwd()
        try:
            os.chdir(ROOT)
            result = self._run(
                "examples/data/test_sequence.fasta",
                {"use_mock": False, "device": "cpu", "timeout": 30},
            )
        finally:
            os.chdir(previous)

        self.assertTrue(result["success"], result)
        commands = self.command_log.read_text().splitlines()
        self.assertEqual(
            commands, ["inference", "selection", "optimization", "arena"]
        )

    def test_real_prediction_uses_selection_optimization_and_arena(self):
        result = self._run(
            FIXTURE,
            {"use_mock": False, "device": "cpu", "timeout": 30},
        )

        self.assertTrue(result["success"], result)
        self.assertEqual(result["result"]["prediction_method"], "drfold2")
        content = Path(result["output_file"]).read_text()
        self.assertIn("REAL ARENA RELAXED MODEL", content)
        self.assertNotIn("MOCK", content)
        commands = self.command_log.read_text().splitlines()
        self.assertEqual(
            commands, ["inference", "selection", "optimization", "arena"]
        )

    def test_nested_configuration_is_applied(self):
        output = self.temp_dir / "nested.pdb"
        nested = {
            "model": {"config": "cfg_99", "device": "cuda"},
            "processing": {"use_mock": True, "timeout": 60},
        }
        with patch.object(
            basic_prediction, "REPO_PATH", self.temp_dir / "missing-repo"
        ):
            result = basic_prediction.run_basic_prediction(
                input_file=FIXTURE,
                output_file=output,
                config=nested,
            )

        self.assertTrue(result["success"], result)
        self.assertEqual(result["result"]["prediction_method"], "mock")
        effective = result["result"]["config"]
        self.assertEqual(effective["model_config"], "cfg_99")
        self.assertEqual(effective["device"], "cuda")
        self.assertTrue(effective["use_mock"])
        self.assertEqual(effective["timeout"], 60)


if __name__ == "__main__":
    unittest.main()
