#!/usr/bin/env python3
"""Validate this cluster-local M2 bounded-feasibility evidence."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path


DIRECTORY = Path(__file__).resolve().parent
REPO_ROOT = DIRECTORY.parents[4]
GATE_NAMES = {
    "exactClusterBound",
    "allOperationsAccounted",
    "allOccurrencesAccounted",
    "everyHistoricalClueResolved",
    "concreteMeasuredBlocker",
    "compatibilityGapPreserved",
    "finiteWorkPackages",
    "forbiddenWholeCasRejected",
    "deterministicEvidenceValidated",
    "reviewedDispositionCandidate",
}


def load(name: str):
    return json.loads((DIRECTORY / name).read_text(encoding="utf-8"))


class FeasibilityEvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assessment = load("assessment.json")
        cls.measurement = load("measurement.json")
        cls.scope = load("scope.json")
        cls.schema = load("assessment.schema.json")

    def test_scope_is_deterministic(self):
        subprocess.run(
            [sys.executable, str(DIRECTORY / "generate_scope.py"), "--check"],
            cwd=REPO_ROOT,
            check=True,
        )

    def test_contract_and_receipts(self):
        assessment = self.assessment
        self.assertEqual(assessment["schemaVersion"], 1)
        self.assertEqual(
            assessment["artifactKind"],
            "sagejs-m2-bounded-feasibility-assessment",
        )
        self.assertEqual(
            assessment["assessmentContract"],
            "sagejs-m2-bounded-feasibility-v1",
        )
        self.assertEqual(assessment["clusterId"], DIRECTORY.name)
        self.assertEqual(assessment["dispositionCandidate"], "bounded-feasibility")
        self.assertEqual(set(assessment), set(self.schema["required"]))
        for key in ("scopeReceipt", "measurementReceipt"):
            receipt = assessment[key]
            data = (DIRECTORY / receipt["path"]).read_bytes()
            self.assertEqual(receipt["bytes"], len(data))
            self.assertEqual(receipt["sha256"], hashlib.sha256(data).hexdigest())

    def test_exact_operation_and_occurrence_accounting(self):
        scope = self.scope
        self.assertEqual(scope["clusterId"], DIRECTORY.name)
        self.assertEqual(len(scope["operationIds"]), len(set(scope["operationIds"])))
        self.assertEqual(len(scope["occurrenceIds"]), len(set(scope["occurrenceIds"])))
        self.assertEqual(
            set(scope["operationIds"]), {row["id"] for row in scope["operations"]}
        )
        self.assertEqual(
            set(scope["occurrenceIds"]),
            {
                occurrence
                for row in scope["operations"]
                for occurrence in row["occurrenceIds"]
            },
        )
        assigned = Counter(
            operation
            for package in self.assessment["workPackages"]
            for operation in package["operationIds"]
        )
        self.assertEqual(set(assigned), set(scope["operationIds"]))
        self.assertTrue(all(count == 1 for count in assigned.values()))

    def test_boundary_stays_disjoint(self):
        other_id = self.assessment["semanticBoundary"]["comparisonClusterId"]
        other = load(f"../{other_id}/scope.json")
        self.assertFalse(set(self.scope["operationIds"]) & set(other["operationIds"]))
        self.assertFalse(set(self.scope["occurrenceIds"]) & set(other["occurrenceIds"]))
        self.assertEqual(
            self.assessment["semanticBoundary"]["decision"],
            "retain-reviewed-cluster-boundary",
        )

    def test_measurement_reproduces_timeout_diagnosis(self):
        runs = self.measurement["runs"]
        self.assertEqual(
            Counter(run["mode"] for run in runs),
            {
                "baseline": 3,
                "count-only": 3,
                "prefiltered": 3,
                "current": 1,
            },
        )
        for run in runs:
            complete = [
                event for event in run["events"] if event["kind"] == "probe-complete"
            ]
            statements = [
                event
                for event in run["events"]
                if event["kind"] == "statement-complete"
            ]
            if run["mode"] == "current":
                self.assertTrue(run["timedOut"])
                self.assertEqual(complete, [])
                self.assertEqual(statements, [])
                self.assertGreaterEqual(
                    max(
                        event["events"]
                        for event in run["events"]
                        if event["kind"] == "profile-progress"
                    ),
                    250_000,
                )
            else:
                self.assertFalse(run["timedOut"])
                self.assertEqual(len(complete), 1)
                self.assertEqual(complete[0]["statementsCompleted"], 5)
                self.assertEqual(len(statements), 5)
                self.assertTrue(
                    all(
                        row["observedOutputSha256"] == row["expectedOutputSha256"]
                        for row in statements
                    )
                )
        self.assertTrue(
            all(
                not row["forbiddenProviderTerms"]
                for row in self.measurement["sourceMetrics"]
            )
        )
        self.assertEqual(self.measurement["sageJsSurfaceScan"]["matches"], [])

    def test_provider_policy_and_gates_fail_closed(self):
        policy = self.assessment["providerPolicy"]
        self.assertEqual(
            set(policy["forbiddenWholeCasRuntimes"]),
            {"pari", "singular", "gap", "maxima"},
        )
        self.assertEqual(policy["sageJsRuntimeEligibility"], "forbidden")
        self.assertEqual(policy["replacementFactsRequired"], [])
        self.assertEqual(
            {
                row["providerId"]
                for row in self.assessment["historicalProviderResolution"]
            },
            {"pari", "singular", "gap", "maxima"},
        )
        self.assertTrue(
            all(
                row["disposition"] == "not-present-in-selected-frame"
                and row["staticClueIds"] == []
                and row["dynamicCalls"] == 0
                for row in self.assessment["historicalProviderResolution"]
            )
        )
        package_text = json.dumps(self.assessment["workPackages"]).lower()
        self.assertTrue(
            all(
                provider not in package_text
                for provider in ("pari", "singular", "gap", "maxima")
            )
        )
        self.assertEqual(set(self.assessment["gates"]), GATE_NAMES)
        self.assertTrue(all(self.assessment["gates"].values()))


if __name__ == "__main__":
    unittest.main()
