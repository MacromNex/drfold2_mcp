#!/usr/bin/env python3
"""Orchestrate basic prediction plus optional ensemble/refinement and inference."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from basic_prediction import run_basic_prediction
from ensemble_prediction import run_ensemble_prediction
from model_inference import run_model_inference
from structure_refinement import run_structure_refinement


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Input FASTA")
    parser.add_argument("--output", required=True, help="Analysis output directory")
    parser.add_argument(
        "--model",
        choices=["cfg_95", "cfg_96", "cfg_97", "cfg_99"],
        default="cfg_95",
    )
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--use-mock", action="store_true")
    parser.add_argument(
        "--include-refinement",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--include-ensemble",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    stages: dict[str, dict] = {}

    basic_dir = output_dir / "basic"
    basic_file = basic_dir / f"{input_path.stem}.pdb"
    try:
        basic = run_basic_prediction(
            input_file=input_path,
            output_file=basic_file,
            config={
                "model_config": args.model,
                "device": args.device,
                "use_mock": args.use_mock,
                "timeout": 1800,
            },
        )
        stages["basic"] = {
            "status": "success" if basic.get("success") else "error",
            "output_file": basic.get("output_file"),
            "error": None if basic.get("success") else "basic prediction failed",
        }
    except Exception as exc:
        stages["basic"] = {"status": "error", "output_file": None, "error": str(exc)}

    basic_ok = stages["basic"]["status"] == "success"

    if args.include_ensemble:
        try:
            ensemble = run_ensemble_prediction(
                input_file=input_path,
                output_dir=output_dir / "ensemble",
                config={
                    "model_configs": [args.model],
                    "max_models": 1,
                    "device": args.device,
                    "use_mock": args.use_mock,
                    "timeout": 1800,
                },
            )
            stages["ensemble"] = {
                "status": "success" if ensemble.get("success") else "error",
                "output_dir": ensemble.get("output_dir"),
                "error": None
                if ensemble.get("success")
                else "ensemble prediction failed",
            }
        except Exception as exc:
            stages["ensemble"] = {
                "status": "error",
                "output_dir": None,
                "error": str(exc),
            }
    else:
        stages["ensemble"] = {"status": "skipped", "reason": "disabled"}

    if args.include_refinement:
        if not basic_ok:
            stages["refinement"] = {
                "status": "skipped",
                "reason": "basic prediction failed",
            }
        else:
            try:
                refined_file = output_dir / "refinement" / "refined.pdb"
                refinement = run_structure_refinement(
                    input_file=basic_file,
                    output_file=refined_file,
                    config={
                        "steps": args.steps,
                        "use_mock": args.use_mock,
                    },
                )
                stages["refinement"] = {
                    "status": "success"
                    if refinement.get("success")
                    else "error",
                    "output_file": refinement.get("output_file"),
                    "error": None
                    if refinement.get("success")
                    else "structure refinement failed",
                }
            except Exception as exc:
                stages["refinement"] = {
                    "status": "error",
                    "output_file": None,
                    "error": str(exc),
                }
    else:
        stages["refinement"] = {"status": "skipped", "reason": "disabled"}

    try:
        inference = run_model_inference(
            input_file=input_path,
            output_dir=output_dir / "inference",
            config={
                "model_config": args.model,
                "use_mock": args.use_mock,
                "analyze_output": True,
            },
        )
        stages["inference"] = {
            "status": "success" if inference.get("success") else "error",
            "output_dir": inference.get("output_dir"),
            "error": None if inference.get("success") else "model inference failed",
        }
    except Exception as exc:
        stages["inference"] = {
            "status": "error",
            "output_dir": None,
            "error": str(exc),
        }

    requested = [
        stage
        for stage, value in stages.items()
        if value.get("status") != "skipped"
    ]
    all_ok = all(stages[stage].get("status") == "success" for stage in requested)
    summary = {
        "status": "success" if all_ok else "error",
        "input": str(input_path),
        "output_dir": str(output_dir),
        "model_config": args.model,
        "use_mock": args.use_mock,
        "include_refinement": args.include_refinement,
        "include_ensemble": args.include_ensemble,
        "stages": stages,
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
