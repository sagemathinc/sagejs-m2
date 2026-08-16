#!/usr/bin/env python3
"""Fail-closed regression gates for toric protocol bounded feasibility."""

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


class ToricProtocolFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.oracle = load("sage-10.9-oracle.json")
        cls.selected = load("selected-doctest-execution.json")
        cls.benchmark = load("benchmark-sage-10.9.json")
        cls.providers = load("provider-measurement.json")
        cls.provenance = load("source-provenance.json")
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

    def test_exact_17_by_108_scope_and_authority(self) -> None:
        self.assertEqual(
            self.scope["counts"],
            {
                "operations": 17,
                "occurrences": 108,
                "assignments": 108,
                "sourceModules": 4,
                "historicalProviderClues": 0,
                "sourceProviderClues": 0,
            },
        )
        self.assertTrue(all(self.scope["gates"].values()))
        self.assertEqual(
            {row["id"] for row in self.scope["occurrences"]},
            {item for row in self.scope["operations"] for item in row["occurrenceIds"]},
        )
        self.assertEqual(self.scope["initialWorkflowTrace"]["workflow"]["coverageKind"], "import-only")

    def test_exact_selected_oracle_and_replay(self) -> None:
        operations = {row["id"] for row in self.scope["operations"]}
        occurrences = {row["id"] for row in self.scope["occurrences"]}
        self.assertEqual(len(self.oracle["selectedExamples"]), 108)
        self.assertEqual({row["operationId"] for row in self.oracle["selectedExamples"]}, operations)
        self.assertEqual({row["occurrenceId"] for row in self.oracle["selectedExamples"]}, occurrences)
        self.assertTrue(all(self.oracle["gates"].values()))
        self.assertEqual(self.oracle["sourceDoctestRun"]["tests"], 981)
        self.assertTrue(all(self.selected["gates"].values()))
        self.assertEqual(sum(row["attempted"] for row in self.selected["groups"]), 108)
        self.assertEqual(sum(row["failed"] for row in self.selected["groups"]), 0)

    def test_provider_and_source_claims_are_qualified(self) -> None:
        self.assertEqual(self.providers["selectedProviderCalls"], {})
        self.assertEqual(self.providers["collector"]["coveredNativeProviders"], ["gap", "pari", "singular"])
        self.assertEqual(
            self.providers["selectedAdditionalProcessExecutions"],
            {"$EXTERNAL/sh": 2, "$SAGE_PREFIX/bin/poly-6d.x": 2},
        )
        self.assertIn("bounded evidence", self.providers["processPhaseQualification"])
        self.assertTrue(all(self.provenance["gates"].values()))
        self.assertEqual(len(self.provenance["selectedOwnerSpans"]), 17)
        self.assertIn("PALP", self.assessment["providerPolicy"]["qualification"])

    def test_prerequisites_and_packages_close_the_scope(self) -> None:
        self.assertEqual(self.prerequisites["sagejs"]["canonicalPathsPresent"], [])
        self.assertFalse(self.prerequisites["sagejs"]["capabilities"]["toricVarietyFoundation"])
        self.assertFalse(self.prerequisites["sagejs"]["capabilities"]["generalPolyhedronConeFan"])
        self.assertTrue(self.prerequisites["sagejs"]["capabilities"]["polynomialIdealGroebnerBasis"])
        self.assertFalse(self.prerequisites["decision"]["completeSurfaceImplementableInClaimedPaths"])
        packages = self.assessment["workPackages"]
        operations = [item for row in packages for item in row["operationIds"]]
        occurrences = [item for row in packages for item in row["occurrenceIds"]]
        self.assertEqual(len(operations), len(set(operations)), 17)
        self.assertEqual(len(occurrences), len(set(occurrences)), 108)
        forecast = self.assessment["effort"]["implementationForecast"]
        self.assertEqual(forecast["packageCount"], 7)
        self.assertEqual(forecast["totalPersonDays"], {"low": 151, "high": 269})
        self.assertEqual(forecast["criticalPathPersonDays"], {"low": 89, "high": 157})

    def test_benchmarks_invariants_and_resources_are_bounded(self) -> None:
        self.assertEqual(len(self.benchmark["cases"]), 7)
        self.assertTrue(all(self.benchmark["gates"].values()))
        long_case = next(row for row in self.benchmark["cases"] if row["caseId"] == "toric-selected-long-4x8")
        self.assertEqual(long_case["semanticOutput"]["generatorCount"], 213)
        self.assertEqual(long_case["semanticOutput"]["kernelRank"], 4)
        self.assertTrue(
            all(
                all(value == 0 for value in product)
                for row in self.benchmark["cases"]
                if "binomials" in row["semanticOutput"]
                for generator in row["semanticOutput"]["binomials"]
                for product in [generator["kernelProduct"]]
            )
        )
        self.assertLess(self.assessment["resourceObservations"]["selectedReplayPeakRssKilobytes"], 400000)
        self.assertLess(self.assessment["resourceObservations"]["largestCommittedEvidenceArtifact"]["bytes"], 2 * 1024 * 1024)

    def test_four_platform_fallback_contract_is_explicitly_pending(self) -> None:
        self.assertEqual(
            set(self.assessment["implementationReceipts"]["platforms"]),
            {"linux-x64", "linux-arm64", "windows-x64-native", "macos-arm64"},
        )
        self.assertTrue(
            all("pending" in status for status in self.assessment["implementationReceipts"]["platforms"].values())
        )
        self.assertIn("ordinary", self.assessment["implementationReceipts"]["fallback"])
        self.assertIn("PALP", self.assessment["implementationReceipts"]["fallback"])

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
