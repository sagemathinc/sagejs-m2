#!/usr/bin/env python3
"""Fail-closed gates for the ``clu-002045`` feasibility candidate."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, ValidationError


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ComplexIntervalFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.measurement = load("measurement.json")
        cls.boundary = load("boundary.json")
        cls.source = load("assessment-source.json")
        cls.review = load("review-receipt.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")

    def test_exact_scope_is_reproducible(self) -> None:
        subprocess.run(
            [sys.executable, str(HERE / "generate_scope.py"), "--check"],
            cwd=REPO,
            check=True,
        )
        self.assertEqual(
            self.scope["counts"],
            {
                "operations": 16,
                "occurrences": 16,
                "historicalProviderClues": 0,
                "focusedProviderClues": 0,
            },
        )
        self.assertTrue(all(self.scope["gates"].values()))
        operation_ids = [row["id"] for row in self.scope["operations"]]
        occurrence_ids = [
            occurrence["id"]
            for row in self.scope["operations"]
            for occurrence in row["occurrences"]
        ]
        self.assertEqual(len(operation_ids), len(set(operation_ids)))
        self.assertEqual(len(occurrence_ids), len(set(occurrence_ids)))
        self.assertEqual(
            set(operation_ids), set(self.scope["reviewedCluster"]["operationIds"])
        )
        self.assertEqual(
            set(occurrence_ids), set(self.scope["reviewedCluster"]["occurrenceIds"])
        )

    def test_sage_oracle_is_complete_and_bound(self) -> None:
        self.assertEqual(
            self.measurement["inputs"]["runnerSha256"],
            sha256(HERE / "run_measurements.py"),
        )
        self.assertEqual(
            self.measurement["inputs"]["probeSha256"],
            sha256(HERE / "probe_sage.py"),
        )
        self.assertEqual(self.measurement["summary"]["cases"], 9)
        self.assertEqual(self.measurement["summary"]["passed"], 9)
        by_case = {row["caseId"]: row for row in self.measurement["results"]}
        self.assertTrue(all(row["status"] == "passed" for row in by_case.values()))
        self.assertTrue(by_case["factory-and-class"]["observation"]["cacheIdentity"])
        self.assertEqual(
            by_case["factory-and-class"]["observation"]["elementAttributeName"],
            "ComplexIntervalFieldElement",
        )
        self.assertEqual(
            by_case["field-properties"]["observation"]["characteristic"], 0
        )
        self.assertEqual(
            by_case["generator-and-element"]["observation"]["invalidGenerator"],
            {"type": "IndexError", "message": "n must be 0"},
        )
        self.assertEqual(
            by_case["constants"]["observation"]["zeta0"]["type"],
            "UnboundLocalError",
        )
        self.assertTrue(
            by_case["rectangular-semantics"]["observation"]["boxContainsCorners"]
        )
        enclosures = by_case["precision-enclosures"]["observation"]["observations"]
        self.assertEqual([row["precision"] for row in enclosures], [10, 53, 100, 256])
        self.assertTrue(all(row["containsExactThird"] for row in enclosures))

    def test_representation_boundary_is_receipt_bound(self) -> None:
        self.assertEqual(
            self.boundary["inputs"]["collectorSha256"],
            sha256(HERE / "collect_boundary.py"),
        )
        names = {row["soname"] for row in self.boundary["complexIntervalDirectNeeded"]}
        self.assertTrue(
            {"libgmp.so.10", "libmpfi.so.0", "libflint.so.21", "libmpfr.so.6"} <= names
        )
        symbols = self.boundary["complexIntervalUndefinedArithmeticSymbols"]
        self.assertEqual(symbols["count"], 54)
        self.assertEqual(symbols["byPrefix"], {"gmp": 1, "mpfi": 33, "mpfr": 20})
        facts = self.boundary["sageJsSourceFacts"]
        self.assertTrue(facts["realIntervalFieldAbsent"])
        self.assertTrue(facts["complexIntervalFieldAbsent"])
        self.assertTrue(facts["nativeRealIsMpfrPoint"])
        self.assertTrue(facts["nativeComplexIsMpcPoint"])
        for value in self.boundary["sageJsFiles"].values():
            self.assertEqual(value["sha256"], sha256(REPO / value["path"]))
        self.assertTrue(
            self.boundary["conclusion"][
                "ordinaryPythonWithinCurrentRuntimeIsSufficient"
            ]
        )
        self.assertTrue(self.boundary["sageJsMpmathInterval"]["publicIvContext"])
        self.assertTrue(
            self.boundary["sageJsMpmathInterval"]["directedEndpointArithmetic"]
        )
        self.assertTrue(self.boundary["sageJsMpmathInterval"]["rectangularComplexType"])
        runtime = load("sagejs-measurement.json")
        self.assertEqual(
            runtime["inputs"]["probeSha256"], sha256(HERE / "probe_sagejs.py")
        )
        self.assertRegex(runtime["inputs"]["measuredCommit"], r"^[0-9a-f]{40}$")
        self.assertEqual(
            runtime["inputs"]["runtimeCommand"],
            "bin/sagejs --python docs/sage-compatibility/m2/feasibility/clu-002045/probe_sagejs.py",
        )
        self.assertEqual(
            [row["precision"] for row in runtime["precisionRows"]], [10, 53, 100, 256]
        )
        self.assertTrue(runtime["rectangularBox"]["containsCorner"])
        self.assertIn("[-inf,+inf]", runtime["divisionByZeroBox"])
        self.assertGreater(runtime["benchmark"]["wallNanoseconds"], 0)
        differential = load("differential.json")
        self.assertEqual(
            differential["inputs"]["generatorSha256"],
            sha256(HERE / "generate_differential.py"),
        )
        self.assertEqual(
            differential["inputs"]["sageJsMeasurementSha256"],
            sha256(HERE / "sagejs-measurement.json"),
        )
        self.assertEqual(
            self.boundary["sageJsMpmathInterval"]["runtimeMeasurement"]["sha256"],
            sha256(HERE / "sagejs-measurement.json"),
        )
        self.assertEqual(
            differential["inputs"]["sageMeasurementSha256"],
            sha256(HERE / "measurement.json"),
        )

    def test_packages_are_finite_acyclic_and_cover_operations_once(self) -> None:
        packages = {row["id"]: row for row in self.source["workPackages"]}
        self.assertEqual(len(packages), 7)
        self.assertEqual(
            set(self.source["platformValidationPlans"]),
            {"linux-x64", "linux-arm64", "windows-x64", "macos-arm64"},
        )
        visited: set[str] = set()

        def visit(package_id: str, active: set[str]) -> None:
            self.assertNotIn(package_id, active)
            if package_id in visited:
                return
            self.assertIn(package_id, packages)
            active.add(package_id)
            for dependency in packages[package_id]["dependsOn"]:
                visit(dependency, active)
            active.remove(package_id)
            visited.add(package_id)

        for package_id in packages:
            visit(package_id, set())
        assigned = [
            operation
            for row in self.source["operationAssignments"]
            for operation in row["operationIds"]
        ]
        expected = {row["id"] for row in self.scope["operations"]}
        self.assertEqual(len(assigned), len(set(assigned)))
        self.assertEqual(set(assigned), expected)
        self.assertEqual(set(self.source["semanticCaseCoverage"]), expected)
        minimum = sum(
            row["effortImplementerDays"]["minimum"] for row in packages.values()
        )
        maximum = sum(
            row["effortImplementerDays"]["maximum"] for row in packages.values()
        )
        self.assertEqual(
            self.source["effort"]["totalImplementerDays"],
            {"minimum": minimum, "maximum": maximum},
        )
        for package in packages.values():
            self.assertTrue(package["deliverables"])
            self.assertTrue(package["oracle"])
            self.assertTrue(package["benchmark"])
            self.assertIn("Windows", package["windowsPolicy"])
            self.assertTrue(all(value > 0 for value in package["resources"].values()))

    def test_generated_assessment_fails_closed_on_review(self) -> None:
        subprocess.run(
            [sys.executable, str(HERE / "generate_assessment.py"), "--check"],
            cwd=REPO,
            check=True,
        )
        subprocess.run(
            [sys.executable, str(HERE / "generate_differential.py"), "--check"],
            cwd=REPO,
            check=True,
        )
        spec = importlib.util.spec_from_file_location(
            "clu_002045_assessment", HERE / "generate_assessment.py"
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertTrue(all(self.assessment["gates"].values()))
        blocked = {
            **self.review,
            "currentDecision": "blocked",
            "semanticBoundaryDecision": "blocked",
            "packageClosureDecision": "blocked",
        }
        blocked_gates = module.derive_gates(
            self.source, self.scope, self.measurement, self.boundary, blocked
        )
        self.assertFalse(blocked_gates["reviewedDispositionCandidate"])
        accepted = {
            **self.review,
            "currentDecision": "accepted",
            "reviewer": "independent-reviewer",
            "reviewedCommit": "a" * 40,
            "reviewedEvidenceCommit": "b" * 40,
            "scopeDecision": "approved",
            "semanticBoundaryDecision": "approved",
            "packageClosureDecision": "approved",
        }
        gates = module.derive_gates(
            self.source, self.scope, self.measurement, self.boundary, accepted
        )
        self.assertTrue(all(gates.values()))

    def test_schema_is_exact_and_rejects_drift(self) -> None:
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        mutated = copy.deepcopy(self.assessment)
        mutated["scopeReceipt"]["counts"]["operations"] = 15
        with self.assertRaises(ValidationError):
            Draft202012Validator(self.schema).validate(mutated)


if __name__ == "__main__":
    unittest.main()
