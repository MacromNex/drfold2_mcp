#!/usr/bin/env python3
"""Shared unittest runner for legacy test entrypoints."""

from __future__ import annotations

import os
import sys
import unittest
from typing import Iterable


DEFAULT_MODULES = (
    "tests.test_basic_prediction_contract",
    "tests.test_documentation_contract",
    "tests.test_ensemble_contract",
    "tests.test_example_security",
    "tests.test_job_contract",
    "tests.test_job_security_contract",
    "tests.test_model_inference_safety",
    "tests.test_model_validation_contract",
    "tests.test_path_hygiene_contract",
    "tests.test_refinement_contract",
    "tests.test_server_contract",
    "tests.test_setup_docs_contract",
)


def main(modules: Iterable[str] | None = None) -> int:
    selected = os.environ.get("DRFOLD2_CONTRACT_MODULES")
    names = (
        [name for name in selected.split(",") if name]
        if selected
        else list(modules or DEFAULT_MODULES)
    )
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
