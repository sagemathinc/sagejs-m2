#!/usr/bin/env python3
"""Fail-closed deterministic gates for the clu-002264 feasibility result."""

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


def sha256(name: str) -> str:
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


class IndexedFreeGroupFeasibilityTest(unittest.TestCase):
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

    def test_generated_scope_and_assessment_are_current(self) -> None:
        for script in ("generate_scope.py", "generate_assessment.py"):
            subprocess.run(
                [sys.executable, str(HERE / script), "--check"],
                cwd=REPO,
                check=True,
            )
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        self.assertEqual(set(self.schema["required"]), set(self.assessment))

    def test_scope_is_exact_and_every_operation_is_named(self) -> None:
        self.assertEqual(self.scope["counts"]["operations"], 15)
        self.assertEqual(self.scope["counts"]["occurrences"], 19)
        self.assertTrue(all(self.scope["gates"].values()))
        operations = self.scope["operations"]
        self.assertEqual(len({row["id"] for row in operations}), 15)
        self.assertEqual(
            {item for row in operations for item in row["occurrenceIds"]},
            {row["id"] for row in self.scope["occurrences"]},
        )
        self.assertTrue(
            all(
                row["publicName"].startswith("sage.groups.indexed_free_group.")
                for row in operations
            )
        )
        self.assertEqual(
            self.scope["sourceAuthority"]["sourceSha256"],
            "95389a0dfd55542b99ae554f1b077d2dadb64266177170b870107e50f372321d",
        )

    def test_static_initial_and_focused_provider_frames_are_qualified(self) -> None:
        self.assertEqual(
            self.scope["staticProviderFrame"],
            {
                "disposition": "exact-empty-frame",
                "historicalClues": [],
                "sourceClues": [],
            },
        )
        initial = self.scope["initialWorkflowTrace"]
        self.assertEqual(initial["selectedProviderCalls"], {})
        self.assertEqual(
            initial["initializationProviderCalls"], {"pari": 11, "singular": 4}
        )
        self.assertEqual(self.providers["selectedProviderCalls"], {})
        self.assertEqual(
            self.providers["initializationProviderCalls"], {"pari": 11, "singular": 4}
        )
        self.assertEqual(
            self.providers["collector"]["coveredProviders"], ["gap", "pari", "singular"]
        )
        self.assertEqual(
            self.providers["collector"]["uncoveredForbiddenProviders"], ["maxima"]
        )
        self.assertEqual(self.providers["oracleCaseDigest"], self.oracle["caseDigest"])
        self.assertEqual(
            self.providers["oracleSourceSha256"], self.oracle["source"]["sha256"]
        )
        self.assertEqual(
            self.providers["inputs"]["runnerSha256"], sha256("measure_providers.py")
        )
        self.assertEqual(
            self.providers["inputs"]["probeSha256"], sha256("capture_sage_10_9.py")
        )

    def test_oracle_has_differentials_and_independent_invariants(self) -> None:
        cases = self.oracle["cases"]
        self.assertTrue(all(cases["independentInvariants"].values()))
        self.assertEqual(cases["finiteParent"]["rank"], "3")
        self.assertEqual(cases["finiteParent"]["order"], "+Infinity")
        self.assertEqual(cases["boundaryParents"]["emptyOrder"], "1")
        self.assertEqual(cases["boundaryParents"]["infiniteRank"], "+Infinity")
        self.assertEqual(cases["freeWord"]["length"], 7)
        self.assertEqual(cases["freeWord"]["productWithInverse"], "1")
        self.assertTrue(cases["freeWord"]["noncommutative"])
        self.assertTrue(cases["abelianWord"]["commutative"])
        self.assertEqual(cases["abelianWord"]["productWithInverse"], "1")

    def test_benchmark_is_an_invariant_first_resource_ladder(self) -> None:
        self.assertEqual(self.benchmark["policy"]["sizes"], [100, 1000, 10000, 100000])
        self.assertEqual(self.benchmark["policy"]["warmups"], 2)
        self.assertEqual(self.benchmark["policy"]["repetitions"], 7)
        self.assertEqual(len(self.benchmark["rows"]), 12)
        self.assertTrue(all(row["invariantPassed"] for row in self.benchmark["rows"]))
        largest = [
            row
            for row in self.benchmark["rows"]
            if row["workload"] == "free-word-expansion" and row["size"] == 100000
        ]
        self.assertEqual(len(largest), 1)
        self.assertLess(largest[0]["medianNanoseconds"], 100_000_000)
        self.assertFalse(
            self.assessment["resourceObservations"]["implementationBenchmarkRequired"]
        )

    def test_gap_and_package_graph_are_finite_and_exactly_partitioned(self) -> None:
        self.assertFalse(self.prerequisites["decision"]["leafImplementationSound"])
        self.assertEqual(
            self.prerequisites["sagejsSource"]["presentRequiredCanonicalPaths"], 0
        )
        self.assertEqual(
            self.prerequisites["sagejsSource"]["indexedFreeGroupModuleRegistrations"], 0
        )
        generator_path = HERE / "generate_assessment.py"
        spec = importlib.util.spec_from_file_location(
            "clu_002264_assessment", generator_path
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        packages = self.assessment["workPackages"]
        self.assertEqual(
            module.forecast(packages),
            self.assessment["effort"]["implementationForecast"],
        )
        assigned_operations = [item for row in packages for item in row["operationIds"]]
        assigned_occurrences = [
            item for row in packages for item in row["occurrenceIds"]
        ]
        self.assertEqual(len(assigned_operations), len(set(assigned_operations)), 15)
        self.assertEqual(len(assigned_occurrences), len(set(assigned_occurrences)), 19)
        self.assertTrue(
            all(
                "ordinary python" in row["platformAndFallback"].lower()
                for row in packages
            )
        )
        self.assertTrue(all(row["benchmarkLadder"] for row in packages))
        self.assertTrue(all(row["resourceEnvelope"] for row in packages))

    def test_candidate_is_bound_to_the_independent_approval(self) -> None:
        self.assertEqual(self.review["currentDecision"], "accepted")
        self.assertEqual(self.review["disposition"], "bounded-feasibility")
        self.assertEqual(
            self.review["reviewedCommit"],
            "de335a10d809bc4f2adc6a2ed895f9d3e4aad758",
        )
        self.assertEqual(
            self.review["reviewedEvidenceCommit"],
            "36279ffb0ae11af4ab0c387e9afbe2a67ce5906a",
        )
        self.assertEqual(
            {row["id"] for row in self.review["acceptedLimitations"]},
            {
                "maxima-unmeasured",
                "initial-trace-import-only",
                "implementation-platform-receipts-pending",
            },
        )
        self.assertTrue(self.assessment["gates"]["reviewedDispositionCandidate"])
        self.assertEqual(
            self.assessment["reviewState"],
            "independently-reviewed-awaiting-integration",
        )
        self.assertTrue(all(value for value in self.assessment["gates"].values()))
        stale = {
            **self.review,
            "reviewedEvidenceCommit": "0" * 40,
        }
        generator_path = HERE / "generate_assessment.py"
        spec = importlib.util.spec_from_file_location(
            "clu_002264_review", generator_path
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        source = load("assessment.source.json")
        stale_gates = module.derive_gates(
            source,
            self.scope,
            self.oracle,
            self.benchmark,
            self.providers,
            self.prerequisites,
            stale,
        )
        self.assertFalse(stale_gates["reviewedDispositionCandidate"])
        self.assertTrue(
            all(
                value
                for name, value in stale_gates.items()
                if name != "reviewedDispositionCandidate"
            )
        )


if __name__ == "__main__":
    unittest.main()
