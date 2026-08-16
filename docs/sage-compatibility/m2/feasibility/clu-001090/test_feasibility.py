#!/usr/bin/env python3
"""Validate this cluster-local M2 bounded-feasibility evidence."""

from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

import jsonschema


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
        subprocess.run(
            [sys.executable, str(DIRECTORY / "collect_measurement.py"), "--check"],
            cwd=REPO_ROOT,
            check=True,
        )
        subprocess.run(
            [sys.executable, str(DIRECTORY / "generate_assessment.py"), "--check"],
            cwd=REPO_ROOT,
            check=True,
        )

    def test_json_schema_is_closed_and_validates(self):
        jsonschema.Draft202012Validator.check_schema(self.schema)
        jsonschema.validate(self.assessment, self.schema)
        self.assertFalse(self.schema["additionalProperties"])

        def check_closed(schema):
            if isinstance(schema, dict):
                if schema.get("type") == "object":
                    self.assertFalse(schema.get("additionalProperties", True))
                for value in schema.values():
                    check_closed(value)
            elif isinstance(schema, list):
                for value in schema:
                    check_closed(value)

        check_closed(self.schema)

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
        observation = self.measurement["providerObservation"]
        self.assertEqual(observation["countOnlyProviderCallsByRun"], [0, 0, 0])
        self.assertEqual(observation["prefilteredProviderCallsByRun"], [0, 0, 0])
        for name in (
            "staticHistoricalClues",
            "clueDispositions",
            "nativeProviderCalls",
        ):
            self.assertEqual(
                self.measurement["evidenceReceipts"][name]["selectedRows"], 0
            )
        for receipt in self.measurement["evidenceReceipts"].values():
            data = (REPO_ROOT / receipt["path"]).read_bytes()
            self.assertEqual(receipt["bytes"], len(data))
            self.assertEqual(receipt["sha256"], hashlib.sha256(data).hexdigest())
        for receipt in self.assessment["evidenceAuthority"]["programReceipts"].values():
            data = (DIRECTORY / receipt["path"]).read_bytes()
            self.assertEqual(receipt["bytes"], len(data))
            self.assertEqual(receipt["sha256"], hashlib.sha256(data).hexdigest())
        external = self.assessment["evidenceAuthority"]["externalPrerequisite"]
        data = (REPO_ROOT / external["path"]).read_bytes()
        self.assertEqual(external["bytes"], len(data))
        self.assertEqual(external["sha256"], hashlib.sha256(data).hexdigest())
        with gzip.open(REPO_ROOT / external["path"], "rt", encoding="utf-8") as stream:
            rows = [json.loads(line) for line in stream if '"id":"clu-000438"' in line]
        self.assertEqual(len(rows), 1)
        canonical = (
            json.dumps(rows[0], sort_keys=True, separators=(",", ":")) + "\n"
        ).encode()
        self.assertEqual(
            external["selectedRowSha256"], hashlib.sha256(canonical).hexdigest()
        )
        self.assertTrue(
            all(
                row["evidenceRefs"]
                for row in self.assessment["historicalProviderResolution"]
            )
        )

    def test_work_package_dag_and_delivery_envelopes(self):
        packages = self.assessment["workPackages"]
        package_ids = {row["id"] for row in packages}
        self.assertEqual(len(package_ids), len(packages))
        graph = {row["id"]: row["dependsOn"] for row in packages}
        self.assertTrue(
            all(dep in package_ids for deps in graph.values() for dep in deps)
        )
        visiting = set()
        visited = set()

        def visit(node):
            self.assertNotIn(node, visiting, f"dependency cycle through {node}")
            if node in visited:
                return
            visiting.add(node)
            for dependency in graph[node]:
                visit(dependency)
            visiting.remove(node)
            visited.add(node)

        for node in graph:
            visit(node)
        self.assertEqual(visited, package_ids)
        for package in packages:
            self.assertEqual(package["benchmarkPlan"]["repetitions"], 7)
            self.assertEqual(len(package["benchmarkPlan"]["sizeLadder"]), 4)
            self.assertGreaterEqual(
                len(package["oraclePlan"]["independentInvariants"]), 1
            )
            self.assertIn("windowsX64Native", package["platformPlan"])
            self.assertLessEqual(
                package["resourceEnvelope"]["implementerHours"]["low"],
                package["resourceEnvelope"]["implementerHours"]["high"],
            )
        by_id = {row["id"]: row for row in packages}
        self.assertIn(
            "clu-001090-prereq-manifold-coordinate-stack",
            by_id["clu-001090-prereq-tensor-frame-stack"]["dependsOn"],
        )
        self.assertIn(
            "clu-001090-prereq-manifold-coordinate-stack",
            by_id["clu-001090-wp-form-parents"]["dependsOn"],
        )
        self.assertEqual(
            self.assessment["compatibilityGap"]["platformEnvelope"]["required"],
            ["linux-x64", "windows-x64-native", "macos-arm64"],
        )


if __name__ == "__main__":
    unittest.main()
