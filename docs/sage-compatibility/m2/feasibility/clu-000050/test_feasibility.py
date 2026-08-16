#!/usr/bin/env python3
"""Focused fail-closed tests for abvar part-one bounded feasibility."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import unittest
from pathlib import Path

import jsonschema


HERE = Path(__file__).resolve().parent


def load_module(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class AbvarPartOneFeasibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = json.loads((HERE / "scope.json").read_text())
        cls.oracle = json.loads((HERE / "sage-10.9-oracle.json").read_text())
        cls.benchmark = json.loads((HERE / "benchmark-sage-10.9.json").read_text())
        cls.provider = json.loads((HERE / "provider-measurement.json").read_text())
        cls.prerequisites = json.loads((HERE / "prerequisite-audit.json").read_text())
        cls.assessment = json.loads((HERE / "assessment.json").read_text())
        cls.schema = json.loads((HERE / "assessment.schema.json").read_text())

    def test_exact_authority_frame(self) -> None:
        self.assertEqual(
            self.scope["counts"],
            {
                "operations": 15,
                "occurrences": 87,
                "assignments": 87,
                "historicalProviderClues": 0,
                "sourceProviderClues": 0,
            },
        )
        self.assertTrue(all(self.scope["gates"].values()))

    def test_empty_static_clue_frames_are_qualified(self) -> None:
        self.assertEqual(self.scope["providerAuthority"]["historicalClues"], [])
        self.assertEqual(self.scope["providerAuthority"]["sourceClues"], [])
        self.assertEqual(
            self.scope["initialWorkflowTrace"]["selectedProviderCalls"],
            {"pari": 59, "singular": 3},
        )
        self.assertIn(
            "not provider-freedom evidence",
            self.assessment["providerConclusion"]["clues"],
        )

    def test_sage_oracle_is_exact(self) -> None:
        operation_ids = {row["id"] for row in self.scope["operations"]}
        self.assertEqual(len(self.oracle["cases"]), 15)
        self.assertEqual(
            {row["operationId"] for row in self.oracle["cases"]}, operation_ids
        )
        self.assertTrue(
            all(
                row["directInvocation"] and row["signature"]
                for row in self.oracle["cases"]
            )
        )
        self.assertEqual(len(self.oracle["invariants"]), 9)
        self.assertTrue(all(self.oracle["invariants"].values()))

    def test_provider_evidence_is_qualified(self) -> None:
        self.assertEqual(
            self.provider["collector"]["coveredProviders"],
            ["gap", "pari", "singular"],
        )
        self.assertEqual(self.provider["collector"]["uncoveredProviders"], ["maxima"])
        self.assertLessEqual(len("abvar-000050"), 15)
        self.assertEqual(self.provider["traceToken"], "abvar-000050")
        self.assertIn(self.provider["traceToken"], self.provider["observedTraceTokens"])
        self.assertEqual(
            self.provider["selectedProviderCalls"], {"pari": 460, "singular": 3}
        )
        self.assertEqual(
            self.provider["initializationProviderCalls"],
            {"pari": 11, "singular": 4},
        )
        input_paths = {
            "runnerSha256": HERE / "measure_providers.py",
            "probeSha256": HERE / "capture_sage_10_9.py",
            "scopeSha256": HERE / "scope.json",
            "interposerBuilderSha256": HERE.parents[4]
            / "docs/sage-compatibility/m2/build-provider-interposer.py",
        }
        for key, path in input_paths.items():
            self.assertEqual(
                self.provider["inputs"][key],
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
        self.assertEqual(
            self.provider["oracleSha256"],
            hashlib.sha256((HERE / "sage-10.9-oracle.json").read_bytes()).hexdigest(),
        )
        self.assertEqual(self.provider["oracleCaseDigest"], self.oracle["caseDigest"])

    def test_prerequisites_force_bounded_result(self) -> None:
        self.assertEqual(self.prerequisites["summary"]["available"], 8)
        self.assertEqual(self.prerequisites["summary"]["missing"], 8)
        available = {
            row["id"] for row in self.prerequisites["requirements"] if row["available"]
        }
        self.assertTrue(
            {
                "exact-matrix-and-lattice-kernels",
                "congruence-subgroups",
                "modular-cusps",
                "modular-symbols-and-boundary",
                "cuspidal-new-and-decomposition",
            }.issubset(available)
        )
        self.assertFalse(
            self.prerequisites["summary"]["completeSelectedSurfaceImplementableInClaim"]
        )

    def test_package_partition_and_estimates(self) -> None:
        assigned = [
            operation
            for package in self.assessment["packages"]
            for operation in package["operationIds"]
        ]
        self.assertEqual(len(self.assessment["packages"]), 6)
        self.assertEqual(len(assigned), len(set(assigned)))
        self.assertEqual(len(assigned), 15)
        self.assertEqual(set(assigned), {row["id"] for row in self.scope["operations"]})
        self.assertEqual(
            self.assessment["estimate"],
            {
                "totalPersonDays": {"minimum": 39, "maximum": 66},
                "criticalPathPersonDays": {"minimum": 36, "maximum": 61},
            },
        )

    def test_benchmarks_are_bounded(self) -> None:
        self.assertEqual(len(self.benchmark["ladders"]), 16)
        self.assertEqual(
            {row["family"] for row in self.benchmark["ladders"]},
            {
                "ambient-cuspidal-subgroup",
                "cuspidal-lattice",
                "rational-cusp-lattice",
                "rational-cuspidal-lattice",
            },
        )
        self.assertEqual(self.benchmark["policy"]["maximumLevel"], 20)
        self.assertLessEqual(
            max(row["peakRssKilobytes"] for row in self.benchmark["ladders"]),
            512 * 1024,
        )

    def test_closed_schema_and_review_gate(self) -> None:
        assessment_module = load_module("generate_assessment")
        generated, generated_schema = assessment_module.generate()
        self.assertEqual(generated, self.assessment)
        self.assertEqual(generated_schema, self.schema)
        jsonschema.Draft202012Validator.check_schema(self.schema)
        validator = jsonschema.Draft202012Validator(self.schema)
        validator.validate(self.assessment)
        self.assertFalse(self.schema["additionalProperties"])
        mutations = []
        wrong_scope = copy.deepcopy(self.assessment)
        wrong_scope["scope"]["occurrences"] = 86
        mutations.append(wrong_scope)
        wrong_provider = copy.deepcopy(self.assessment)
        wrong_provider["providerConclusion"]["traces"] = "provider free"
        mutations.append(wrong_provider)
        open_package = copy.deepcopy(self.assessment)
        open_package["packages"][1]["dependsOn"] = ["missing-package"]
        mutations.append(open_package)
        extra_field = copy.deepcopy(self.assessment)
        extra_field["unexpected"] = True
        mutations.append(extra_field)
        for mutation in mutations:
            self.assertTrue(list(validator.iter_errors(mutation)))
        decision = self.assessment["review"]["currentDecision"]
        self.assertEqual(
            self.assessment["gates"]["independentReviewAccepted"],
            decision == "accepted",
        )


if __name__ == "__main__":
    unittest.main()
