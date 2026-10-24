#!/usr/bin/env python3
"""Run basic RNA prediction for every input file and summarize the batch."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from basic_prediction import run_basic_prediction


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", nargs="+", required=True, help="FASTA inputs")
    parser.add_argument("--output", required=True, help="Batch output directory")
    parser.add_argument(
        "--model",
        choices=["cfg_95", "cfg_96", "cfg_97", "cfg_99"],
        default="cfg_95",
    )
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--use-mock", action="store_true")
    args = parser.parse_args()

    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    results = []

    for index, input_value in enumerate(args.inputs, 1):
        input_path = Path(input_value).resolve()
        item_dir = output_dir / f"item_{index:02d}_{input_path.stem}"
        output_file = item_dir / f"{input_path.stem}.pdb"
        item = {"index": index, "input": str(input_path)}
        try:
            result = run_basic_prediction(
                input_file=input_path,
                output_file=output_file,
                config={
                    "model_config": args.model,
                    "device": args.device,
                    "use_mock": args.use_mock,
                    "timeout": 1800,
                },
            )
            item.update(
                {
                    "success": bool(result.get("success")),
                    "output_file": result.get("output_file"),
                    "prediction_method": result.get("result", {}).get(
                        "prediction_method"
                    ),
                }
            )
            if not result.get("success"):
                item["error"] = result.get("result", {}).get(
                    "error", "basic prediction failed"
                )
        except Exception as exc:
            item.update({"success": False, "error": str(exc)})
        results.append(item)

    successful = sum(1 for item in results if item.get("success"))
    summary = {
        "status": "success" if successful == len(results) else "error",
        "model_config": args.model,
        "use_mock": args.use_mock,
        "total": len(results),
        "successful": successful,
        "failed": len(results) - successful,
        "results": results,
    }
    summary_path = output_dir / "batch-summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary["status"] == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
