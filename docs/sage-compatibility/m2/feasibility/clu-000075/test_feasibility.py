#!/usr/bin/env python3
"""Deterministic gates for the ``clu-000075`` feasibility record."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scope_generator = load_module("clu_000075_scope", HERE / "generate_scope.py")


class ScopeTests(unittest.TestCase):
    def test_scope_is_current(self):
        subprocess.run(
            [sys.executable, str(HERE / "generate_scope.py"), "--check"],
            check=True,
        )

    def test_scope_binds_every_selected_operation_and_occurrence(self):
        scope = json.loads((HERE / "scope.json").read_text(encoding="utf-8"))
        self.assertEqual(scope["clusterId"], "clu-000075")
        self.assertEqual(len(scope["operationBindings"]), 20)
        self.assertEqual(
            sum(len(row["occurrences"]) for row in scope["operationBindings"]),
            20,
        )
        self.assertEqual(len(scope["staticHistoricalClues"]), 9)
        self.assertTrue(all(scope["gates"].values()))
        self.assertEqual(
            {row["providerId"] for row in scope["staticHistoricalClues"]},
            {"maxima"},
        )

    def test_neighbor_workflow_is_not_misrepresented_as_operation_coverage(self):
        scope = json.loads((HERE / "scope.json").read_text(encoding="utf-8"))
        workflow = scope["workflow"]
        self.assertEqual(workflow["coverageKind"], "historical-clue-neighbor")
        self.assertEqual(workflow["source"]["doctestName"], "sage.calculus.calculus.minpoly")
        operation_names = {
            row["operation"]["publicName"] for row in scope["operationBindings"]
        }
        self.assertEqual(len(operation_names), 20)
        self.assertIn("sage.calculus.calculus.minpoly", operation_names)
        self.assertNotEqual(len(workflow["source"]["statements"]), len(operation_names))


if __name__ == "__main__":
    unittest.main()
