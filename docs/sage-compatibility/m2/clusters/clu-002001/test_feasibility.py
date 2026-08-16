#!/usr/bin/env python3
"""Fail-closed checks for the clu-002001 bounded feasibility result."""

from __future__ import annotations

import json
import hashlib
import subprocess
import sys
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent


def load(name: str):
    return json.loads((HERE / name).read_text())


def digest(name: str) -> str:
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


class InformationSetDecoderFeasibilityTest(unittest.TestCase):
    def test_scope_is_frozen_and_exact(self):
        subprocess.run([sys.executable, HERE / "generate_scope.py", "--check"], check=True)
        scope = load("scope.json")
        self.assertEqual(scope["counts"], {"occurrences": 15, "operations": 15})
        self.assertTrue(all(scope["gates"].values()))
        self.assertEqual(scope["sourceAuthority"]["sourceSha256"], "bca0d7112e303f5cd34a1433693f5c4ff8e22eae263192ef0b205c437ae80692")

    def test_oracle_and_independent_invariants(self):
        oracle = load("sage-10.9-oracle.json")
        self.assertEqual(oracle["authority"]["release"], "Sage 10.9")
        self.assertTrue(all(oracle["independentInvariants"].values()))
        self.assertEqual(oracle["authority"]["captureScriptSha256"], digest("capture_sage_10_9.py"))
        self.assertEqual(sum(len(row) for row in oracle["signatures"].values()), 15)
        self.assertTrue(oracle["selectedSurface"]["LeeBrickellISDAlgorithm"]["calibratedTimeEstimateFinitePositive"])
        self.assertTrue(oracle["selectedSurface"]["LeeBrickellISDAlgorithm"]["isCodeword"])
        self.assertEqual(oracle["selectedSurface"]["LinearCodeInformationSetDecoder"]["knownAlgorithms"], ["Lee-Brickell"])

    def test_benchmark_and_provider_trace_are_bounded(self):
        benchmark = load("benchmark-sage-10.9.json")
        self.assertEqual(benchmark["policy"]["repetitions"], 7)
        self.assertEqual(benchmark["benchmarkScriptSha256"], digest("benchmark_sage_10_9.py"))
        self.assertEqual(benchmark["policy"]["sizes"], [[16, 8], [32, 16], [64, 32]])
        self.assertTrue(all(row["invariantsPassed"] for row in benchmark["rows"]))
        self.assertLess(benchmark["rows"][-1]["maximumNanoseconds"], 1_000_000_000)
        providers = load("provider-measurement.json")
        self.assertTrue(providers["selectedWorkloadPassed"])
        self.assertEqual(providers["traceScriptSha256"], digest("measure_providers.py"))
        self.assertEqual(providers["observedProviderChildProcesses"], [])
        self.assertFalse(providers["inProcessProviderCallsMeasured"])

    def test_assessment_is_schema_valid_and_partitions_all_operations(self):
        assessment = load("assessment.json")
        schema = load("assessment.schema.json")
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(assessment)
        scope_ids = {row["id"] for row in load("scope.json")["operations"]}
        assigned = [item for package in assessment["workPackages"] for item in package["operationIds"]]
        self.assertEqual(set(assigned), scope_ids)
        self.assertEqual(len(assigned), len(set(assigned)), 15)
        self.assertTrue(all(assessment["gates"].values()))

    def test_leaf_rejection_is_current(self):
        audit = load("prerequisite-audit.json")
        observed = subprocess.run([sys.executable, HERE / "audit_prerequisites.py"], check=True, capture_output=True, text=True).stdout
        self.assertEqual(json.loads(observed), audit)
        self.assertFalse(audit["decision"]["leafImplementationSound"])
        self.assertEqual(audit["presentRequiredCanonicalPaths"], [])
        self.assertFalse(audit["packageGraphOwnsSageCoding"])
        self.assertFalse(audit["laneRegistryOwnsSageCoding"])
        self.assertFalse(any(audit["requiredFoundationSymbols"].values()))

    def test_independent_review_accepts_exact_evidence(self):
        review = load("review-receipt.json")
        self.assertEqual(review["decision"], "accepted")
        self.assertEqual(review["disposition"], "bounded-feasibility")
        self.assertEqual(review["reviewedEvidenceCommit"], "178f56c0dcaadded72c9afe7954edafa286adf5e")
        self.assertEqual(review["blockingFindings"], [])
        self.assertEqual(len(review["acceptedLimitations"]), 4)


if __name__ == "__main__":
    unittest.main()
