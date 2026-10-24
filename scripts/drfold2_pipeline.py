#!/usr/bin/env python3
"""Helpers for executing the upstream DRfold2 refinement pipeline."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Iterable, Sequence


class PipelineError(RuntimeError):
    """Raised when an upstream DRfold2 pipeline stage cannot produce output."""


def run_command(
    command: Sequence[str],
    cwd: Path,
    timeout: float,
    label: str,
) -> subprocess.CompletedProcess[str]:
    """Run one upstream stage without a shell and surface its diagnostics."""
    try:
        result = subprocess.run(
            [str(part) for part in command],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise PipelineError(f"{label} timed out after {timeout} seconds") from exc
    except OSError as exc:
        raise PipelineError(f"{label} could not start: {exc}") from exc

    if result.returncode != 0:
        details = (result.stderr or result.stdout or "").strip()
        if len(details) > 2000:
            details = details[-2000:]
        raise PipelineError(
            f"{label} failed with exit code {result.returncode}"
            + (f": {details}" if details else "")
        )
    return result


def cluster_prediction_files(
    repo_path: Path,
    ret_dir: Path,
    fold_dir: Path,
    timeout: float,
) -> list[list[Path]]:
    """Cluster candidate predictions, with a deterministic single-cluster fallback."""
    ret_files = sorted(ret_dir.glob("*.ret"))
    if not ret_files:
        raise PipelineError("Model inference produced no .ret files")

    cluster_script = repo_path / "PotentialFold" / "Clust.py"
    cluster_file = fold_dir / "clu.txt"
    cluster_file.unlink(missing_ok=True)
    if cluster_script.is_file():
        try:
            run_command(
                [sys.executable, cluster_script, ret_dir, cluster_file],
                cwd=repo_path,
                timeout=timeout,
                label="ensemble clustering",
            )
        except PipelineError as exc:
            print(f"Warning: {exc}; using all candidates as one cluster")
    else:
        print("Warning: upstream clustering script is unavailable")

    clusters: list[list[Path]] = []
    if cluster_file.is_file():
        for line in cluster_file.read_text().splitlines():
            cluster = []
            for name in line.split():
                ret_file = ret_dir / f"{Path(name).stem}.ret"
                if ret_file.is_file():
                    cluster.append(ret_file)
            if cluster:
                clusters.append(cluster)
    return clusters or [ret_files]


def run_relaxation_pipeline(
    repo_path: Path,
    fasta_file: Path,
    ret_dir: Path,
    fold_dir: Path,
    relax_dir: Path,
    cluster: Iterable[Path],
    index: int,
    output_name: str,
    timeout: float,
) -> Path:
    """Run Selection, Optimization, and Arena for one candidate cluster."""
    ret_files = sorted(Path(path) for path in cluster)
    if not ret_files:
        raise PipelineError(f"Cluster {index} contains no prediction files")

    selection_script = repo_path / "PotentialFold" / "Selection.py"
    optimization_script = repo_path / "PotentialFold" / "Optimization.py"
    selection_config = repo_path / "cfg_for_selection.json"
    folding_config = repo_path / "cfg_for_folding.json"
    arena = repo_path / "Arena" / "Arena"
    for required in (
        selection_script,
        optimization_script,
        selection_config,
        folding_config,
        arena,
    ):
        if not required.is_file():
            raise PipelineError(f"Required upstream file is missing: {required}")
    if not os.access(arena, os.X_OK):
        raise PipelineError(f"Arena is not executable: {arena}")

    selection_prefix = fold_dir / f"sel_{index}"
    optimization_prefix = fold_dir / f"opt_{index}"
    final_file = relax_dir / output_name
    selection_prefix.unlink(missing_ok=True)
    for stale in fold_dir.glob(f"{optimization_prefix.name}_from_*.pdb"):
        stale.unlink()
    final_file.unlink(missing_ok=True)

    run_command(
        [
            sys.executable,
            selection_script,
            fasta_file,
            selection_config,
            selection_prefix,
            *ret_files,
        ],
        cwd=repo_path,
        timeout=timeout,
        label=f"Selection for cluster {index}",
    )
    if not selection_prefix.is_file():
        raise PipelineError(f"Selection did not create {selection_prefix}")

    run_command(
        [
            sys.executable,
            optimization_script,
            fasta_file,
            optimization_prefix,
            ret_dir,
            selection_prefix,
            folding_config,
        ],
        cwd=repo_path,
        timeout=timeout,
        label=f"Optimization for cluster {index}",
    )
    optimized_files = sorted(
        fold_dir.glob(f"{optimization_prefix.name}_from_*.pdb")
    )
    if not optimized_files:
        raise PipelineError(
            f"Optimization did not create an output for cluster {index}"
        )

    run_command(
        [arena, optimized_files[0], final_file, "7"],
        cwd=repo_path,
        timeout=timeout,
        label=f"Arena relaxation for cluster {index}",
    )
    if not final_file.is_file() or final_file.stat().st_size == 0:
        raise PipelineError(f"Arena did not create {final_file}")

    content = final_file.read_text(errors="replace")
    if "MOCK" in content.upper():
        final_file.unlink(missing_ok=True)
        raise PipelineError(f"Arena output is synthetic: {final_file}")
    if not any(
        line.startswith(("ATOM  ", "HETATM")) for line in content.splitlines()
    ):
        final_file.unlink(missing_ok=True)
        raise PipelineError(f"Arena output has no coordinate records: {final_file}")
    return final_file
