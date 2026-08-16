#!/usr/bin/env python3
"""Deterministic gates for the ``clu-005609`` feasibility assessment."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import unittest
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FeasibilityAssessmentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.measurement = load("measurement.json")
        cls.providers = load("provider-measurement.json")
        cls.schema = load("assessment.schema.json")
        cls.assessment = load("assessment.json")

    def test_scope_is_reproducible_and_complete(self) -> None:
        generator_path = HERE / "generate_scope.py"
        spec = importlib.util.spec_from_file_location("clu_005609_scope", generator_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.generate(REPO), self.scope)
        self.assertEqual(self.scope["counts"]["operations"], 5)
        self.assertEqual(self.scope["counts"]["occurrences"], 23)
        self.assertEqual(
            sum(len(row["occurrences"]) for row in self.scope["operations"]), 23
        )
        self.assertEqual(
            len(self.scope["focusedProviderClueResolutions"]), 4
        )
        self.assertTrue(all(self.scope["gates"].values()))

    def test_semantic_measurement_is_receipt_bound(self) -> None:
        inputs = self.measurement["inputs"]
        self.assertEqual(inputs["probeSha256"], sha256(HERE / "probe_case.py"))
        self.assertEqual(
            inputs["operationFrameSha256"], sha256(HERE / "operation-frame.json")
        )
        by_case = {row["caseId"]: row for row in self.measurement["results"]}
        self.assertEqual(len(by_case), 8)
        for case in (
            "representative-baseline",
            "normalize-number-field",
            "factory-prime",
            "factory-valuation",
            "factory-ideal",
            "null-profile-control",
            "boundary-profile-sample",
        ):
            self.assertEqual(by_case[case]["status"], "passed")
        self.assertEqual(by_case["boundary-profile-full"]["status"], "hard-timeout")

        representative = by_case["representative-baseline"]["observation"]
        self.assertEqual(
            representative["observations"],
            {
                "converted": "a",
                "definingPolynomial": "x^3 + 3*x + 3",
                "relativeDegree": 3,
            },
        )
        ideal = by_case["factory-ideal"]["observation"]["observations"]
        self.assertEqual(ideal["issue28976"]["idealNorm"], "2")
        self.assertTrue(ideal["issue28976"]["isPrimeAboveTwo"])
        self.assertEqual(
            ideal["issue28976"]["valuation"],
            "[ 2-adic valuation, v(x + 1) = 1/2 ]-adic valuation",
        )

    def test_profiler_timeout_is_instrumentation_not_semantics(self) -> None:
        by_case = {row["caseId"]: row for row in self.measurement["results"]}
        baseline = by_case["representative-baseline"]["observation"]["timing"]
        null = by_case["null-profile-control"]["observation"]
        sample = by_case["boundary-profile-sample"]["observation"]
        self.assertLess(baseline["caseNanoseconds"], 1_000_000_000)
        self.assertGreater(null["observations"]["profileEvents"], 1_000_000)
        self.assertEqual(sample["observations"]["profileEventsSampled"], 25_000)
        self.assertEqual(sample["observations"]["uniqueBoundaryEdges"], 0)
        self.assertGreater(
            sample["observations"]["sampleWallNanoseconds"], 1_000_000_000
        )

    def test_provider_measurement_is_case_specific_and_receipt_bound(self) -> None:
        inputs = self.providers["inputs"]
        self.assertEqual(inputs["runnerSha256"], sha256(HERE / "run_provider_probes.py"))
        self.assertEqual(inputs["probeSha256"], sha256(HERE / "probe_case.py"))
        self.assertEqual(
            inputs["interposerBuilderSha256"],
            sha256(REPO / "docs/sage-compatibility/m2/build-provider-interposer.py"),
        )
        by_case = {row["caseId"]: row for row in self.providers["results"]}
        self.assertEqual(
            {case: row["providerCalls"] for case, row in by_case.items()},
            {
                "representative-baseline": {"pari": 2},
                "normalize-number-field": {},
                "factory-prime": {"pari": 144},
                "factory-valuation": {"pari": 228},
                "factory-ideal": {"pari": 3164},
            },
        )
        for row in by_case.values():
            self.assertEqual(row["initializationProviderCalls"], {"pari": 11, "singular": 4})
            self.assertNotIn("singular", row["providerCalls"])
        ideal_functions = {
            row["function"] for row in by_case["factory-ideal"]["nativeFunctions"]
        }
        self.assertTrue(
            {
                "nfinit0",
                "idealhnf0",
                "idealnorm",
                "idealadd",
                "gpidealfactor",
                "idealtwoelt0",
            }.issubset(ideal_functions)
        )

    def test_assessment_contract_and_receipts(self) -> None:
        self.assertEqual(set(self.schema["required"]), set(self.assessment))
        self.assertEqual(self.assessment["dispositionCandidate"], "bounded-feasibility")
        self.assertEqual(
            self.assessment["reviewState"], "candidate-awaiting-independent-review"
        )
        self.assertEqual(
            self.assessment["scopeReceipt"]["sha256"], sha256(HERE / "scope.json")
        )
        self.assertEqual(
            self.assessment["measurementReceipt"]["semantic"]["sha256"],
            sha256(HERE / "measurement.json"),
        )
        self.assertEqual(
            self.assessment["measurementReceipt"]["providers"]["sha256"],
            sha256(HERE / "provider-measurement.json"),
        )
        expected_gates = set(self.schema["properties"]["gates"]["required"])
        self.assertEqual(set(self.assessment["gates"]), expected_gates)
        self.assertFalse(self.assessment["gates"]["reviewedDispositionCandidate"])
        self.assertTrue(
            all(
                value
                for key, value in self.assessment["gates"].items()
                if key != "reviewedDispositionCandidate"
            )
        )

    def test_work_packages_are_finite_and_cover_every_operation(self) -> None:
        packages = self.assessment["workPackages"]
        package_ids = [row["id"] for row in packages]
        self.assertEqual(len(package_ids), len(set(package_ids)))
        seen: set[str] = set()
        covered: set[str] = set()
        for package in packages:
            self.assertTrue(set(package["dependsOn"]).issubset(seen))
            seen.add(package["id"])
            covered.update(package["operations"])
            estimate = package["estimateImplementerDays"]
            self.assertGreater(estimate["low"], 0)
            self.assertGreaterEqual(estimate["high"], estimate["low"])
        self.assertEqual(
            covered, {row["id"] for row in self.scope["operations"]}
        )
        resolutions = self.assessment["historicalProviderResolution"]
        self.assertEqual(
            {row["operationId"] for row in resolutions}, covered
        )
        self.assertEqual(sum(row["nativeCalls"] for row in resolutions), 3538)


if __name__ == "__main__":
    unittest.main()
