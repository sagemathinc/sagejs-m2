#!/usr/bin/env python3
"""Deterministic closure checks for the clu-004868 implementation evidence."""

from __future__ import annotations

import json
import hashlib
import subprocess
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


class PuiseuxImplementationEvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = json.loads((HERE / "scope.json").read_text())
        cls.assessment = json.loads((HERE / "assessment.json").read_text())
        cls.schema = json.loads((HERE / "assessment.schema.json").read_text())
        cls.sagejs = json.loads((HERE / "sagejs-measurement.json").read_text())
        cls.review = json.loads((HERE / "review-receipt.json").read_text())

    def test_generated_artifacts_are_current(self) -> None:
        subprocess.run(
            ["python3", str(HERE / "generate_scope.py"), "--check"],
            cwd=ROOT,
            check=True,
        )
        subprocess.run(
            ["python3", str(HERE / "generate_assessment.py"), "--check"],
            cwd=ROOT,
            check=True,
        )

    def test_exact_cluster_closure(self) -> None:
        self.assertTrue(
            all("\\" not in row["path"] for row in self.scope["inputReceipts"])
        )
        coverage = self.assessment["operationCoverage"]
        self.assertEqual(len(coverage), 14)
        self.assertEqual(sum(len(row["occurrenceIds"]) for row in coverage), 14)
        self.assertEqual(
            {row["operationId"] for row in coverage},
            {row["id"] for row in self.scope["operations"]},
        )
        self.assertEqual(
            {item for row in coverage for item in row["occurrenceIds"]},
            {row["id"] for row in self.scope["occurrences"]},
        )

    def test_provider_free_same_source_fallback(self) -> None:
        gates = self.assessment["gates"]
        for name, value in gates.items():
            self.assertTrue(value, name)
        self.assertEqual(self.scope["providerClueResolutions"], [])
        declared_cases = {
            row["caseId"]
            for row in json.loads((HERE / "semantic-cases.json").read_text())["cases"]
        }
        mode_outputs = []
        for mode in self.sagejs["modes"]:
            outputs = {row["caseId"]: row["semanticOutput"] for row in mode["cases"]}
            self.assertEqual(set(outputs), declared_cases)
            mode_outputs.append(outputs)
        self.assertEqual(
            mode_outputs[0],
            mode_outputs[1],
        )

    def test_independent_review_is_exact_tip_and_hash_bound(self) -> None:
        self.assertEqual(
            self.review["reviewerRole"], "independent-implementation-reviewer"
        )
        self.assertEqual(self.review["currentDecision"], "accepted")
        self.assertEqual(
            self.review["currentReviewedTip"],
            "810859b76eaec2d8a46810a6724a10a0fb124f56",
        )
        self.assertTrue(self.assessment["gates"]["reviewedImplementationCandidate"])
        for reviewed in self.review["reviewedArtifacts"].values():
            path = ROOT / reviewed["path"]
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(), reviewed["sha256"]
            )

    def test_schema_is_closed_and_pins_identity(self) -> None:
        self.assertFalse(self.schema["additionalProperties"])
        for name, value in {
            "schemaVersion": 1,
            "clusterId": "clu-004868",
            "portfolioId": "polynomials-series",
            "dispositionCandidate": "accepted-implementation",
        }.items():
            self.assertEqual(self.schema["properties"][name]["const"], value)

    def test_integration_work_is_closed_and_acyclic(self) -> None:
        work = self.assessment["remainingIntegrationWork"]
        identifiers = {row["id"] for row in work}
        self.assertEqual(len(identifiers), len(work))
        resolved: set[str] = set()
        while len(resolved) != len(work):
            ready = {
                row["id"]
                for row in work
                if row["id"] not in resolved and set(row["prerequisites"]) <= resolved
            }
            self.assertTrue(ready)
            resolved |= ready


if __name__ == "__main__":
    unittest.main()
