"""Regression gates for the ``clu-003774`` bounded-feasibility result."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import unittest
from pathlib import Path

import jsonschema

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("super_tableau_assessment", HERE / "generate_assessment.py")
ASSESSMENT_GENERATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ASSESSMENT_GENERATOR)


def load(name):
    return json.loads((HERE / name).read_text())


class SuperTableauFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scope = load("scope.json")
        cls.oracle = load("sage-10.9-oracle.json")
        cls.benchmark = load("benchmark-sage-10.9.json")
        cls.audit = load("prerequisite-audit.json")
        cls.assessment = load("assessment.json")

    def test_closed_schemas(self):
        jsonschema.validate(load("assessment-source.json"), load("assessment-source.schema.json"))
        jsonschema.validate(self.assessment, load("assessment.schema.json"))

    def test_independent_review_is_exactly_bound(self):
        review = load("review-receipt.json")
        self.assertEqual(review["decision"], "approved")
        self.assertEqual(review["reviewedCommit"], "68b7bb8b36956068d52f8af99574b794b1e2be93")
        self.assertEqual(self.assessment["reviewState"], "independently-approved")
        self.assertTrue(self.assessment["gates"]["independentReviewBound"])
        for name, expected in review["evidenceSha256"].items():
            self.assertEqual(hashlib.sha256((HERE / name).read_bytes()).hexdigest(), expected)

    def test_exact_authority(self):
        self.assertEqual(len(self.scope["operations"]), 15)
        self.assertEqual(len(self.scope["occurrences"]), 15)
        self.assertTrue(all(self.scope["gates"].values()))
        self.assertEqual({x["module"] for x in self.scope["operations"]}, {"sage.combinat.super_tableau"})
        self.assertEqual(self.scope["sourceAuthority"]["sourceSha256"], "c6753b14b708c81ac9fbedd8204829b136446b9ed78c4a9795405181cf1afddf")

    def test_evidence_receipts(self):
        for name, receipt in self.assessment["evidenceReceipts"].items():
            path = HERE / name
            self.assertEqual(path.stat().st_size, receipt["bytes"])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), receipt["sha256"])

    def test_sage_semantics_and_provider_delta(self):
        self.assertTrue(all(self.oracle["gates"].values()))
        self.assertEqual(self.oracle["runtime"]["sageVersion"], "10.9")
        self.assertEqual(self.oracle["providerBoundary"]["providerModulesLoadedBySelectedProbe"], [])
        self.assertEqual(self.oracle["cases"]["sizeFourList"]["status"], "returned")
        self.assertEqual(len(self.oracle["cases"]["sizeFourList"]["value"]), 10)
        self.assertEqual(len(self.oracle["cases"]["shape32List"]["value"]), 5)

    def test_independent_cardinality_invariants(self):
        values = self.oracle["cases"]["sizeCardinalities"]["value"]
        self.assertEqual(values[:2], [1, 1])
        for n in range(2, len(values)):
            self.assertEqual(values[n], values[n - 1] + (n - 1) * values[n - 2])
        shapes = self.oracle["cases"]["shapeCardinalities"]["value"]
        self.assertEqual(shapes["[2, 2]"], 2)
        self.assertEqual(shapes["[3, 2, 1]"], 16)
        self.assertEqual(shapes["[]"], 1)

    def test_benchmark_policy_and_resources(self):
        self.assertEqual(self.benchmark["policy"]["warmups"], 2)
        self.assertEqual(self.benchmark["policy"]["samples"], 7)
        self.assertEqual([x["size"] for x in self.benchmark["benchmarks"]], [4, 6, 8, 10, 12])
        self.assertTrue(all(len(x["samplesNanoseconds"]) == 7 for x in self.benchmark["benchmarks"]))
        self.assertLess(self.benchmark["resources"]["maxRssKiB"], 320 * 1024)

    def test_gap_and_closed_package_partition(self):
        self.assertTrue(all(self.audit["gates"].values()))
        self.assertFalse(self.audit["conclusion"]["soundLeafImplementationPossible"])
        selected = {x["id"] for x in self.scope["operations"]}
        covered = [op for package in self.assessment["workPackages"] for op in package["selectedOperationIds"]]
        self.assertEqual(set(covered), selected)
        self.assertEqual(len(covered), len(set(covered)))
        self.assertTrue(all(self.assessment["gates"].values()))
        self.assertEqual(self.assessment["disposition"], "bounded-feasibility")

    def test_package_graph_rejects_cycles(self):
        packages = json.loads(json.dumps(self.assessment["workPackages"]))
        packages[0]["dependsOn"] = [packages[-1]["id"]]
        self.assertFalse(ASSESSMENT_GENERATOR.is_finite_acyclic(packages))
        self.assertTrue(ASSESSMENT_GENERATOR.is_finite_acyclic(self.assessment["workPackages"]))


if __name__ == "__main__":
    unittest.main()
