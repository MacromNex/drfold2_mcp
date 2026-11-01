#!/usr/bin/env python3
"""Security regressions for the advertised example command wrappers."""

from __future__ import annotations

import importlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
TMP_ROOT = Path("/data1024/macromnex/tmp/drfold2_mcp/tests")
sys.path.insert(0, str(EXAMPLES))


class ExampleSecurityTest(unittest.TestCase):
    def setUp(self):
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp_dir = Path(
            tempfile.mkdtemp(prefix="example-security-", dir=str(TMP_ROOT))
        )
        self.repo = self.temp_dir / "repo" / "DRfold2"
        (self.repo / "model_hub" / "cfg_95").mkdir(parents=True)
        (self.repo / "cfg_95").mkdir(parents=True)
        model_script = self.repo / "cfg_95" / "test_modeldir.py"
        model_script.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "print('fake model', sys.argv[1:])\n"
        )
        model_script.chmod(0o755)
        self.input_file = self.temp_dir / (
            "test;touch${IFS}injection_sentinel;.fasta"
        )
        self.input_file.write_text(">test\nAUGCAUGC\n")
        self.output_dir = self.temp_dir / "output"

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _run_example(self, module_name: str, function_name: str, args: tuple):
        module = importlib.import_module(module_name)
        module.repo_path = self.repo
        function = getattr(module, function_name)
        function(*args)
        self.assertFalse(
            (self.repo / "injection_sentinel").exists(),
            f"{module_name} executed a shell-injected command",
        )

    def test_basic_example_does_not_use_a_shell(self):
        self._run_example(
            "use_case_1_basic_prediction",
            "run_basic_prediction",
            (str(self.input_file), str(self.output_dir), "cpu"),
        )

    def test_ensemble_example_does_not_use_a_shell(self):
        self._run_example(
            "use_case_2_ensemble_prediction",
            "run_ensemble_prediction",
            (str(self.input_file), str(self.output_dir), "cpu", 1),
        )

    def test_model_inference_example_does_not_use_a_shell(self):
        self._run_example(
            "use_case_4_model_inference",
            "run_model_inference",
            (
                str(self.input_file),
                str(self.output_dir),
                "cfg_95",
                "cpu",
            ),
        )


if __name__ == "__main__":
    unittest.main()
