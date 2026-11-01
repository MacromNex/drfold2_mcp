#!/usr/bin/env python3
"""Transport-level regressions for the synchronous MCP tool contract."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


ROOT = Path(__file__).resolve().parents[1]
TMP_ROOT = Path("/data1024/macromnex/tmp/drfold2_mcp/tests")
SERVER = ROOT / "src" / "server.py"
FIXTURE = ROOT / "examples" / "data" / "test_sequence.fasta"


class ServerContractTest(unittest.IsolatedAsyncioTestCase):
    @asynccontextmanager
    async def server_session(self):
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        temp_dir = Path(
            tempfile.mkdtemp(prefix="server-contract-", dir=str(TMP_ROOT))
        )
        env = os.environ.copy()
        env["TMPDIR"] = str(temp_dir)
        env["PYTHONPYCACHEPREFIX"] = str(temp_dir / "pycache")
        parameters = StdioServerParameters(
            command=os.sys.executable,
            args=[str(SERVER)],
            env=env,
        )
        import shutil

        try:
            async with stdio_client(parameters) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    yield session, temp_dir
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    async def call(self, session, name: str, arguments: dict) -> tuple[object, object]:
        result = await session.call_tool(name, arguments)
        texts = [
            item.text
            for item in (getattr(result, "content", None) or [])
            if getattr(item, "text", None) is not None
        ]
        payload = None
        if texts:
            try:
                payload = json.loads(texts[0])
            except json.JSONDecodeError:
                payload = texts[0]
        return result, payload

    async def test_predict_reports_error_when_underlying_prediction_fails(self):
        async with self.server_session() as (session, temp_dir):
            output = temp_dir / "invalid-model.pdb"
            result, payload = await self.call(
                session,
                "predict_rna_structure",
                {
                    "input_file": str(FIXTURE),
                    "output_file": str(output),
                    "model_config": "cfg_bogus",
                    "use_mock": False,
                },
            )

            self.assertEqual(payload.get("status"), "error")
            self.assertFalse(output.exists())
            self.assertFalse(bool(getattr(result, "isError", False)))

    async def test_validate_rna_fasta_accepts_the_bundled_fixture(self):
        async with self.server_session() as (session, _):
            _, payload = await self.call(
                session,
                "validate_rna_fasta",
                {"file_path": str(FIXTURE)},
            )

            self.assertEqual(payload.get("status"), "success")
            self.assertEqual(payload.get("num_sequences"), 1)
            self.assertTrue(payload["sequences"][0]["valid"])
            self.assertEqual(payload["sequences"][0]["length"], 30)

    async def test_run_model_inference_reaches_the_implementation(self):
        async with self.server_session() as (session, temp_dir):
            output_dir = temp_dir / "inference"
            _, payload = await self.call(
                session,
                "run_model_inference",
                {
                    "input_file": str(FIXTURE),
                    "output_dir": str(output_dir),
                    "use_mock": True,
                    "analyze_output": False,
                },
            )

            self.assertEqual(payload.get("status"), "success")
            self.assertEqual(Path(payload["output_directory"]), output_dir)
            self.assertTrue((output_dir / "cfg_95_mock.ret").exists())

    async def test_refine_reports_error_when_underlying_refinement_fails(self):
        async with self.server_session() as (session, temp_dir):
            invalid_pdb = temp_dir / "invalid.pdb"
            invalid_pdb.write_text("not a pdb\n", encoding="utf-8")
            output = temp_dir / "refined.pdb"
            _, payload = await self.call(
                session,
                "refine_rna_structure",
                {
                    "input_file": str(invalid_pdb),
                    "output_file": str(output),
                    "steps": 10,
                    "use_mock": False,
                },
            )

            self.assertEqual(payload.get("status"), "error")
            self.assertFalse(output.exists())

    async def test_sync_tools_report_actual_method_and_unknown_step_count(self):
        async with self.server_session() as (session, temp_dir):
            predicted = temp_dir / "mock.pdb"
            _, prediction = await self.call(
                session,
                "predict_rna_structure",
                {
                    "input_file": str(FIXTURE),
                    "output_file": str(predicted),
                    "use_mock": True,
                },
            )
            self.assertEqual(prediction.get("status"), "success")
            self.assertEqual(prediction.get("prediction_method"), "mock")

            _, refinement = await self.call(
                session,
                "refine_rna_structure",
                {
                    "input_file": str(predicted),
                    "output_file": str(temp_dir / "refined.pdb"),
                    "steps": 7,
                    "use_mock": True,
                },
            )
            self.assertEqual(refinement.get("status"), "success")
            self.assertEqual(refinement.get("refinement_method"), "mock")
            self.assertEqual(refinement.get("steps_requested"), 7)
            self.assertIsNone(refinement.get("steps_completed"))

    async def test_model_tools_expose_and_propagate_device(self):
        async with self.server_session() as (session, temp_dir):
            listed = await session.list_tools()
            tools = {tool.name: tool for tool in listed.tools}
            for name in (
                "predict_rna_structure",
                "run_model_inference",
                "submit_ensemble_prediction",
                "submit_batch_rna_prediction",
                "submit_comprehensive_analysis",
            ):
                schema = getattr(tools[name], "inputSchema", None)
                if schema is None:
                    schema = getattr(tools[name], "input_schema")
                self.assertIn("device", schema["properties"], name)

            output = temp_dir / "gpu-selection-mock.pdb"
            _, payload = await self.call(
                session,
                "predict_rna_structure",
                {
                    "input_file": str(FIXTURE),
                    "output_file": str(output),
                    "device": "cuda",
                    "use_mock": True,
                },
            )
            self.assertEqual(payload.get("status"), "success")
            self.assertEqual(
                payload["metadata"]["config"]["device"],
                "cuda",
            )


if __name__ == "__main__":
    unittest.main()
