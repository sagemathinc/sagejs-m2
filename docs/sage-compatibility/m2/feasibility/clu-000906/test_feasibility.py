#!/usr/bin/env python3
"""Focused fail-closed tests for linear-code part-two bounded feasibility."""

from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path

import jsonschema

HERE = Path(__file__).resolve().parent


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class LinearCodePartTwoFeasibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = json.loads((HERE / "scope.json").read_text())
        cls.oracle = json.loads((HERE / "sage-10.9-oracle.json").read_text())
        cls.benchmark = json.loads((HERE / "benchmark-sage-10.9.json").read_text())
        cls.provider = json.loads((HERE / "provider-measurement.json").read_text())
        cls.prerequisites = json.loads((HERE / "prerequisite-audit.json").read_text())
        cls.assessment = json.loads((HERE / "assessment.json").read_text())

    def test_exact_authority_frame(self) -> None:
        self.assertEqual(self.scope["counts"], {"operations": 24, "occurrences": 24, "assignments": 24, "historicalProviderClues": 28, "sourceProviderClues": 28})
        self.assertTrue(all(self.scope["gates"].values()))

    def test_clue_identity_is_qualified(self) -> None:
        historical = {row["clueId"] for row in self.scope["providerAuthority"]["historicalClues"]}
        source = {row["clueId"] for row in self.scope["providerAuthority"]["sourceClues"]}
        self.assertEqual(historical, source)
        self.assertEqual(len(historical), 28)

    def test_sage_oracle_is_exact(self) -> None:
        self.assertEqual(len(self.oracle["cases"]), 24)
        self.assertEqual({row["operationId"] for row in self.oracle["cases"]}, {row["id"] for row in self.scope["operations"]})
        self.assertTrue(all(row["directInvocation"] for row in self.oracle["cases"]))
        self.assertEqual({row["method"] for row in self.oracle["cases"]}, {row["publicName"].rsplit(".", 1)[-1] for row in self.scope["operations"]})
        self.assertEqual(len(self.oracle["invariants"]), 9)
        self.assertTrue(all(self.oracle["invariants"].values()))

    def test_provider_evidence_is_qualified(self) -> None:
        self.assertEqual(self.provider["collector"]["coveredProviders"], ["gap", "pari", "singular"])
        self.assertEqual(self.provider["collector"]["uncoveredProviders"], ["maxima"])
        self.assertLessEqual(len("code-000906"), 15)
        self.assertEqual(self.provider["traceToken"], "code-000906")
        self.assertIn(self.provider["traceToken"], self.provider["observedTraceTokens"])
        self.assertIn("gap", self.provider["selectedProviderCalls"])

    def test_prerequisites_force_bounded_result(self) -> None:
        self.assertEqual(self.prerequisites["summary"]["available"], 4)
        self.assertEqual(self.prerequisites["summary"]["missing"], 12)
        self.assertFalse(self.prerequisites["summary"]["completeSelectedSurfaceImplementableInClaim"])

    def test_package_partition_and_estimates(self) -> None:
        assigned = [item for row in self.assessment["packages"] for item in row["operationIds"]]
        self.assertEqual(len(assigned), len(set(assigned)))
        self.assertEqual(set(assigned), {row["id"] for row in self.scope["operations"]})
        self.assertEqual(self.assessment["estimate"], {"totalPersonDays": {"minimum": 52, "maximum": 85}, "criticalPathPersonDays": {"minimum": 36, "maximum": 59}})

    def test_benchmarks_are_bounded(self) -> None:
        self.assertEqual(len(self.benchmark["ladders"]), 16)
        self.assertEqual({row["family"] for row in self.benchmark["ladders"]}, {"weight-distribution", "minimum-distance", "puncture", "automorphism"})
        self.assertLessEqual(self.benchmark["policy"]["maximumLength"], 31)

    def test_closed_schema_and_review_gate(self) -> None:
        schema = json.loads((HERE / "assessment.schema.json").read_text())
        jsonschema.Draft202012Validator(schema).validate(self.assessment)
        self.assertFalse(schema["additionalProperties"])
        decision = self.assessment["review"]["currentDecision"]
        self.assertEqual(self.assessment["gates"]["independentReviewAccepted"], decision == "accepted")


if __name__ == "__main__":
    unittest.main()
