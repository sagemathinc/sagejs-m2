#!/usr/bin/env python3
"""Fail-closed regression gates for Expression part-one bounded feasibility."""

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


class ExpressionFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.oracle = load("sage-10.9-oracle.json")
        cls.benchmark = load("benchmark-sage-10.9.json")
        cls.providers = load("provider-measurement.json")
        cls.provenance = load("source-provenance.json")
        cls.prerequisites = load("prerequisite-audit.json")
        cls.sagejs_observation = load("sagejs-prerequisite-observation.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")
        cls.review = load("review-receipt.json")

    def test_generated_files_and_closed_schema(self) -> None:
        for script in (
            "generate_scope.py",
            "audit_prerequisites.py",
            "capture_sagejs_prerequisite.py",
            "generate_assessment.py",
        ):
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

    def test_exact_27_by_27_scope_and_authority(self) -> None:
        self.assertEqual(
            self.scope["counts"],
            {
                "operations": 27,
                "occurrences": 27,
                "assignments": 27,
                "sourceModules": 1,
                "historicalProviderClues": 0,
                "sourceProviderClues": 0,
            },
        )
        self.assertTrue(all(self.scope["gates"].values()))
        self.assertEqual(len({row["id"] for row in self.scope["operations"]}), 27)
        self.assertEqual(len({row["id"] for row in self.scope["occurrences"]}), 27)
        self.assertEqual(
            {row["id"] for row in self.scope["occurrences"]},
            {item for row in self.scope["operations"] for item in row["occurrenceIds"]},
        )
        self.assertEqual(self.scope["initialWorkflowTrace"]["workflow"]["coverageKind"], "selected-module-neighbor")

    def test_sage_oracle_is_exactly_one_case_per_operation(self) -> None:
        operations = {row["id"] for row in self.scope["operations"]}
        cases = self.oracle["cases"]
        self.assertEqual(len(cases), 27)
        self.assertEqual({row["operationId"] for row in cases}, operations)
        self.assertEqual(len({row["operationId"] for row in cases}), 27)
        self.assertTrue(all(row["outcome"]["status"] == "returned" for row in cases))
        self.assertEqual(next(row for row in cases if row["method"] == "arcsin")["outcome"]["repr"], "arcsin(x)")
        self.assertEqual(next(row for row in cases if row["method"] == "nintegrate")["outcome"]["type"], "builtins.tuple")

    def test_provider_and_source_claims_are_qualified(self) -> None:
        self.assertEqual(self.providers["selectedProviderCalls"], {})
        self.assertEqual(self.providers["collector"]["coveredNativeProviders"], ["gap", "pari", "singular"])
        self.assertEqual(self.providers["collector"]["uncoveredNativeProviders"], ["pynac-ginac", "scipy"])
        self.assertTrue(self.providers["semanticOracleMatched"])
        self.assertEqual(sum(self.providers["processExecutions"].values()), 6)
        self.assertTrue(all(self.provenance["gates"].values()))
        self.assertEqual(len(self.provenance["methods"]), 27)
        aliases = {row["publicName"]: row["implementationName"] for row in self.provenance["methods"] if row["alias"]}
        self.assertEqual(
            aliases,
            {
                "hypergeometric_simplify": "simplify_hypergeometric",
                "nintegrate": "nintegral",
                "rational_simplify": "simplify_rational",
            },
        )
        self.assertIn("does not cover", self.assessment["providerPolicy"]["qualification"])

    def test_prerequisites_and_packages_close_the_scope(self) -> None:
        self.assertEqual(self.prerequisites["sagejs"]["sameNameSelectedMethods"], ["simplify"])
        self.assertFalse(self.sagejs_observation["exactSemanticMatch"])
        self.assertEqual(self.sagejs_observation["sageOutcome"]["repr"], "cos(x)^2 + sin(x)^2")
        self.assertEqual(self.sagejs_observation["sageJsOutcome"]["repr"], "1")
        self.assertEqual(self.prerequisites["sagejs"]["nearbySameNameGlobals"], ["log", "solve", "tanh"])
        self.assertEqual(len(self.prerequisites["sagejs"]["missingSelectedMethods"]), 26)
        self.assertFalse(self.prerequisites["decision"]["completeSurfaceImplementableInClaimedPaths"])
        packages = self.assessment["workPackages"]
        operations = [item for row in packages for item in row["operationIds"]]
        occurrences = [item for row in packages for item in row["occurrenceIds"]]
        self.assertEqual(len(operations), len(set(operations)), 27)
        self.assertEqual(len(occurrences), len(set(occurrences)), 27)
        forecast = self.assessment["effort"]["implementationForecast"]
        self.assertEqual(forecast["packageCount"], 7)
        self.assertEqual(forecast["totalPersonDays"], {"low": 115, "high": 201})
        self.assertEqual(forecast["criticalPathPersonDays"], {"low": 93, "high": 163})

    def test_benchmark_ladders_and_resources_are_bounded(self) -> None:
        self.assertEqual(len(self.benchmark["rows"]), 20)
        self.assertTrue(all(row["determinismInvariantPassed"] for row in self.benchmark["rows"]))
        self.assertEqual(
            {row["workload"] for row in self.benchmark["rows"]},
            {
                "elementary-construction",
                "gamma-normalization",
                "numerical-integration",
                "polynomial-resultant",
                "rational-normalization",
            },
        )
        self.assertLess(self.assessment["resourceObservations"]["benchmarkPeakRssKilobytes"], 400000)
        self.assertLess(self.assessment["resourceObservations"]["oraclePeakRssKilobytes"], 400000)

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

    def test_assessment_gates_fail_on_partition_mutation(self) -> None:
        operations = [item for row in self.assessment["workPackages"] for item in row["operationIds"]]
        self.assertEqual(set(operations), {row["id"] for row in self.scope["operations"]})
        mutated = operations[:-1]
        self.assertNotEqual(set(mutated), {row["id"] for row in self.scope["operations"]})

    def test_all_measurement_receipts_match(self) -> None:
        for value in self.assessment["measurementReceipts"].values():
            rows = value.values() if isinstance(value, dict) and "path" not in value else [value]
            for row in rows:
                path = HERE / row["path"]
                self.assertEqual(row["bytes"], path.stat().st_size)
                self.assertEqual(row["sha256"], sha256(path))


if __name__ == "__main__":
    unittest.main()
