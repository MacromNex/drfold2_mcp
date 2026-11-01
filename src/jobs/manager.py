"""Job management for long-running tasks."""

from __future__ import annotations

import json
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import deque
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
DEFAULT_MAX_CONCURRENT_JOBS = 8
DEFAULT_JOB_TIMEOUT_SECONDS = 3600
DEFAULT_MAX_LOG_BYTES = 8 * 1024 * 1024
DEFAULT_MAX_LOG_RESPONSE_BYTES = 1024 * 1024
DEFAULT_MAX_LOG_LINE_BYTES = 64 * 1024
DEFAULT_MAX_TAIL_LINES = 10000
METADATA_MAX_BYTES = 1024 * 1024


def _process_start_time(pid: int) -> str | None:
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()
    except (FileNotFoundError, IndexError, OSError, ProcessLookupError):
        return None
    return fields[19] if len(fields) > 19 else None


def _positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a positive integer")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a positive integer") from exc
    if parsed <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return parsed


def _positive_number(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a positive number")
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a positive number") from exc
    if parsed <= 0:
        raise ValueError(f"{name} must be a positive number")
    return parsed


class JobManager:
    """Manage persistent job metadata and isolated child processes."""

    def __init__(
        self,
        jobs_dir: Path | None = None,
        *,
        output_root: Path | None = None,
        max_concurrent_jobs: int | None = None,
        job_timeout_seconds: int | float | None = None,
        max_log_bytes: int | None = None,
        max_log_response_bytes: int | None = None,
        max_log_line_bytes: int | None = None,
        max_tail_lines: int | None = None,
    ):
        default_jobs = Path(__file__).parent.parent.parent / "jobs"
        self.jobs_dir = Path(
            jobs_dir
            or os.environ.get("DRFOLD2_JOBS_DIR")
            or default_jobs
        ).resolve()
        self.jobs_dir.mkdir(parents=True, exist_ok=True, mode=0o700)

        configured_output = (
            output_root
            or os.environ.get("DRFOLD2_OUTPUT_ROOT")
            or self.jobs_dir.parent / "outputs"
        )
        self.output_root = Path(configured_output).resolve()
        self.output_root.mkdir(parents=True, exist_ok=True, mode=0o700)

        self.max_concurrent_jobs = _positive_int(
            max_concurrent_jobs
            if max_concurrent_jobs is not None
            else os.environ.get(
                "DRFOLD2_MAX_CONCURRENT_JOBS", DEFAULT_MAX_CONCURRENT_JOBS
            ),
            "max_concurrent_jobs",
        )
        timeout_value = (
            job_timeout_seconds
            if job_timeout_seconds is not None
            else os.environ.get(
                "DRFOLD2_JOB_TIMEOUT_SECONDS", DEFAULT_JOB_TIMEOUT_SECONDS
            )
        )
        self.job_timeout_seconds = _positive_number(
            timeout_value, "job_timeout_seconds"
        )
        self.max_log_bytes = _positive_int(
            max_log_bytes
            if max_log_bytes is not None
            else os.environ.get("DRFOLD2_MAX_LOG_BYTES", DEFAULT_MAX_LOG_BYTES),
            "max_log_bytes",
        )
        self.max_log_response_bytes = _positive_int(
            max_log_response_bytes
            if max_log_response_bytes is not None
            else os.environ.get(
                "DRFOLD2_MAX_LOG_RESPONSE_BYTES",
                DEFAULT_MAX_LOG_RESPONSE_BYTES,
            ),
            "max_log_response_bytes",
        )
        self.max_log_line_bytes = _positive_int(
            max_log_line_bytes
            if max_log_line_bytes is not None
            else os.environ.get(
                "DRFOLD2_MAX_LOG_LINE_BYTES", DEFAULT_MAX_LOG_LINE_BYTES
            ),
            "max_log_line_bytes",
        )
        self.max_tail_lines = _positive_int(
            max_tail_lines
            if max_tail_lines is not None
            else os.environ.get(
                "DRFOLD2_MAX_TAIL_LINES", DEFAULT_MAX_TAIL_LINES
            ),
            "max_tail_lines",
        )

        self._running_jobs: Dict[str, subprocess.Popen] = {}
        self._cancelled: set[str] = set()
        self._lock = threading.Lock()
        self._job_slots = threading.BoundedSemaphore(self.max_concurrent_jobs)
        self._manager_pid = os.getpid()
        self._manager_start_time = _process_start_time(self._manager_pid)
        self._reconcile_interrupted_jobs()

    def _reconcile_interrupted_jobs(self) -> None:
        for job_dir in self.jobs_dir.iterdir():
            if not JOB_ID_PATTERN.fullmatch(job_dir.name):
                continue
            try:
                metadata = self._load_metadata(job_dir.name)
            except (OSError, ValueError):
                continue
            if not metadata or metadata.get("status") not in {
                JobStatus.PENDING.value,
                JobStatus.RUNNING.value,
            }:
                continue
            same_manager = (
                metadata.get("manager_pid") == self._manager_pid
                and metadata.get("manager_start_time")
                == self._manager_start_time
            )
            if same_manager:
                continue

            worker_pid = metadata.get("worker_pid")
            worker_pgid = metadata.get("worker_pgid")
            worker_start = metadata.get("worker_start_time")
            if (
                isinstance(worker_pid, int)
                and isinstance(worker_pgid, int)
                and worker_start
                and _process_start_time(worker_pid) == worker_start
            ):
                self._terminate_detached_group(worker_pgid)

            metadata["status"] = JobStatus.FAILED.value
            metadata["error"] = (
                "Job interrupted: manager restarted before completion"
            )
            metadata["completed_at"] = datetime.now().isoformat()
            self._save_metadata(job_dir.name, metadata)

    @staticmethod
    def _terminate_detached_group(pgid: int) -> None:
        try:
            os.killpg(pgid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            return
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                os.killpg(pgid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.05)
        try:
            os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            return

    def _validate_job_id(self, job_id: str) -> None:
        if not isinstance(job_id, str) or not JOB_ID_PATTERN.fullmatch(job_id):
            raise ValueError("Invalid job_id")

    def _create_job_dir(self) -> tuple[str, Path]:
        for _ in range(10):
            job_id = uuid.uuid4().hex[:8]
            job_dir = self.jobs_dir / job_id
            try:
                os.mkdir(job_dir, mode=0o700)
            except FileExistsError:
                continue
            return job_id, job_dir
        raise RuntimeError("Could not allocate a unique job directory")

    def _existing_job_dir(self, job_id: str) -> Path | None:
        self._validate_job_id(job_id)
        candidate = self.jobs_dir / job_id
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("job directory must not be a symlink")
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("job path is not a directory")
        resolved = candidate.resolve(strict=True)
        if resolved.parent != self.jobs_dir:
            raise ValueError("job_id escapes the jobs root")
        return candidate

    def _job_dir(self, job_id: str) -> Path:
        job_dir = self._existing_job_dir(job_id)
        if job_dir is None:
            raise ValueError(f"Job {job_id} not found")
        return job_dir

    def _resolve_output_dir(
        self,
        output_dir: str | Path | None,
        job_id: str,
        *,
        create: bool,
    ) -> Path:
        raw = (
            self.output_root / job_id
            if output_dir is None
            else Path(output_dir)
        )
        if not raw.is_absolute():
            raw = self.output_root / raw
        candidate = raw.resolve(strict=False)
        if not candidate.is_relative_to(self.output_root):
            raise ValueError("output_dir escapes the configured output root")
        if create:
            candidate.mkdir(parents=True, exist_ok=True, mode=0o700)
            resolved = candidate.resolve(strict=True)
            if not resolved.is_relative_to(self.output_root):
                raise ValueError(
                    "output_dir escapes the configured output root"
                )
            return resolved
        return candidate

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

    @staticmethod
    def _open_regular_file(path: Path, flags: int) -> int:
        descriptor = os.open(path, flags | os.O_CLOEXEC | os.O_NOFOLLOW)
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            os.close(descriptor)
            raise ValueError("file must be a regular file")
        return descriptor

    def _read_regular_text(self, path: Path, max_bytes: int) -> str:
        descriptor = self._open_regular_file(path, os.O_RDONLY)
        try:
            info = os.fstat(descriptor)
            if info.st_size > max_bytes:
                raise ValueError(f"{path.name} exceeds size limit")
            with os.fdopen(
                descriptor, "r", encoding="utf-8", errors="replace"
            ) as handle:
                descriptor = -1
                return handle.read()
        finally:
            if descriptor >= 0:
                os.close(descriptor)

    @staticmethod
    def _terminate_process(process: subprocess.Popen) -> None:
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

    def _pump_output(self, stream, log_descriptor: int) -> None:
        written = 0
        truncated = False
        with os.fdopen(log_descriptor, "wb", buffering=0) as log:
            while True:
                chunk = stream.read(64 * 1024)
                if not chunk:
                    break
                remaining = self.max_log_bytes - written
                if remaining > 0:
                    accepted = chunk[:remaining]
                    log.write(accepted)
                    written += len(accepted)
                if len(chunk) > max(remaining, 0):
                    truncated = True
            if truncated:
                log.write(b"\n[log truncated at configured limit]\n")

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

        job_id, job_dir = self._create_job_dir()
        try:
            output_path = self._resolve_output_dir(
                output_dir, job_id, create=True
            )
        except Exception:
            try:
                job_dir.rmdir()
            except OSError:
                pass
            raise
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
            "manager_pid": self._manager_pid,
            "manager_start_time": self._manager_start_time,
            "worker_pid": None,
            "worker_pgid": None,
            "worker_start_time": None,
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
            process = None
            log_descriptor = -1
            pump = None
            timed_out = False
            try:
                with self._job_slots:
                    with self._lock:
                        if job_id in self._cancelled:
                            metadata = self._load_metadata(job_id)
                            if metadata:
                                metadata["status"] = JobStatus.CANCELLED.value
                                metadata["completed_at"] = (
                                    datetime.now().isoformat()
                                )
                                self._save_metadata(job_id, metadata)
                            return
                        metadata = self._load_metadata(job_id)
                        if not metadata:
                            return
                        metadata["status"] = JobStatus.RUNNING.value
                        metadata["started_at"] = datetime.now().isoformat()
                        self._save_metadata(job_id, metadata)

                        command = self._build_command(script_path, args)
                        log_descriptor = self._open_regular_file(
                            job_dir / "job.log",
                            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                        )
                        process = subprocess.Popen(
                            command,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            cwd=str(script_path.parent.parent),
                            start_new_session=True,
                        )
                        self._running_jobs[job_id] = process
                        metadata["worker_pid"] = process.pid
                        metadata["worker_pgid"] = os.getpgid(process.pid)
                        metadata["worker_start_time"] = _process_start_time(
                            process.pid
                        )
                        self._save_metadata(job_id, metadata)

                    pump = threading.Thread(
                        target=self._pump_output,
                        args=(process.stdout, log_descriptor),
                        daemon=True,
                    )
                    pump.start()
                    log_descriptor = -1
                    try:
                        process.wait(timeout=self.job_timeout_seconds)
                    except subprocess.TimeoutExpired:
                        timed_out = True
                        self._terminate_process(process)
                    if pump is not None:
                        pump.join(timeout=5)
                    if process.stdout is not None:
                        process.stdout.close()
                    with self._lock:
                        self._running_jobs.pop(job_id, None)

                with self._lock:
                    cancelled = job_id in self._cancelled
                metadata = self._load_metadata(job_id)
                if metadata is None:
                    return
                if cancelled or metadata.get("status") == JobStatus.CANCELLED.value:
                    metadata["status"] = JobStatus.CANCELLED.value
                    metadata["error"] = None
                elif timed_out:
                    metadata["status"] = JobStatus.FAILED.value
                    metadata["error"] = "Job timed out"
                elif process.returncode == 0:
                    metadata["status"] = JobStatus.COMPLETED.value
                    metadata["result"] = self._load_job_summary(
                        job_id, metadata
                    )
                else:
                    metadata["status"] = JobStatus.FAILED.value
                    metadata["error"] = (
                        f"Process exited with code {process.returncode}"
                    )
                self._save_metadata(job_id, metadata)
            except Exception as exc:
                metadata = self._load_metadata(job_id) or {}
                if metadata.get("status") != JobStatus.CANCELLED.value:
                    metadata["status"] = JobStatus.FAILED.value
                    metadata["error"] = str(exc)
                    self._save_metadata(job_id, metadata)
                logger.error(f"Job {job_id} failed: {exc}")
            finally:
                if log_descriptor >= 0:
                    os.close(log_descriptor)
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

    def _load_job_summary(
        self,
        job_id: str,
        metadata: Dict[str, Any],
    ) -> Dict[str, Any]:
        try:
            output_dir = self._resolve_output_dir(
                metadata.get("output_dir"),
                job_id,
                create=False,
            )
        except (OSError, ValueError) as exc:
            return {"error": str(exc)}
        for name in ("summary.json", "output.json"):
            path = output_dir / name
            try:
                value = json.loads(
                    self._read_regular_text(path, METADATA_MAX_BYTES)
                )
                return value if isinstance(value, dict) else {"value": value}
            except FileNotFoundError:
                continue
            except (OSError, ValueError, json.JSONDecodeError):
                return {"error": f"Could not parse {path}"}
        return {}

    def get_job_status(self, job_id: str) -> Dict[str, Any]:
        try:
            metadata = self._load_metadata(job_id)
        except (OSError, ValueError) as exc:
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
        except (OSError, ValueError) as exc:
            return {"status": "error", "error": str(exc)}
        if not metadata:
            return {"status": "error", "error": f"Job {job_id} not found"}
        if metadata["status"] != JobStatus.COMPLETED.value:
            return {
                "status": "error",
                "error": f"Job not completed. Current status: {metadata['status']}",
            }

        try:
            job_dir = self._job_dir(job_id)
            output_dir = self._resolve_output_dir(
                metadata.get("output_dir"),
                job_id,
                create=False,
            )
        except (OSError, ValueError) as exc:
            return {"status": "error", "error": str(exc)}

        output_files = {}
        if output_dir.exists():
            for base, dirs, files in os.walk(output_dir, followlinks=False):
                base_path = Path(base)
                dirs[:] = [
                    name
                    for name in dirs
                    if not (base_path / name).is_symlink()
                ]
                for name in files:
                    file_path = base_path / name
                    try:
                        info = file_path.lstat()
                    except OSError:
                        continue
                    if stat.S_ISREG(info.st_mode):
                        output_files[
                            str(file_path.relative_to(output_dir))
                        ] = str(file_path)

        return {
            "status": "success",
            "result": metadata.get("result", {}),
            "output_files": output_files,
            "job_directory": str(job_dir),
            "output_directory": str(output_dir),
        }

    def _tail_lines(self, path: Path, tail: int) -> tuple[List[str], int]:
        descriptor = self._open_regular_file(path, os.O_RDONLY)
        limit = self.max_tail_lines if tail == 0 else min(
            tail, self.max_tail_lines
        )
        lines: deque[bytes] = deque()
        stored_bytes = 0
        total_lines = 0
        with os.fdopen(descriptor, "rb") as handle:
            while True:
                raw_line = handle.readline(self.max_log_line_bytes + 1)
                if not raw_line:
                    break
                total_lines += 1
                if len(raw_line) > self.max_log_line_bytes:
                    while True:
                        remainder = handle.readline(
                            self.max_log_line_bytes + 1
                        )
                        if not remainder or remainder.endswith(b"\n"):
                            break
                    raw_line = (
                        raw_line[: self.max_log_line_bytes] + b"...\n"
                    )
                lines.append(raw_line)
                stored_bytes += len(raw_line)
                while (
                    len(lines) > limit
                    or stored_bytes > self.max_log_response_bytes
                ):
                    stored_bytes -= len(lines.popleft())

        decoded = [
            line.decode("utf-8", errors="replace")
            for line in lines
        ]
        return decoded, total_lines

    def get_job_log(self, job_id: str, tail: int = 50) -> Dict[str, Any]:
        if (
            isinstance(tail, bool)
            or not isinstance(tail, int)
            or tail < 0
            or tail > self.max_tail_lines
        ):
            return {
                "status": "error",
                "error": (
                    f"tail must be an integer between 0 and {self.max_tail_lines}"
                ),
            }
        try:
            job_dir = self._job_dir(job_id)
            lines, total_lines = self._tail_lines(
                job_dir / "job.log", tail
            )
        except (OSError, ValueError) as exc:
            return {"status": "error", "error": str(exc)}
        return {
            "status": "success",
            "job_id": job_id,
            "log_lines": lines,
            "total_lines": total_lines,
        }

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        try:
            metadata = self._load_metadata(job_id)
        except (OSError, ValueError) as exc:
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
            self._terminate_process(process)
        return {"status": "success", "message": f"Job {job_id} cancelled"}

    def list_jobs(self, status: Optional[str] = None) -> Dict[str, Any]:
        jobs = []
        for job_dir in self.jobs_dir.iterdir():
            if not JOB_ID_PATTERN.fullmatch(job_dir.name):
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
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".metadata-",
            suffix=".tmp",
            dir=job_dir,
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(metadata, indent=2))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, job_dir / "metadata.json")
        finally:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass

    def _load_metadata(self, job_id: str) -> Optional[Dict[str, Any]]:
        job_dir = self._existing_job_dir(job_id)
        if job_dir is None:
            return None
        meta_file = job_dir / "metadata.json"
        try:
            text = self._read_regular_text(meta_file, METADATA_MAX_BYTES)
        except FileNotFoundError:
            return None
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            return None
        return value if isinstance(value, dict) else None


# Global job manager instance
job_manager = JobManager()
