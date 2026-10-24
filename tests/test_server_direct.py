#!/usr/bin/env python3
"""Compatibility entrypoint for direct MCP contract tests."""

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.contract_runner import main


if __name__ == "__main__":
    raise SystemExit(
        main(["tests.test_job_contract", "tests.test_server_contract"])
    )
