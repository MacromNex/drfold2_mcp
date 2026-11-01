"""Validation helpers for DRfold2 model and Arena artifacts."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Iterable


MODEL_CONFIGS = ("cfg_95", "cfg_96", "cfg_97", "cfg_99")
MODEL_FILE_NAMES = tuple(f"model_{index}" for index in range(20))


def _nonempty_file(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def missing_model_artifacts(
    repo_path: Path,
    model_configs: Iterable[str],
    *,
    include_rclm: bool = True,
) -> list[str]:
    """Return required model paths that are missing or empty."""
    repo_path = Path(repo_path)
    missing = []
    for config in model_configs:
        model_dir = repo_path / "model_hub" / config
        missing.extend(
            str(model_dir / name)
            for name in MODEL_FILE_NAMES
            if not _nonempty_file(model_dir / name)
        )
    if include_rclm:
        rclm_file = repo_path / "model_hub" / "RCLM" / "epoch_67000"
        if not _nonempty_file(rclm_file):
            missing.append(str(rclm_file))
    return missing


def model_config_complete(repo_path: Path, model_config: str) -> bool:
    return not missing_model_artifacts(repo_path, (model_config,))


def model_installation_complete(
    repo_path: Path,
    model_configs: Iterable[str] = MODEL_CONFIGS,
) -> bool:
    return not missing_model_artifacts(repo_path, model_configs)


def arena_is_executable(repo_path: Path) -> bool:
    arena = Path(repo_path) / "Arena" / "Arena"
    return arena.is_file() and os.access(arena, os.X_OK)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    missing = missing_model_artifacts(Path(args.repo), MODEL_CONFIGS)
    payload = {
        "repo": str(Path(args.repo).resolve()),
        "complete": not missing,
        "missing": missing,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    elif not args.quiet:
        print(
            "Model installation complete."
            if payload["complete"]
            else f"Model installation incomplete: {len(missing)} files missing."
        )
    return 0 if payload["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
