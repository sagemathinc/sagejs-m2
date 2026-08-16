#!/usr/bin/env python3
"""Fail-closed checks for the clu-002178 feasibility evidence."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent


def load(name):
    return json.loads((HERE / name).read_text())


def digest(name):
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


class RiemannFeasibilityTest(unittest.TestCase):
    def test_scope_exact(self):
        subprocess.run([sys.executable, HERE / "generate_scope.py", "--check"], check=True)
        scope = load("scope.json")
        self.assertEqual(scope["counts"], {"operations": 15, "occurrences": 15})
        self.assertTrue(all(scope["gates"].values()))

    def test_oracle_complete_and_bound(self):
        oracle = load("sage-10.9-oracle.json")
        expected = {
            row["publicName"].removeprefix("sage.calculus.riemann.")
            for row in load("scope.json")["operations"]
        }
        self.assertEqual(set(oracle["signatures"]), expected)
        self.assertTrue(all(oracle["independentInvariants"].values()))
        self.assertEqual(oracle["authority"]["captureScriptSha256"], digest("capture_sage_10_9.py"))

    def test_benchmark_and_provider_qualified(self):
        benchmark = load("benchmark-sage-10.9.json")
        self.assertEqual(benchmark["benchmarkScriptSha256"], digest("benchmark_sage_10_9.py"))
        self.assertEqual(benchmark["policy"]["sizes"], [8, 16, 32, 64])
        self.assertTrue(all(row["invariantPassed"] for row in benchmark["rows"]))
        provider = load("provider-measurement.json")
        self.assertEqual(provider["traceScriptSha256"], digest("measure_providers.py"))
        self.assertFalse(provider["inProcessProviderCallsMeasured"])
        self.assertEqual(provider["selectedWorkloadChildProcesses"], [])
        self.assertEqual(provider["observedProviderChildProcesses"], [])

    def test_prerequisite_audit_is_current(self):
        observed = subprocess.run([sys.executable, HERE / "audit_prerequisites.py"], check=True,
                                  capture_output=True, text=True).stdout
        self.assertEqual(json.loads(observed), load("prerequisite-audit.json"))
        self.assertFalse(load("prerequisite-audit.json")["decision"]["leafImplementationSound"])

    def test_assessment_generated_schema_and_gates(self):
        subprocess.run([sys.executable, HERE / "generate_assessment.py", "--check"], check=True)
        assessment, schema = load("assessment.json"), load("assessment.schema.json")
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(assessment)
        self.assertTrue(all(assessment["gates"].values()))


if __name__ == "__main__":
    unittest.main()
