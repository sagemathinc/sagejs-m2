#!/usr/bin/env python3
"""Deterministic gates for the ``clu-003390`` feasibility candidate."""

from __future__ import annotations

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


class FeasibilityAssessmentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.provider = load("provider-evidence.json")
        cls.oracle = load("sage-10.9-oracle.json")
        cls.sagejs = load("sagejs-measurement.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")
        cls.review = load("review-receipt.json")

    def test_generators_and_closed_schema_are_current(self) -> None:
        for script in [
            "generate_scope.py",
            "generate_provider_evidence.py",
            "generate_assessment.py",
        ]:
            subprocess.run(
                [sys.executable, str(HERE / script), "--check"],
                cwd=REPO,
                check=True,
            )
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        self.assertEqual(set(self.schema["required"]), set(self.assessment))

    def test_exact_scope_is_one_operation_and_seven_occurrences(self) -> None:
        self.assertEqual(self.scope["operationCount"], 1)
        self.assertEqual(self.scope["occurrenceCount"], 7)
        self.assertEqual(self.scope["operation"]["id"], "op-ae864bd3c24fb9e95ad6cd22")
        self.assertEqual(len(self.scope["source"]["statements"]), 7)
        self.assertTrue(all(self.scope["gates"].values()))
        self.assertEqual(self.scope["historicalProviderClues"]["count"], 39)

    def test_pinned_sage_oracle_closes_selected_semantics(self) -> None:
        self.assertEqual(
            self.oracle["target"]["sageCommit"],
            "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
        )
        self.assertTrue(all(self.oracle["gates"].values()))
        cases = {row["caseId"]: row for row in self.oracle["results"]}
        selected = cases["selected-workflow"]["result"]["observation"]
        self.assertEqual(
            selected["selectedExpressionOutputs"],
            [
                "X + 2*E_2 + 2*E_3 + (2*E_4+Pb_4) + 2*E_5 + (2*E_6+2*P_6) + O^7",
                "X + 2*E_2 + (E_3+C_3) + (E_4+Pb_4+C_4) + (E_5+C_5) + (E_6+P_6+2*C_6) + O^7",
                "X + 2*E_2 + 2*C_3 + (2*C_4+Pb_4) + 2*C_5 + 4*C_6 + O^7",
            ],
        )
        self.assertEqual(
            sum(len(row) for row in selected["coefficientsZeroThroughSix"]), 21
        )
        invariants = cases["algebraic-invariants"]["result"]["observation"]
        self.assertTrue(all(invariants["commutedCoefficientsEqual"]))
        self.assertEqual(invariants["squareProduct"], "X^4 + O^7")
        errors = cases["error-contract"]["result"]["observation"]["cases"]
        self.assertEqual(errors[0]["type"], "NotImplementedError")
        self.assertIn("multisort arithmetic product", errors[0]["message"])

    def test_provider_counts_and_every_static_clue_are_qualified(self) -> None:
        self.assertEqual(
            self.provider["nativeProviderCalls"]["workflowByProvider"],
            {"gap": 148832, "pari": 23, "singular": 1},
        )
        rows = self.provider["staticClueResolutions"]
        self.assertEqual(len(rows), 39)
        self.assertEqual(len({row["clueId"] for row in rows}), 39)
        counts = {
            disposition: sum(row["focusedDisposition"] == disposition for row in rows)
            for disposition in {row["focusedDisposition"] for row in rows}
        }
        self.assertEqual(
            counts,
            {
                "observed-module-prerequisite": 1,
                "observed-selected-semantic-path": 4,
                "unreachable-from-selected-operation": 34,
            },
        )
        self.assertTrue(all(self.provider["gates"].values()))

    def test_sagejs_gap_is_fresh_isolated_and_fail_closed(self) -> None:
        by_id = {row["id"]: row for row in self.sagejs["probes"]}
        self.assertEqual(by_id["integer-divisors"]["repr"], "[1, 2, 3, 6]")
        self.assertEqual(by_id["permutation-group"]["repr"], "(3, 3)")
        self.assertEqual(by_id["rational-field"]["repr"], "(1/3, Rational Field)")
        for probe_id in [
            "exact-module-import",
            "public-constructor",
            "selected-workflow",
        ]:
            self.assertEqual(by_id[probe_id]["status"], "exception")
        self.assertTrue(all(self.sagejs["gates"].values()))
        selected_terms = [
            "class LazyCombinatorialSpecies",
            "class LazyCombinatorialSpeciesElement",
            "class ArithmeticProductSpeciesElement",
            "def arithmetic_product",
            "class PolynomialSpecies",
            "class Stream_function",
        ]
        self.assertTrue(
            all(not self.sagejs["sourceScan"]["terms"][term] for term in selected_terms)
        )

    def test_work_packages_are_closed_exact_and_resource_bounded(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "clu_003390", HERE / "generate_assessment.py"
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        forecast = module.package_forecast(self.assessment["workPackages"])
        self.assertEqual(forecast, self.assessment["effort"]["implementationForecast"])
        self.assertEqual(forecast["packageCount"], 6)
        self.assertEqual(forecast["totalPersonDays"], {"low": 33, "high": 57})
        self.assertEqual(forecast["criticalPathPersonDays"], {"low": 23, "high": 40})
        selected = [
            row for row in self.assessment["workPackages"] if row["operationIds"]
        ]
        self.assertTrue(selected)
        self.assertEqual(
            {operation for row in selected for operation in row["operationIds"]},
            {"op-ae864bd3c24fb9e95ad6cd22"},
        )
        self.assertEqual(
            len(
                {occurrence for row in selected for occurrence in row["occurrenceIds"]}
            ),
            7,
        )
        for row in self.assessment["workPackages"]:
            self.assertTrue(row["resourceEnvelope"])
            self.assertTrue(row["benchmarkPlan"])
            self.assertTrue(row["platformPlan"])

    def test_candidate_has_independent_review(self) -> None:
        self.assertEqual(
            self.assessment["artifactKind"],
            "sagejs-m2-bounded-feasibility-assessment",
        )
        self.assertEqual(self.assessment["dispositionCandidate"], "bounded-feasibility")
        self.assertEqual(self.review["currentDecision"], "approve")
        self.assertEqual(self.review["reviewedCommit"], self.review["candidateCommit"])
        resolved = subprocess.run(
            ["git", "rev-parse", f"{self.review['candidateCommit']}^{{commit}}"],
            cwd=REPO,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        self.assertEqual(resolved, self.review["candidateCommit"])
        self.assertTrue(self.review["reviewer"])
        self.assertTrue(self.assessment["gates"]["reviewedDispositionCandidate"])
        self.assertTrue(all(self.assessment["gates"].values()))
        self.assertFalse(self.assessment["rejectedImplementation"]["sourceChangesMade"])


if __name__ == "__main__":
    unittest.main()
