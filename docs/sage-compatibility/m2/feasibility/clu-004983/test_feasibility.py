#!/usr/bin/env python3
"""Focused fail-closed tests for modular-forms bounded feasibility."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import unittest
from pathlib import Path

import jsonschema


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]


def load_module(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class ModularFormsFeasibilityTests(unittest.TestCase):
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
                "operations": 29,
                "occurrences": 29,
                "assignments": 29,
                "historicalProviderClues": 14,
                "sourceProviderClues": 27,
            },
        )
        self.assertEqual(len(self.scope["sourceAuthority"]), 9)
        self.assertTrue(all(self.scope["gates"].values()))

    def test_provider_clue_views_are_qualified(self) -> None:
        historical = {
            row["clueId"] for row in self.scope["providerAuthority"]["historicalClues"]
        }
        source_pari = {
            row["clueId"]
            for row in self.scope["providerAuthority"]["sourceClues"]
            if row["provider"]["id"] == "pari"
        }
        source_other = [
            row
            for row in self.scope["providerAuthority"]["sourceClues"]
            if row["provider"]["id"] != "pari"
        ]
        self.assertEqual(historical, source_pari)
        self.assertEqual(len(historical), 14)
        self.assertEqual(
            sorted(row["provider"]["id"] for row in source_other),
            ["flint"] * 12 + ["gmp"],
        )
        self.assertEqual(
            self.scope["initialWorkflowTrace"]["selectedProviderCalls"],
            {"pari": 2},
        )

    def test_sage_oracle_is_exact(self) -> None:
        operation_ids = {row["id"] for row in self.scope["operations"]}
        self.assertEqual(len(self.oracle["cases"]), 29)
        self.assertEqual(
            {row["operationId"] for row in self.oracle["cases"]}, operation_ids
        )
        self.assertTrue(
            all(
                row["directInvocation"]
                and row["signature"]
                and row["observed"]["status"] == "returned"
                for row in self.oracle["cases"]
            )
        )
        self.assertEqual(len(self.oracle["invariants"]), 9)
        self.assertTrue(all(self.oracle["invariants"].values()))

    def test_provider_evidence_is_qualified_and_bound(self) -> None:
        self.assertEqual(
            self.provider["collector"]["coveredProviders"],
            ["flint", "gap", "gmp", "pari", "singular"],
        )
        self.assertEqual(self.provider["collector"]["uncoveredProviders"], ["maxima"])
        self.assertEqual(self.provider["traceToken"], "modform-004983")
        self.assertLessEqual(len(self.provider["traceToken"].encode("ascii")), 15)
        self.assertEqual(
            self.provider["selectedProviderCalls"],
            {"flint": 17725, "gmp": 68350, "pari": 3751, "singular": 3},
        )
        input_paths = {
            "runnerSha256": HERE / "measure_providers.py",
            "probeSha256": HERE / "capture_sage_10_9.py",
            "scopeSha256": HERE / "scope.json",
            "extendedInterposerBuilderSha256": HERE / "build_provider_interposer.py",
            "sharedInterposerBuilderSha256": REPOSITORY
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
        self.assertEqual(self.prerequisites["summary"]["missing"], 10)
        available = {
            row["id"] for row in self.prerequisites["requirements"] if row["available"]
        }
        self.assertTrue(
            {
                "dirichlet-and-cyclotomic-fields",
                "eisenstein-form-foundations",
                "modular-symbol-foundations",
                "portable-flint-gmp-provider-foundation",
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
        self.assertEqual(len(assigned), 29)
        self.assertEqual(len(assigned), len(set(assigned)))
        self.assertEqual(set(assigned), {row["id"] for row in self.scope["operations"]})
        self.assertEqual(
            self.assessment["estimate"],
            {
                "totalPersonDays": {"minimum": 51, "maximum": 85},
                "criticalPathPersonDays": {"minimum": 39, "maximum": 65},
            },
        )

    def test_benchmarks_are_bounded(self) -> None:
        self.assertEqual(len(self.benchmark["ladders"]), 16)
        self.assertEqual(
            {row["family"] for row in self.benchmark["ladders"]},
            {
                "eisenstein-qexp",
                "delta-qexp",
                "binary-theta",
                "modular-form-space",
            },
        )
        self.assertEqual(self.benchmark["policy"]["maximumPrecision"], 2048)
        self.assertEqual(self.benchmark["policy"]["maximumThetaBound"], 5000)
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
        wrong_scope["scope"]["operations"] = 28
        mutations.append(wrong_scope)
        wrong_provider = copy.deepcopy(self.assessment)
        wrong_provider["providerConclusion"]["runtimePolicy"] = "allow PARI"
        mutations.append(wrong_provider)
        open_package = copy.deepcopy(self.assessment)
        open_package["packages"][2]["dependsOn"] = ["missing-package"]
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
