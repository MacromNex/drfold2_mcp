"""Job management for long-running tasks."""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import threading
import uuid
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from loguru import logger


class JobStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


JOB_ID_PATTERN = re.compile(r"^[0-9a-f]{8}$")
NEGATIVE_BOOLEAN_FLAGS = {"include_refinement", "include_ensemble"}


class JobManager:
    """Manage persistent job metadata and isolated child processes."""

    def __init__(self, jobs_dir: Path | None = None):
        default_jobs = Path(__file__).parent.parent.parent / "jobs"
        self.jobs_dir = Path(
            jobs_dir
            or os.environ.get("DRFOLD2_JOBS_DIR")
            or default_jobs
        ).resolve()
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._running_jobs: Dict[str, subprocess.Popen] = {}
        self._cancelled: set[str] = set()
        self._lock = threading.Lock()

    def _validate_job_id(self, job_id: str) -> None:
        if not isinstance(job_id, str) or not JOB_ID_PATTERN.fullmatch(job_id):
            raise ValueError("Invalid job_id")
        candidate = (self.jobs_dir / job_id).resolve()
        if candidate.parent != self.jobs_dir:
            raise ValueError("job_id escapes the jobs root")

    def _job_dir(self, job_id: str) -> Path:
        self._validate_job_id(job_id)
        return self.jobs_dir / job_id

    def _build_command(self, script_path: Path, args: Dict[str, Any]) -> List[str]:
        command = [sys.executable, str(script_path)]
        for key, value in args.items():
            if value is None:
                continue
            flag = f"--{key.replace('_', '-')}"
            if isinstance(value, bool):
                if value:
                    command.append(flag)
                elif key in NEGATIVE_BOOLEAN_FLAGS:
                    command.append(f"--no-{key.replace('_', '-')}")
            elif isinstance(value, (list, tuple)):
                if value:
                    command.append(flag)
                    command.extend(str(item) for item in value)
            else:
                command.extend([flag, str(value)])
        return command

    def submit_job(
        self,
        script_path: str,
        args: Dict[str, Any],
        job_name: str | None = None,
        output_dir: str | Path | None = None,
    ) -> Dict[str, Any]:
        """Submit a job and start it in one background thread."""
        script_path = Path(script_path).resolve()
        if not script_path.is_file():
            raise FileNotFoundError(f"Job script not found: {script_path}")

        job_id = uuid.uuid4().hex[:8]
        job_dir = self.jobs_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        output_path = (
            Path(output_dir).resolve()
            if output_dir is not None
            else job_dir / "output"
        )
        output_path.mkdir(parents=True, exist_ok=True)
        command_args = dict(args)
        command_args["output"] = str(output_path)

        metadata = {
            "job_id": job_id,
            "job_name": job_name or f"job_{job_id}",
            "script": str(script_path),
            "args": command_args,
            "output_dir": str(output_path),
            "status": JobStatus.PENDING.value,
            "submitted_at": datetime.now().isoformat(),
            "started_at": None,
            "completed_at": None,
            "error": None,
        }
        self._save_metadata(job_id, metadata)
        self._start_job(job_id, script_path, command_args, job_dir)

        return {
            "status": "submitted",
            "job_id": job_id,
            "output_dir": str(output_path),
            "message": f"Job submitted. Use get_job_status('{job_id}') to check progress.",
        }

    def _start_job(
        self,
        job_id: str,
        script_path: Path,
        args: Dict[str, Any],
        job_dir: Path,
    ) -> None:
        def run_job() -> None:
            with self._lock:
                if job_id in self._cancelled:
                    metadata = self._load_metadata(job_id)
                    if metadata:
                        metadata["status"] = JobStatus.CANCELLED.value
                        metadata["completed_at"] = datetime.now().isoformat()
                        self._save_metadata(job_id, metadata)
                    return
                metadata = self._load_metadata(job_id)
                if not metadata:
                    return
                metadata["status"] = JobStatus.RUNNING.value
                metadata["started_at"] = datetime.now().isoformat()
                self._save_metadata(job_id, metadata)

            process = None
            try:
                command = self._build_command(script_path, args)
                log_file = job_dir / "job.log"
                with log_file.open("w", encoding="utf-8") as log:
                    process = subprocess.Popen(
                        command,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        cwd=str(script_path.parent.parent),
                        start_new_session=True,
                    )
                    with self._lock:
                        self._running_jobs[job_id] = process
                    process.wait()

                with self._lock:
                    cancelled = job_id in self._cancelled
                metadata = self._load_metadata(job_id)
                if metadata is None:
                    return
                if cancelled or metadata.get("status") == JobStatus.CANCELLED.value:
                    metadata["status"] = JobStatus.CANCELLED.value
                    metadata["error"] = None
                elif process.returncode == 0:
                    metadata["status"] = JobStatus.COMPLETED.value
                    metadata["result"] = self._load_job_summary(metadata)
                else:
                    metadata["status"] = JobStatus.FAILED.value
                    metadata["error"] = f"Process exited with code {process.returncode}"
                self._save_metadata(job_id, metadata)
            except Exception as exc:
                metadata = self._load_metadata(job_id) or {}
                if metadata.get("status") != JobStatus.CANCELLED.value:
                    metadata["status"] = JobStatus.FAILED.value
                    metadata["error"] = str(exc)
                    self._save_metadata(job_id, metadata)
                logger.error(f"Job {job_id} failed: {exc}")
            finally:
                with self._lock:
                    self._running_jobs.pop(job_id, None)
                    self._cancelled.discard(job_id)
                metadata = self._load_metadata(job_id)
                if metadata:
                    metadata["completed_at"] = (
                        metadata.get("completed_at")
                        or datetime.now().isoformat()
                    )
                    self._save_metadata(job_id, metadata)

        thread = threading.Thread(target=run_job, daemon=True)
        thread.start()

    def _load_job_summary(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        output_dir = Path(metadata.get("output_dir", ""))
        for name in ("summary.json", "output.json"):
            path = output_dir / name
            if path.is_file():
                try:
                    value = json.loads(path.read_text())
                    return value if isinstance(value, dict) else {"value": value}
                except (OSError, json.JSONDecodeError):
                    return {"error": f"Could not parse {path}"}
        return {}

    def get_job_status(self, job_id: str) -> Dict[str, Any]:
        try:
            metadata = self._load_metadata(job_id)
        except ValueError as exc:
            return {"status": "error", "error": str(exc)}
        if not metadata:
            return {"status": "error", "error": f"Job {job_id} not found"}

        result = {
            "job_id": job_id,
            "job_name": metadata.get("job_name"),
            "status": metadata["status"],
            "submitted_at": metadata.get("submitted_at"),
            "started_at": metadata.get("started_at"),
            "completed_at": metadata.get("completed_at"),
            "output_dir": metadata.get("output_dir"),
        }
        if metadata.get("error"):
            result["error"] = metadata["error"]
        return result

    def get_job_result(self, job_id: str) -> Dict[str, Any]:
        try:
            metadata = self._load_metadata(job_id)
        except ValueError as exc:
            return {"status": "error", "error": str(exc)}
        if not metadata:
            return {"status": "error", "error": f"Job {job_id} not found"}
        if metadata["status"] != JobStatus.COMPLETED.value:
            return {
                "status": "error",
                "error": f"Job not completed. Current status: {metadata['status']}",
            }

        job_dir = self.jobs_dir / job_id
        output_dir = Path(metadata.get("output_dir", job_dir / "output"))
        output_files = {}
        if output_dir.exists():
            for file_path in sorted(output_dir.rglob("*")):
                if file_path.is_file():
                    output_files[str(file_path.relative_to(output_dir))] = str(file_path)

        return {
            "status": "success",
            "result": metadata.get("result", {}),
            "output_files": output_files,
            "job_directory": str(job_dir),
            "output_directory": str(output_dir),
        }

    def get_job_log(self, job_id: str, tail: int = 50) -> Dict[str, Any]:
        try:
            job_dir = self._job_dir(job_id)
        except ValueError as exc:
            return {"status": "error", "error": str(exc)}
        log_file = job_dir / "job.log"
        if not log_file.exists():
            return {"status": "error", "error": f"Log not found for job {job_id}"}

        with log_file.open("r", encoding="utf-8", errors="replace") as handle:
            all_lines = handle.readlines()
        lines = all_lines[-tail:] if tail > 0 else all_lines
        return {
            "status": "success",
            "job_id": job_id,
            "log_lines": lines,
            "total_lines": len(all_lines),
        }

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        try:
            metadata = self._load_metadata(job_id)
        except ValueError as exc:
            return {"status": "error", "error": str(exc)}
        if not metadata:
            return {"status": "error", "error": f"Job {job_id} not found"}
        if metadata["status"] not in {
            JobStatus.PENDING.value,
            JobStatus.RUNNING.value,
        }:
            return {"status": "error", "error": f"Job {job_id} not running"}

        with self._lock:
            process = self._running_jobs.get(job_id)
            self._cancelled.add(job_id)
            metadata["status"] = JobStatus.CANCELLED.value
            metadata["completed_at"] = datetime.now().isoformat()
            metadata["error"] = None
            self._save_metadata(job_id, metadata)

        if process is not None:
            try:
                os.killpg(os.getpgid(process.pid), signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(process.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    process.kill()
                process.wait(timeout=5)
        return {"status": "success", "message": f"Job {job_id} cancelled"}

    def list_jobs(self, status: Optional[str] = None) -> Dict[str, Any]:
        jobs = []
        for job_dir in self.jobs_dir.iterdir():
            if not job_dir.is_dir() or not JOB_ID_PATTERN.fullmatch(job_dir.name):
                continue
            try:
                metadata = self._load_metadata(job_dir.name)
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            if metadata and (status is None or metadata["status"] == status):
                jobs.append(
                    {
                        "job_id": metadata["job_id"],
                        "job_name": metadata.get("job_name"),
                        "status": metadata["status"],
                        "submitted_at": metadata.get("submitted_at"),
                        "output_dir": metadata.get("output_dir"),
                    }
                )
        jobs.sort(key=lambda item: item.get("submitted_at", ""), reverse=True)
        return {"status": "success", "jobs": jobs, "total": len(jobs)}

    def _save_metadata(self, job_id: str, metadata: Dict[str, Any]) -> None:
        job_dir = self._job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        meta_file = job_dir / "metadata.json"
        temporary = job_dir / "metadata.json.tmp"
        temporary.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        temporary.replace(meta_file)

    def _load_metadata(self, job_id: str) -> Optional[Dict[str, Any]]:
        self._validate_job_id(job_id)
        meta_file = self.jobs_dir / job_id / "metadata.json"
        if not meta_file.exists():
            return None
        try:
            value = json.loads(meta_file.read_text())
        except json.JSONDecodeError:
            return None
        return value if isinstance(value, dict) else None


# Global job manager instance
job_manager = JobManager()
