#!/usr/bin/env python3
"""Regressions for async job submission, lifecycle, and path boundaries."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


ROOT = Path(__file__).resolve().parents[1]
TMP_ROOT = Path("/data1024/macromnex/tmp/drfold2_mcp/tests")
SERVER = ROOT / "src" / "server.py"
FIXTURE = ROOT / "examples" / "data" / "test_sequence.fasta"
sys.path.insert(0, str(ROOT / "src"))

from jobs.manager import JobManager


def make_temp(prefix: str) -> Path:
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(TMP_ROOT)))


async def call(session, name: str, arguments: dict):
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


async def poll_job(session, job_id: str, timeout: float = 60):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        _, last = await call(session, "get_job_status", {"job_id": job_id})
        if isinstance(last, dict) and last.get("status") in {
            "completed",
            "failed",
            "cancelled",
        }:
            return last
        await __import__("asyncio").sleep(0.2)
    return last or {"status": "POLL_TIMEOUT"}


class JobManagerLifecycleTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = make_temp("job-manager-")
        self.jobs_dir = self.temp_dir / "jobs"
        self.out_dir = self.temp_dir / "out"
        self.tools_dir = self.temp_dir / "tools"
        self.tools_dir.mkdir()
        self.sleep_script = self.tools_dir / "sleep_job.py"
        self.sleep_script.write_text(
            """
import argparse
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--duration", type=float, default=3.0)
parser.add_argument("--output", required=True)
args = parser.parse_args()
Path(args.output).mkdir(parents=True, exist_ok=True)
print("line-1", flush=True)
print("line-2", flush=True)
print("line-3", flush=True)
time.sleep(args.duration)
(Path(args.output) / "done.txt").write_text("done\\n")
""".lstrip(),
            encoding="utf-8",
        )
        (self.temp_dir / "env").symlink_to(Path(sys.prefix), target_is_directory=True)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_cancel_is_terminal_and_log_total_is_not_tail_length(self):
        manager = JobManager(
            jobs_dir=self.jobs_dir,
            output_root=self.temp_dir,
        )
        submitted = manager.submit_job(
            script_path=str(self.sleep_script),
            args={"duration": 5},
            job_name="cancel-test",
            output_dir=self.out_dir,
        )
        job_id = submitted["job_id"]
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if job_id in manager._running_jobs:
                break
            time.sleep(0.05)
        else:
            self.fail("job never entered the running state")

        cancelled = manager.cancel_job(job_id)
        self.assertEqual(cancelled["status"], "success")
        time.sleep(0.5)
        final = manager.get_job_status(job_id)
        self.assertEqual(final["status"], "cancelled")

        log = manager.get_job_log(job_id, tail=1)
        self.assertEqual(len(log["log_lines"]), 1)
        self.assertGreaterEqual(log["total_lines"], 3)

    def test_job_id_must_not_escape_jobs_root(self):
        manager = JobManager(
            jobs_dir=self.jobs_dir,
            output_root=self.temp_dir,
        )
        outside = self.temp_dir / "outside"
        outside.mkdir()
        (outside / "job.log").write_text("secret\n", encoding="utf-8")

        result = manager.get_job_log(str(outside), tail=1)

        self.assertEqual(result["status"], "error")
        self.assertNotIn("secret", json.dumps(result))


class MCPJobContractTest(unittest.IsolatedAsyncioTestCase):
    @asynccontextmanager
    async def server_session(self):
        temp_dir = make_temp("mcp-jobs-")
        env = os.environ.copy()
        env["TMPDIR"] = str(temp_dir)
        env["PYTHONPYCACHEPREFIX"] = str(temp_dir / "pycache")
        env["DRFOLD2_JOBS_DIR"] = str(temp_dir / "jobs")
        env["DRFOLD2_OUTPUT_ROOT"] = str(temp_dir)
        parameters = StdioServerParameters(
            command=sys.executable,
            args=[str(SERVER)],
            env=env,
        )
        try:
            async with stdio_client(parameters) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    yield session, temp_dir
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    async def test_all_async_submit_tools_complete_in_mock_mode(self):
        async with self.server_session() as (session, temp_dir):
            ensemble = await call(
                session,
                "submit_ensemble_prediction",
                {
                    "input_file": str(FIXTURE),
                    "output_dir": str(temp_dir / "ensemble"),
                    "max_models": 1,
                    "use_mock": True,
                },
            )
            submit, payload = ensemble
            self.assertFalse(getattr(submit, "isError", False), payload)
            self.assertEqual(payload.get("status"), "submitted")
            ensemble_final = await poll_job(session, payload["job_id"])
            self.assertEqual(ensemble_final.get("status"), "completed")
            self.assertTrue((temp_dir / "ensemble" / "relax").is_dir())

            batch = await call(
                session,
                "submit_batch_rna_prediction",
                {
                    "input_files": [str(FIXTURE), str(FIXTURE)],
                    "output_dir": str(temp_dir / "batch"),
                    "use_mock": True,
                },
            )
            submit, payload = batch
            self.assertFalse(getattr(submit, "isError", False), payload)
            self.assertEqual(payload.get("status"), "submitted")
            batch_final = await poll_job(session, payload["job_id"])
            self.assertEqual(batch_final.get("status"), "completed")
            self.assertTrue((temp_dir / "batch" / "batch-summary.json").exists())

            comprehensive = await call(
                session,
                "submit_comprehensive_analysis",
                {
                    "input_file": str(FIXTURE),
                    "output_dir": str(temp_dir / "comprehensive"),
                    "include_refinement": True,
                    "include_ensemble": True,
                    "use_mock": True,
                },
            )
            submit, payload = comprehensive
            self.assertFalse(getattr(submit, "isError", False), payload)
            self.assertEqual(payload.get("status"), "submitted")
            comprehensive_final = await poll_job(session, payload["job_id"])
            self.assertEqual(comprehensive_final.get("status"), "completed")
            self.assertTrue(
                (temp_dir / "comprehensive" / "summary.json").exists()
            )

    async def test_job_log_absolute_path_is_rejected(self):
        async with self.server_session() as (session, temp_dir):
            sentinel = temp_dir / "sentinel"
            sentinel.mkdir()
            (sentinel / "job.log").write_text("secret\n", encoding="utf-8")
            result, payload = await call(
                session,
                "get_job_log",
                {"job_id": str(sentinel), "tail": 10},
            )
            self.assertEqual(payload.get("status"), "error")
            self.assertNotIn("secret", json.dumps(payload))

    async def test_mcp_output_directory_escape_is_rejected(self):
        async with self.server_session() as (session, temp_dir):
            outside = temp_dir.parent / f"{temp_dir.name}-outside"
            _, payload = await call(
                session,
                "submit_ensemble_prediction",
                {
                    "input_file": str(FIXTURE),
                    "output_dir": str(outside),
                    "max_models": 1,
                    "use_mock": True,
                },
            )

            self.assertEqual(payload.get("status"), "error")
            self.assertIn("output root", payload.get("error", "").lower())
            self.assertFalse(outside.exists())


if __name__ == "__main__":
    unittest.main()
