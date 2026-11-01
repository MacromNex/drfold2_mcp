#!/usr/bin/env python3
"""Security regressions for async job storage and lifecycle boundaries."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TMP_ROOT = Path("/data1024/macromnex/tmp/drfold2_mcp/tests")
sys.path.insert(0, str(ROOT / "src"))

from jobs.manager import JobManager


class JobSecurityContractTest(unittest.TestCase):
    def setUp(self) -> None:
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp_dir = Path(
            tempfile.mkdtemp(prefix="job-security-", dir=str(TMP_ROOT))
        )
        self.jobs_dir = self.temp_dir / "jobs"
        self.output_root = self.temp_dir / "allowed-output"
        self.outside = self.temp_dir / "outside"
        self.outside.mkdir()
        self.output_root.mkdir()
        self.tools = self.temp_dir / "tools"
        self.tools.mkdir()
        self.sleep_script = self.tools / "sleep_job.py"
        self.sleep_script.write_text(
            """
import argparse
import os
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--duration", type=float, default=0.1)
parser.add_argument("--marker", default="done")
parser.add_argument("--output", required=True)
args = parser.parse_args()
(output := Path(args.output)).mkdir(parents=True, exist_ok=True)
(output / "worker.pid").write_text(str(os.getpid()))
time.sleep(args.duration)
(output / "marker.txt").write_text(args.marker)
""".lstrip(),
            encoding="utf-8",
        )
        self.log_script = self.tools / "log_job.py"
        self.log_script.write_text(
            """
import argparse
import sys
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--lines", type=int, default=1024)
parser.add_argument("--output", required=True)
args = parser.parse_args()
Path(args.output).mkdir(parents=True, exist_ok=True)
line = b"x" * 1023 + b"\\n"
for _ in range(args.lines):
    sys.stdout.buffer.write(line)
sys.stdout.buffer.flush()
""".lstrip(),
            encoding="utf-8",
        )
        self.env_patch = patch.dict(
            os.environ,
            {
                "DRFOLD2_OUTPUT_ROOT": str(self.output_root),
                "DRFOLD2_MAX_CONCURRENT_JOBS": "2",
                "DRFOLD2_JOB_TIMEOUT_SECONDS": "5",
                "DRFOLD2_MAX_LOG_BYTES": str(1024 * 1024),
                "DRFOLD2_MAX_LOG_RESPONSE_BYTES": str(256 * 1024),
            },
            clear=False,
        )
        self.env_patch.start()
        self.managers: list[JobManager] = []

    def tearDown(self) -> None:
        for manager in self.managers:
            for job_id in list(manager._running_jobs):
                try:
                    manager.cancel_job(job_id)
                except Exception:
                    pass
        self.env_patch.stop()
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def manager(self, **kwargs) -> JobManager:
        value = JobManager(jobs_dir=self.jobs_dir, **kwargs)
        self.managers.append(value)
        return value

    def submit(self, manager: JobManager, script: Path, args: dict, name: str):
        return manager.submit_job(
            script_path=str(script),
            args=args,
            output_dir=str(self.output_root / name),
            job_name=name,
        )

    def wait_terminal(
        self, manager: JobManager, job_ids: list[str], timeout: float = 10
    ) -> dict[str, dict]:
        deadline = time.monotonic() + timeout
        last: dict[str, dict] = {}
        while time.monotonic() < deadline:
            last = {
                job_id: manager.get_job_status(job_id) for job_id in job_ids
            }
            if all(
                item.get("status") in {"completed", "failed", "cancelled"}
                for item in last.values()
            ):
                return last
            time.sleep(0.05)
        return last

    def test_concurrency_limit_bounds_running_jobs(self):
        manager = self.manager()
        job_ids = []
        for index in range(6):
            submitted = self.submit(
                manager,
                self.sleep_script,
                {"duration": 0.4, "marker": f"m-{index}"},
                f"concurrency-{index}",
            )
            job_ids.append(submitted["job_id"])

        peak = 0
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            peak = max(peak, len(manager._running_jobs))
            if all(
                manager.get_job_status(job_id).get("status") == "completed"
                for job_id in job_ids
            ):
                break
            time.sleep(0.02)

        final = self.wait_terminal(manager, job_ids, timeout=10)
        self.assertLessEqual(peak, 2)
        self.assertGreaterEqual(peak, 1)
        self.assertTrue(
            all(item.get("status") == "completed" for item in final.values())
        )

    def test_job_timeout_terminates_a_long_process(self):
        os.environ["DRFOLD2_JOB_TIMEOUT_SECONDS"] = "0.3"
        manager = self.manager()
        submitted = self.submit(
            manager,
            self.sleep_script,
            {"duration": 2.0},
            "timeout",
        )
        final = self.wait_terminal(manager, [submitted["job_id"]], timeout=5)
        status = final[submitted["job_id"]]
        self.assertEqual(status.get("status"), "failed")
        self.assertIn("timed out", status.get("error", "").lower())

    def test_new_manager_reconciles_and_reaps_interrupted_running_job(self):
        parent_script = self.temp_dir / "crash-parent.py"
        parent_script.write_text(
            f"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, {str(ROOT / 'src')!r})
from jobs.manager import JobManager

manager = JobManager(
    jobs_dir=Path(sys.argv[1]),
    output_root=Path(sys.argv[2]),
    max_concurrent_jobs=1,
    job_timeout_seconds=60,
)
submitted = manager.submit_job(
    script_path=sys.argv[3],
    args={{"duration": 30}},
    job_name="interrupted",
)
output_dir = Path(submitted["output_dir"])
for _ in range(100):
    if (output_dir / "worker.pid").is_file():
        break
    time.sleep(0.05)
print(json.dumps(submitted), flush=True)
os._exit(0)
""".lstrip(),
            encoding="utf-8",
        )
        completed = subprocess.run(
            [
                sys.executable,
                str(parent_script),
                str(self.jobs_dir),
                str(self.output_root),
                str(self.sleep_script),
            ],
            text=True,
            capture_output=True,
            timeout=20,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        job_id = json.loads(completed.stdout)["job_id"]
        worker_pid_path = self.output_root / job_id / "worker.pid"
        worker_pid = int(worker_pid_path.read_text())
        try:
            manager = self.manager()
            status = manager.get_job_status(job_id)
            self.assertEqual(status["status"], "failed")
            self.assertIn("interrupted", status.get("error", "").lower())
            deadline = time.monotonic() + 5
            while Path(f"/proc/{worker_pid}").exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertFalse(Path(f"/proc/{worker_pid}").exists())
        finally:
            try:
                os.killpg(worker_pid, 9)
            except ProcessLookupError:
                pass

    def test_log_output_is_truncated_at_configured_limit(self):
        os.environ["DRFOLD2_MAX_LOG_BYTES"] = "4096"
        manager = self.manager()
        submitted = self.submit(
            manager,
            self.log_script,
            {"lines": 1024},
            "log-cap",
        )
        self.wait_terminal(manager, [submitted["job_id"]], timeout=10)
        log_path = self.jobs_dir / submitted["job_id"] / "job.log"
        text = log_path.read_text(encoding="utf-8", errors="replace")
        self.assertLessEqual(log_path.stat().st_size, 4096 + 128)
        self.assertIn("log truncated", text.lower())

    def test_tail_one_uses_bounded_memory_on_large_log(self):
        manager = self.manager()
        job_dir = self.jobs_dir / "abcdef12"
        job_dir.mkdir(parents=True)
        log_path = job_dir / "job.log"
        with log_path.open("wb") as handle:
            line = b"y" * 1023 + b"\n"
            for _ in range(8192):
                handle.write(line)

        tracemalloc.start()
        result = manager.get_job_log("abcdef12", tail=1)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.assertEqual(result.get("status"), "success")
        self.assertEqual(result.get("total_lines"), 8192)
        self.assertEqual(len(result.get("log_lines", [])), 1)
        self.assertLess(peak, 4 * 1024 * 1024)

    def test_tail_preserves_an_unterminated_final_line(self):
        manager = self.manager()
        job_dir = self.jobs_dir / "fedcba98"
        job_dir.mkdir(parents=True)
        (job_dir / "job.log").write_bytes(b"first\nlast-without-newline")

        result = manager.get_job_log("fedcba98", tail=1)

        self.assertEqual(result.get("status"), "success")
        self.assertEqual(result.get("total_lines"), 2)
        self.assertEqual(result.get("log_lines"), ["last-without-newline"])

    def test_invalid_tail_values_are_rejected(self):
        manager = self.manager()
        submitted = self.submit(
            manager,
            self.sleep_script,
            {"duration": 0.1},
            "tail-validation",
        )
        self.wait_terminal(manager, [submitted["job_id"]], timeout=5)
        for value in (-1, 1_000_000):
            result = manager.get_job_log(submitted["job_id"], tail=value)
            self.assertEqual(result.get("status"), "error")

    def test_symlinked_job_log_is_rejected(self):
        manager = self.manager()
        job_dir = self.jobs_dir / "aaaaaaaa"
        job_dir.mkdir(parents=True)
        secret = self.outside / "secret.log"
        secret.write_text("EXTERNAL_SECRET\n", encoding="utf-8")
        (job_dir / "job.log").symlink_to(secret)

        result = manager.get_job_log("aaaaaaaa", tail=1)

        self.assertEqual(result.get("status"), "error")
        self.assertNotIn("EXTERNAL_SECRET", json.dumps(result))

    def test_symlinked_metadata_is_rejected(self):
        manager = self.manager()
        job_dir = self.jobs_dir / "bbbbbbbb"
        job_dir.mkdir(parents=True)
        external = self.outside / "metadata.json"
        external.write_text(
            json.dumps(
                {
                    "job_id": "bbbbbbbb",
                    "job_name": "EXTERNAL_METADATA",
                    "status": "completed",
                    "output_dir": str(self.outside),
                }
            ),
            encoding="utf-8",
        )
        (job_dir / "metadata.json").symlink_to(external)

        status = manager.get_job_status("bbbbbbbb")
        listed = manager.list_jobs()

        self.assertEqual(status.get("status"), "error")
        self.assertNotIn("EXTERNAL_METADATA", json.dumps(listed))

    def test_metadata_race_does_not_expose_external_state(self):
        manager = self.manager()
        job_dir = self.jobs_dir / "cccccccc"
        job_dir.mkdir(parents=True)
        internal = self.outside / "internal.json"
        external = self.outside / "external.json"
        internal.write_text(
            json.dumps(
                {
                    "job_id": "cccccccc",
                    "job_name": "INTERNAL",
                    "status": "running",
                    "output_dir": str(self.output_root / "internal"),
                }
            ),
            encoding="utf-8",
        )
        external.write_text(
            json.dumps(
                {
                    "job_id": "cccccccc",
                    "job_name": "EXTERNAL_RACE",
                    "status": "completed",
                    "output_dir": str(self.outside),
                }
            ),
            encoding="utf-8",
        )
        target = job_dir / "metadata.json"

        def toggler():
            for index in range(60):
                temporary = job_dir / f".metadata-{index}.tmp"
                temporary.symlink_to(external if index % 2 == 0 else internal)
                os.replace(temporary, target)

        thread = threading.Thread(target=toggler)
        thread.start()
        observed = []
        while thread.is_alive():
            observed.append(json.dumps(manager.get_job_status("cccccccc")))
        thread.join()

        self.assertFalse(any("EXTERNAL_RACE" in value for value in observed))

    def test_output_symlink_cannot_escape_configured_root(self):
        manager = self.manager()
        link = self.output_root / "external-link"
        link.symlink_to(self.outside, target_is_directory=True)

        with self.assertRaises(ValueError):
            manager.submit_job(
                script_path=str(self.sleep_script),
                args={"duration": 0.1},
                output_dir=str(link),
            )
        self.assertFalse((self.outside / "marker.txt").exists())

    def test_output_path_traversal_and_absolute_escape_are_rejected(self):
        manager = self.manager()
        for output_dir in (
            str(self.output_root / ".." / "escaped"),
            str(self.outside / "absolute"),
        ):
            with self.assertRaises(ValueError):
                manager.submit_job(
                    script_path=str(self.sleep_script),
                    args={"duration": 0.1},
                    output_dir=output_dir,
                )

    def test_job_result_rejects_tampered_output_directory(self):
        manager = self.manager()
        job_dir = self.jobs_dir / "dddddddd"
        job_dir.mkdir(parents=True)
        (job_dir / "metadata.json").write_text(
            json.dumps(
                {
                    "job_id": "dddddddd",
                    "job_name": "tampered",
                    "status": "completed",
                    "result": {},
                    "output_dir": str(self.outside),
                }
            ),
            encoding="utf-8",
        )

        result = manager.get_job_result("dddddddd")

        self.assertEqual(result.get("status"), "error")
        self.assertNotIn(str(self.outside), json.dumps(result))

    def test_job_result_rejects_symlinked_output_directory(self):
        manager = self.manager()
        job_dir = self.jobs_dir / "abababab"
        link = self.output_root / "escaping-output"
        link.symlink_to(self.outside, target_is_directory=True)
        (self.outside / "leak.txt").write_text("secret\n", encoding="utf-8")
        job_dir.mkdir(parents=True)
        (job_dir / "metadata.json").write_text(
            json.dumps(
                {
                    "job_id": "abababab",
                    "job_name": "symlinked-output",
                    "status": "completed",
                    "result": {},
                    "output_dir": str(link),
                }
            ),
            encoding="utf-8",
        )

        result = manager.get_job_result("abababab")

        self.assertEqual(result.get("status"), "error")
        self.assertNotIn("leak.txt", json.dumps(result))

    def test_job_result_skips_nested_output_symlinks(self):
        manager = self.manager()
        job_dir = self.jobs_dir / "eeeeeeee"
        output = self.output_root / "nested-output"
        job_dir.mkdir(parents=True)
        output.mkdir()
        (self.outside / "leak.txt").write_text("secret\n", encoding="utf-8")
        (output / "normal.txt").write_text("ok\n", encoding="utf-8")
        (output / "external").symlink_to(self.outside, target_is_directory=True)
        (job_dir / "metadata.json").write_text(
            json.dumps(
                {
                    "job_id": "eeeeeeee",
                    "job_name": "nested-symlink",
                    "status": "completed",
                    "result": {},
                    "output_dir": str(output),
                }
            ),
            encoding="utf-8",
        )

        result = manager.get_job_result("eeeeeeee")

        self.assertEqual(result.get("status"), "success")
        self.assertIn("normal.txt", result["output_files"])
        self.assertNotIn("leak.txt", result["output_files"])


if __name__ == "__main__":
    unittest.main()
