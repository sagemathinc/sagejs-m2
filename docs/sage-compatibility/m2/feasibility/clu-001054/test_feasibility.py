#!/usr/bin/env python3
"""Fail-closed regression gates for ribbon-graph bounded feasibility."""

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


class RibbonFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope, cls.oracle = load("scope.json"), load("sage-10.9-oracle.json")
        cls.benchmark, cls.providers = load("benchmark-sage-10.9.json"), load("provider-measurement.json")
        cls.prerequisites, cls.review = load("prerequisite-audit.json"), load("review-receipt.json")
        cls.assessment, cls.schema = load("assessment.json"), load("assessment.schema.json")

    def test_generated_and_schema_closed(self) -> None:
        for script in ("generate_scope.py", "audit_prerequisites.py", "generate_assessment.py"):
            subprocess.run([sys.executable, str(HERE / script), "--check"], cwd=REPO, check=True)
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        def closed(value: Any) -> None:
            if isinstance(value, dict):
                if value.get("type") == "object": self.assertFalse(value.get("additionalProperties", True))
                for child in value.values(): closed(child)
            elif isinstance(value, list):
                for child in value: closed(child)
        closed(self.schema)

    def test_exact_scope(self) -> None:
        self.assertEqual(self.scope["counts"], {"operations": 15, "occurrences": 15, "assignments": 15, "historicalProviderClues": 0, "sourceProviderClues": 0})
        self.assertTrue(all(self.scope["gates"].values()))
        self.assertEqual({row["id"] for row in self.scope["occurrences"]}, {item for row in self.scope["operations"] for item in row["occurrenceIds"]})

    def test_complete_oracle(self) -> None:
        self.assertEqual(len(self.oracle["surface"]), 15)
        self.assertEqual(len(self.oracle["cases"]), 15)
        self.assertTrue(all(self.oracle["invariants"].values()))
        self.assertEqual(len(self.oracle["cases"]["homology_basis"]), self.oracle["cases"]["mu"])
        self.assertTrue(self.oracle["cases"]["RibbonGraph"]["uniqueConstruction"])

    def test_provider_and_prerequisite_qualification(self) -> None:
        self.assertEqual(self.providers["selectedProviderCalls"], {})
        self.assertEqual(self.providers["collector"]["coveredProviders"], ["gap", "pari", "singular"])
        self.assertFalse(self.prerequisites["decision"]["completeSurfaceImplementableInClaimedPaths"])
        self.assertFalse(self.prerequisites["sagejs"]["capabilities"]["cycleTuples"])
        self.assertFalse(self.prerequisites["sagejs"]["canonicalPathPresent"])

    def test_package_partition_effort_and_platforms(self) -> None:
        packages = self.assessment["workPackages"]
        operations = [item for row in packages for item in row["operationIds"]]
        occurrences = [item for row in packages for item in row["occurrenceIds"]]
        self.assertEqual(len(operations), len(set(operations)), 15)
        self.assertEqual(len(occurrences), len(set(occurrences)), 15)
        forecast = self.assessment["effort"]["implementationForecast"]
        self.assertEqual(forecast["totalPersonDays"], {"low": 33, "high": 56})
        self.assertEqual(forecast["criticalPathPersonDays"], {"low": 30, "high": 51})
        self.assertTrue(self.assessment["gates"]["fourPlatformFallbackPlanned"])

    def test_benchmarks_bounded(self) -> None:
        self.assertEqual(len(self.benchmark["rows"]), 16)
        self.assertTrue(all(row["invariantPassed"] for row in self.benchmark["rows"]))
        self.assertLess(self.benchmark["resources"]["maxRssKilobytes"], 300000)

    def test_review_gate_fail_closed(self) -> None:
        spec = importlib.util.spec_from_file_location("assessment", HERE / "generate_assessment.py")
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        forged = {**self.review, "currentDecision": "accepted", "reviewer": "forged", "reviewedCommit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(), "reviewedFileSha256": {name: "0" * 64 for name in module.REVIEWED_FILES}, "acceptedLimitations": [{"id": name, "status": "accepted-qualified-limitation"} for name in module.EXPECTED_LIMITATIONS]}
        self.assertFalse(module.review_is_current(forged))
        if self.review["currentDecision"] == "pending": self.assertFalse(self.assessment["gates"]["reviewedDispositionCandidate"])
        else: self.assertTrue(module.review_is_current(self.review))

    def test_receipts_match(self) -> None:
        for value in self.assessment["measurementReceipts"].values():
            rows = value.values() if isinstance(value, dict) and "path" not in value else [value]
            for row in rows:
                path = HERE / row["path"]
                self.assertEqual((row["bytes"], row["sha256"]), (path.stat().st_size, sha256(path)))


if __name__ == "__main__": unittest.main()
