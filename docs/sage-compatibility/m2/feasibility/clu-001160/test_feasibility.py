#!/usr/bin/env python3
"""Fail-closed deterministic gates for coalgebra-category feasibility."""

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
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CoalgebraFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.oracle = load("sage-10.9-oracle.json")
        cls.benchmark = load("benchmark-sage-10.9.json")
        cls.providers = load("provider-measurement.json")
        cls.prerequisites = load("prerequisite-audit.json")
        cls.review = load("review-receipt.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")

    def test_generated_authority_and_assessment_are_current(self) -> None:
        for script in ("generate_scope.py", "generate_assessment.py"):
            subprocess.run(
                [sys.executable, str(HERE / script), "--check"],
                cwd=REPO,
                check=True,
            )
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        self.assertEqual(set(self.schema["required"]), set(self.assessment))

        def assert_closed(value: Any) -> None:
            if isinstance(value, dict):
                if value.get("type") == "object":
                    self.assertFalse(value.get("additionalProperties", True))
                for item in value.values():
                    assert_closed(item)
            elif isinstance(value, list):
                for item in value:
                    assert_closed(item)

        assert_closed(self.schema)

    def test_scope_is_the_exact_frozen_15_by_27_frame(self) -> None:
        self.assertEqual(self.scope["clusterId"], "clu-001160")
        self.assertEqual(
            self.scope["counts"],
            {
                "operations": 15,
                "occurrences": 27,
                "historicalProviderClues": 0,
                "sourceProviderClues": 0,
            },
        )
        self.assertTrue(all(self.scope["gates"].values()))
        operations = self.scope["operations"]
        occurrences = self.scope["occurrences"]
        self.assertEqual(len({row["id"] for row in operations}), 15)
        self.assertEqual(len({row["id"] for row in occurrences}), 27)
        self.assertEqual(
            {row["id"] for row in occurrences},
            {item for row in operations for item in row["occurrenceIds"]},
        )
        self.assertTrue(
            all(
                row["publicName"].startswith("sage.categories.coalgebras.Coalgebras")
                for row in operations
            )
        )
        self.assertEqual(
            self.scope["sourceAuthority"]["sourceSha256"],
            "b4aac7a8d2ca148b82a2844416552a87570770743de782c40a07b608ce71248d",
        )
        for receipt in self.scope["authorityReceipts"].values():
            values = receipt if isinstance(receipt, list) else [receipt]
            for row in values:
                path = REPO / row["path"]
                self.assertEqual(row["bytes"], path.stat().st_size)
                self.assertEqual(row["sha256"], sha256(path))

    def test_oracle_exercises_every_selected_category_family(self) -> None:
        cases = self.oracle["cases"]
        self.assertTrue(all(cases["independentInvariants"].values()))
        self.assertTrue(cases["root"]["uniqueConstruction"])
        self.assertEqual(
            cases["root"]["superCategories"],
            ["Category of vector spaces over Rational Field"],
        )
        self.assertEqual(len(cases["selectedClassSurface"]), 12)
        self.assertEqual(len(cases["refinements"]), 9)
        self.assertTrue(
            all(row["cached"] for row in cases["refinements"].values())
        )
        self.assertEqual(
            cases["genericDelegation"],
            {
                "elementCoproduct": ["parent-coproduct", "x"],
                "elementCounit": ["parent-counit", "x"],
                "realizationCoproduct": ["realized-coproduct", "x"],
                "realizationCounit": ["realized-counit", "x"],
            },
        )

    def test_static_and_dynamic_provider_dispositions_are_exact(self) -> None:
        self.assertEqual(
            self.scope["staticProviderFrame"]["disposition"], "exact-empty-frame"
        )
        self.assertEqual(
            self.scope["initialWorkflowTrace"]["selectedProviderCalls"], {}
        )
        self.assertEqual(
            self.scope["initialWorkflowTrace"]["initializationProviderCalls"],
            {"pari": 11, "singular": 4},
        )
        self.assertEqual(self.providers["selectedProviderCalls"], {})
        self.assertEqual(
            self.providers["collector"]["coveredProviders"],
            ["gap", "pari", "singular"],
        )
        self.assertEqual(
            self.providers["collector"]["uncoveredForbiddenProviders"], ["maxima"]
        )
        rows = {
            row["providerId"]: row
            for row in self.assessment["historicalProviderResolution"]
        }
        self.assertEqual(set(rows), {"gap", "maxima", "pari", "singular"})
        self.assertIsNone(rows["maxima"]["selectedDynamicCalls"])
        self.assertEqual(
            rows["maxima"]["focusedDynamicDisposition"],
            "unmeasured-uncovered-collector",
        )
        for provider in ("gap", "pari", "singular"):
            self.assertEqual(rows[provider]["selectedDynamicCalls"], 0)
            self.assertEqual(rows[provider]["runtimeEligibility"], "forbidden")

    def test_prerequisite_gap_is_source_derived(self) -> None:
        audit = self.prerequisites
        self.assertFalse(audit["decision"]["leafImplementationSound"])
        self.assertEqual(audit["upstreamSource"]["lines"], 404)
        self.assertEqual(audit["upstreamSource"]["bytes"], 14850)
        self.assertEqual(audit["sagejsSource"]["presentCanonicalPaths"], 0)
        self.assertEqual(audit["sagejsSource"]["coalgebraModuleRegistrations"], 0)
        self.assertTrue(
            all(
                not value
                for value in audit["sagejsSource"]["requiredProtocolMethods"].values()
            )
        )
        algebra = REPO / audit["sagejsSource"]["lightweightCategoryPath"]
        publisher = REPO / audit["sagejsSource"]["canonicalPublisherPath"]
        self.assertEqual(
            audit["sagejsSource"]["lightweightCategorySha256"], sha256(algebra)
        )
        self.assertEqual(
            audit["sagejsSource"]["canonicalPublisherSha256"], sha256(publisher)
        )

    def test_package_dag_is_finite_and_exactly_partitions_scope(self) -> None:
        packages = self.assessment["workPackages"]
        assigned_operations = [item for row in packages for item in row["operationIds"]]
        assigned_occurrences = [item for row in packages for item in row["occurrenceIds"]]
        self.assertEqual(len(assigned_operations), len(set(assigned_operations)), 15)
        self.assertEqual(len(assigned_occurrences), len(set(assigned_occurrences)), 27)
        self.assertEqual(
            set(assigned_operations), {row["id"] for row in self.scope["operations"]}
        )
        self.assertEqual(
            set(assigned_occurrences), {row["id"] for row in self.scope["occurrences"]}
        )
        forecast = self.assessment["effort"]["implementationForecast"]
        self.assertEqual(forecast["packageCount"], 6)
        self.assertEqual(forecast["totalPersonDays"], {"low": 36, "high": 60})
        self.assertEqual(
            forecast["criticalPathPersonDays"], {"low": 26, "high": 43}
        )
        for package in packages:
            self.assertTrue(package["oracleAndInvariants"])
            self.assertTrue(package["benchmarkLadder"])
            self.assertTrue(package["resourceEnvelope"])
            platform = package["platformAndFallback"].lower()
            for term in (
                "ordinary",
                "python",
                "linux x64",
                "linux arm64",
                "windows x64",
                "macos arm64",
            ):
                self.assertIn(term, platform)

    def test_benchmark_and_resources_are_bounded(self) -> None:
        self.assertEqual(
            self.benchmark["policy"],
            {
                "claim": "feasibility resource ladder; no Sage.js performance claim",
                "repetitions": 7,
                "sizes": [100, 1000, 10000, 100000],
                "timing": "perf_counter_ns around operation batch after invariant setup",
                "warmups": 2,
            },
        )
        self.assertEqual(len(self.benchmark["rows"]), 12)
        self.assertTrue(all(row["invariantPassed"] for row in self.benchmark["rows"]))
        resources = self.assessment["resourceObservations"]
        self.assertEqual(resources["sageEnvironmentBytes"], 5412056587)
        self.assertLess(resources["benchmarkPeakRssKilobytes"], 300000)
        self.assertFalse(resources["largeArtifactsCommitted"])

    def test_review_gate_is_fail_closed(self) -> None:
        generator = HERE / "generate_assessment.py"
        spec = importlib.util.spec_from_file_location("coalgebra_assessment", generator)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        stale = {
            **self.review,
            "currentDecision": "accepted",
            "reviewer": "forged",
            "reviewedCommit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=REPO, text=True
            ).strip(),
            "reviewedFileSha256": {name: "0" * 64 for name in module.REVIEWED_FILES},
            "acceptedLimitations": [
                {"id": value, "status": "accepted-qualified-limitation"}
                for value in module.EXPECTED_LIMITATIONS
            ],
        }
        self.assertFalse(module.review_is_current(stale))
        if self.review["currentDecision"] == "pending":
            self.assertFalse(
                self.assessment["gates"]["reviewedDispositionCandidate"]
            )
            self.assertEqual(
                self.assessment["reviewState"],
                "candidate-awaiting-independent-review",
            )
        else:
            self.assertTrue(module.review_is_current(self.review))
            self.assertTrue(
                self.assessment["gates"]["reviewedDispositionCandidate"]
            )

    def test_all_local_receipts_match(self) -> None:
        for receipt_value in self.assessment["measurementReceipts"].values():
            values = (
                receipt_value.values()
                if isinstance(receipt_value, dict) and "path" not in receipt_value
                else [receipt_value]
            )
            for row in values:
                path = HERE / row["path"]
                self.assertEqual(row["bytes"], path.stat().st_size)
                self.assertEqual(row["sha256"], sha256(path))


if __name__ == "__main__":
    unittest.main()
