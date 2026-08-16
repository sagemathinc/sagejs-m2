#!/usr/bin/env python3
"""Fail-closed gates for the clu-005565 bounded-feasibility candidate."""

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
REPOSITORY = HERE.parents[4]


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(name: str) -> str:
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


class GradedResolutionFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.oracle = load("sage-10.9-oracle.json")
        cls.benchmark = load("benchmark-sage-10.9.json")
        cls.providers = load("provider-measurement.json")
        cls.sagejs = load("sagejs-measurement.json")
        cls.prerequisites = load("prerequisite-audit.json")
        cls.host = load("host-resources.json")
        cls.review = load("review-receipt.json")
        cls.assessment_source = load("assessment-source.json")
        cls.assessment_source_schema = load("assessment-source.schema.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")

    def test_generators_and_closed_schemas_are_current(self) -> None:
        for script in ("generate_scope.py", "generate_assessment.py"):
            subprocess.run(
                [sys.executable, str(HERE / script), "--check"],
                cwd=REPOSITORY,
                check=True,
            )
        for schema, value in (
            (self.assessment_source_schema, self.assessment_source),
            (self.schema, self.assessment),
        ):
            Draft202012Validator.check_schema(schema)
            Draft202012Validator(schema).validate(value)
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(set(schema["required"]), set(value))

    def test_exact_four_operation_four_occurrence_authority(self) -> None:
        self.assertEqual(
            self.scope["counts"],
            {
                "focusedProviderClues": 0,
                "historicalProviderClues": 13,
                "occurrences": 4,
                "operations": 4,
            },
        )
        self.assertTrue(all(self.scope["gates"].values()))
        self.assertEqual(
            {row["publicName"] for row in self.scope["operations"]},
            {
                "sage.homology.graded_resolution.GradedFiniteFreeResolution",
                "sage.homology.graded_resolution.GradedFiniteFreeResolution_singular",
                "sage.homology.graded_resolution.GradedFiniteFreeResolution.betti",
                "sage.homology.graded_resolution.GradedFiniteFreeResolution.shifts",
            },
        )
        self.assertEqual(
            self.scope["sourceAuthority"]["sourceSha256"],
            "d9db6d799fda6f87a13b52d3b4f6450d602869d5addfc075698ea394db99e7ce",
        )

    def test_all_static_singular_clues_have_focused_dynamic_dispositions(self) -> None:
        expected_lines = {
            508,
            509,
            517,
            521,
            524,
            525,
            526,
            529,
            530,
            533,
            534,
            535,
            538,
        }
        self.assertEqual(set(self.providers["staticClueLineFrame"]), expected_lines)
        self.assertEqual(
            set(self.providers["observedStaticClueLineUnion"]), expected_lines
        )
        self.assertTrue(self.providers["allStaticClueLinesObserved"])
        algorithm_calls = {
            row["caseId"]: row["selectedProviderCalls"].get("singular", 0)
            for row in self.providers["results"]
            if row["caseId"].startswith("twisted-")
        }
        self.assertEqual(
            algorithm_calls,
            {
                "twisted-minimal": 13,
                "twisted-shreyer": 21,
                "twisted-standard": 17,
                "twisted-heuristic": 22,
            },
        )
        self.assertEqual(
            self.providers["collectorCoverage"]["uncoveredForbiddenProviders"],
            ["maxima"],
        )
        dispositions = self.assessment["historicalProviderReplacement"][
            "clueDispositions"
        ]
        self.assertEqual(len(dispositions), 13)
        self.assertEqual(
            {row["clueId"] for row in dispositions},
            {row["clueId"] for row in self.scope["historicalProviderClues"]},
        )
        self.assertTrue(all(not row["unresolved"] for row in dispositions))

    def test_sage_semantics_and_independent_invariants_pass(self) -> None:
        by_id = {row["caseId"]: row["result"] for row in self.oracle["cases"]}
        self.assertEqual(
            set(by_id),
            {
                "twisted-minimal",
                "twisted-shreyer",
                "twisted-standard",
                "twisted-heuristic",
                "complete-intersection",
                "multigraded",
                "boundaries",
            },
        )
        for case_id, result in by_id.items():
            invariants = result.get("independentInvariants")
            if invariants is not None:
                self.assertTrue(all(invariants.values()), case_id)
        for case_id in (
            "twisted-minimal",
            "twisted-shreyer",
            "twisted-standard",
            "twisted-heuristic",
        ):
            result = by_id[case_id]
            self.assertEqual(result["shifts"], [[0], [2, 2, 2], [3, 3], []])
            self.assertEqual(result["betti"], [{"0": 1}, {"2": 3}, {"3": 2}, {}])
            self.assertEqual(result["hilbertNumerator"], {"0": 1, "2": -3, "3": 2})
        self.assertEqual(
            by_id["multigraded"]["bettiAllDegreesError"],
            {"type": "TypeError", "message": "mutable vectors are unhashable"},
        )
        self.assertEqual(
            by_id["boundaries"]["errors"]["negativeShiftIndex"],
            {"type": "IndexError", "message": "invalid index"},
        )

    def test_benchmark_is_deterministic_equivalence_first_ladder(self) -> None:
        case = self.benchmark["case"]
        policy = case["result"]["policy"]
        rows = case["result"]["rows"]
        self.assertEqual(policy["sizes"], [2, 3, 4, 5, 6])
        self.assertEqual([row["generatorCount"] for row in rows], policy["sizes"])
        self.assertTrue(
            all(
                row["resultSummary"]["expectedKoszulShifts"]
                and row["resultSummary"]["consecutiveProductsZero"]
                and row["resultSummary"]["totalBetti"] == 2 ** row["generatorCount"]
                for row in rows
            )
        )
        self.assertEqual(rows[-1]["repetitions"], 7)
        self.assertEqual(rows[-1]["warmups"], 2)
        self.assertLess(rows[-1]["medianNanoseconds"], 100_000_000)

    def test_measured_gap_rejects_a_false_leaf_implementation(self) -> None:
        self.assertTrue(all(self.sagejs["gates"].values()))
        self.assertTrue(all(self.prerequisites["gates"].values()))
        self.assertFalse(self.prerequisites["decision"]["leafImplementationSound"])
        self.assertEqual(
            self.prerequisites["sagejsSource"]["presentRequiredCanonicalPaths"], 0
        )
        boundary = self.prerequisites["sagejsSource"]["capabilityBoundary"]
        self.assertIn("bounded FLINT ideal Groebner bases", boundary["present"])
        self.assertIn(
            "module Groebner bases and syzygy/resolution engine", boundary["absent"]
        )
        self.assertTrue(self.sagejs["gates"]["forbiddenWholeCasDependencyAbsent"])

    def test_work_package_dag_is_finite_exact_and_cross_platform(self) -> None:
        generator = HERE / "generate_assessment.py"
        spec = importlib.util.spec_from_file_location(
            "clu_005565_assessment", generator
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        packages = self.assessment_source["workPackages"]
        self.assertEqual(
            module.forecast(packages),
            self.assessment["effort"]["implementationForecast"],
        )
        forecast = self.assessment["effort"]["implementationForecast"]
        self.assertEqual(forecast["packageCount"], 6)
        self.assertEqual(forecast["totalPersonDays"], {"low": 64, "high": 123})
        self.assertEqual(forecast["criticalPathPersonDays"], {"low": 64, "high": 123})
        operations = [item for row in packages for item in row["operationIds"]]
        occurrences = [item for row in packages for item in row["occurrenceIds"]]
        self.assertEqual(len(operations), len(set(operations)), 4)
        self.assertEqual(len(occurrences), len(set(occurrences)), 4)
        platform = self.assessment_source["platformContract"]
        self.assertEqual(
            set(platform),
            {
                "linuxX64",
                "linuxArm64",
                "windowsX64Native",
                "macosArm64",
                "fallback",
                "unsupportedPaths",
            },
        )
        self.assertTrue(all(row["benchmarkSizes"] for row in packages))
        self.assertTrue(all(row["resourceEnvelope"] for row in packages))

    def test_resource_and_receipt_bindings_are_current(self) -> None:
        self.assertEqual(self.host["host"]["cpuModel"], "AMD EPYC 7B13")
        self.assertGreaterEqual(self.host["host"]["logicalCpus"], 32)
        self.assertGreaterEqual(self.host["host"]["memoryBytes"], 200 * 1024**3)
        self.assertGreaterEqual(
            self.host["persistentVolume"]["freeBytes"], 400 * 1024**3
        )
        self.assertLess(
            self.host["reproductionEnvelope"]["minimumFreeDiskBytes"], 20 * 1024**3
        )
        for name, row in self.assessment["evidenceReceipts"].items():
            local_name = {
                "assessmentSource": "assessment-source.json",
                "generator": "generate_assessment.py",
            }.get(name, name)
            self.assertEqual(row["sha256"], sha256(local_name))
        self.assertTrue(all(self.assessment["gates"].values()))
        self.assertEqual(
            self.assessment["reviewState"],
            "independently-reviewed-awaiting-integration",
        )

    def test_independent_review_is_exactly_evidence_bound(self) -> None:
        generator = HERE / "generate_assessment.py"
        spec = importlib.util.spec_from_file_location("clu_005565_review", generator)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.validate_review(self.review)
        self.assertEqual(self.review["currentDecision"], "accepted")
        self.assertEqual(self.review["reviewerRole"], "independent-non-owner")
        self.assertEqual(self.review["reviewedCommit"], module.REVIEWED_COMMIT)
        self.assertEqual(len(self.review["evidenceBindings"]), 14)
        self.assertEqual(self.assessment["independentReview"], self.review)

        mutated = json.loads(json.dumps(self.review))
        mutated["evidenceBindings"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(RuntimeError, "reviewed evidence binding drift"):
            module.validate_review(mutated)


if __name__ == "__main__":
    unittest.main()
