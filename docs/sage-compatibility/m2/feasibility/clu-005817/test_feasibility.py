#!/usr/bin/env python3
"""Fail-closed regression gates for graph-generator bounded feasibility."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class GraphGeneratorFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.oracle = load("sage-10.9-oracle.json")
        cls.benchmark = load("benchmark-sage-10.9.json")
        cls.providers = load("provider-measurement.json")
        cls.prerequisites = load("prerequisite-audit.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")
        cls.review = load("review-receipt.json")

    def test_generated_files_and_closed_schema(self) -> None:
        for script in ("generate_scope.py", "audit_prerequisites.py", "generate_assessment.py"):
            subprocess.run([sys.executable, str(HERE / script), "--check"], cwd=REPO, check=True)
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)

        def closed(value: Any) -> None:
            if isinstance(value, dict):
                if value.get("type") == "object":
                    self.assertFalse(value.get("additionalProperties", True))
                for child in value.values():
                    closed(child)
            elif isinstance(value, list):
                for child in value:
                    closed(child)

        closed(self.schema)

    def test_exact_28_by_28_scope_and_authority(self) -> None:
        self.assertEqual(
            self.scope["counts"],
            {
                "operations": 28,
                "occurrences": 28,
                "assignments": 28,
                "sourceModules": 8,
                "historicalProviderClues": 127,
                "sourceProviderClues": 129,
            },
        )
        self.assertTrue(all(self.scope["gates"].values()))
        self.assertEqual(len({row["id"] for row in self.scope["operations"]}), 28)
        self.assertEqual(len({row["id"] for row in self.scope["occurrences"]}), 28)
        self.assertEqual(
            {row["id"] for row in self.scope["occurrences"]},
            {item for row in self.scope["operations"] for item in row["occurrenceIds"]},
        )

    def test_full_sage_oracle_is_structural_and_deterministic(self) -> None:
        self.assertEqual(len(self.oracle["surface"]), 28)
        self.assertEqual(len(self.oracle["cases"]), 28)
        self.assertTrue(all(self.oracle["invariants"].values()))
        self.assertEqual(self.oracle["cases"]["Cell120"]["order"], 600)
        self.assertEqual(self.oracle["cases"]["chang_graphs"]["count"], 3)
        self.assertEqual(self.oracle["cases"]["blossoming_contour"]["length"], 29)
        for name, row in self.oracle["cases"].items():
            if name not in {"chang_graphs", "blossoming_contour"}:
                self.assertEqual(row["degreeSequence"], sorted(row["degreeSequence"]))
                self.assertEqual(sum(row["degreeSequence"]), 2 * row["size"])

    def test_provider_claims_are_qualified(self) -> None:
        selected = {row["publicName"] for row in self.scope["operations"]}
        exact = [
            row
            for row in self.scope["providerAuthority"]["sourceClues"]
            if row["provider"]["id"] == "gap"
            and any(item["name"] in selected for item in row["ownership"]["documentedSymbols"])
        ]
        self.assertEqual(len(exact), 4)
        self.assertEqual(self.providers["selectedProviderCalls"], {})
        self.assertEqual(self.providers["collector"]["coveredProviders"], ["gap", "pari", "singular"])
        self.assertIn("does not negate", self.assessment["providerPolicy"]["qualification"])
        self.assertIn("GAP", self.assessment["providerPolicy"]["runtimeDecision"])

    def test_prerequisites_and_packages_close_the_gap(self) -> None:
        self.assertEqual(self.prerequisites["sagejs"]["selectedMethodsAvailable"], ["BullGraph"])
        self.assertEqual(len(self.prerequisites["sagejs"]["selectedMethodsMissing"]), 27)
        self.assertFalse(self.prerequisites["decision"]["completeSurfaceImplementableInClaimedPaths"])
        packages = self.assessment["workPackages"]
        operations = [item for row in packages for item in row["operationIds"]]
        occurrences = [item for row in packages for item in row["occurrenceIds"]]
        self.assertEqual(len(operations), len(set(operations)), 28)
        self.assertEqual(len(occurrences), len(set(occurrences)), 28)
        forecast = self.assessment["effort"]["implementationForecast"]
        self.assertEqual(forecast["packageCount"], 6)
        self.assertEqual(forecast["totalPersonDays"], {"low": 51, "high": 84})
        self.assertEqual(forecast["criticalPathPersonDays"], {"low": 28, "high": 46})

    def test_benchmark_ladders_and_resources_are_bounded(self) -> None:
        self.assertEqual(len(self.benchmark["rows"]), 20)
        self.assertTrue(all(row["invariantPassed"] for row in self.benchmark["rows"]))
        self.assertEqual({row["workload"] for row in self.benchmark["rows"]}, {
            "ahrens-szekeres", "aztec-diamond", "balanced-binary-tree", "bubble-sort", "chessboard-all-moves"
        })
        self.assertLess(self.assessment["resourceObservations"]["benchmarkPeakRssKilobytes"], 400000)

    def test_review_gate_fails_closed(self) -> None:
        spec = importlib.util.spec_from_file_location("assessment", HERE / "generate_assessment.py")
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        forged = {
            **self.review,
            "currentDecision": "accepted",
            "reviewer": "forged",
            "reviewedCommit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
            "reviewedFileSha256": {name: "0" * 64 for name in module.REVIEWED_FILES},
            "acceptedLimitations": [
                {"id": name, "status": "accepted-qualified-limitation"}
                for name in module.EXPECTED_LIMITATIONS
            ],
        }
        self.assertFalse(module.review_is_current(forged))
        if self.review["currentDecision"] == "pending":
            self.assertFalse(self.assessment["gates"]["reviewedDispositionCandidate"])
        else:
            self.assertTrue(module.review_is_current(self.review))
            self.assertTrue(self.assessment["gates"]["reviewedDispositionCandidate"])

    def test_all_measurement_receipts_match(self) -> None:
        for value in self.assessment["measurementReceipts"].values():
            rows = value.values() if isinstance(value, dict) and "path" not in value else [value]
            for row in rows:
                path = HERE / row["path"]
                self.assertEqual(row["bytes"], path.stat().st_size)
                self.assertEqual(row["sha256"], sha256(path))


if __name__ == "__main__":
    unittest.main()
