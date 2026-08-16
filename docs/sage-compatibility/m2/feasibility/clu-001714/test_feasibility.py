#!/usr/bin/env python3
"""Fail-closed tests for ``clu-001714`` feasibility evidence."""

import hashlib
import json
import subprocess
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


class HyperplaneFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scope = json.loads((HERE / "scope.json").read_text())
        cls.authority = json.loads((HERE / "source-authority.json").read_text())
        cls.assessment = json.loads((HERE / "assessment.json").read_text())
        cls.schema = json.loads((HERE / "assessment.schema.json").read_text())
        cls.review = json.loads((HERE / "review-receipt.json").read_text())

    def test_generators_current(self):
        for script in ("generate_scope.py", "generate_assessment.py"):
            subprocess.run(["python3", str(HERE / script), "--check"], cwd=ROOT, check=True)

    def test_exact_scope(self):
        self.assertEqual(len(self.scope["selectedPublicNames"]), 27)
        self.assertEqual(sum(len(x["occurrences"]) for x in self.scope["operationBindings"]), 27)
        self.assertEqual(self.scope["clueSummary"], {"total": 3, "byProvider": {"singular": 3}})

    def test_source_authority(self):
        self.assertEqual(len(self.authority["files"]), 5)
        self.assertEqual(set(self.authority["selectedDefinitions"]), set(self.scope["selectedPublicNames"]))
        self.assertTrue(all(self.authority["gates"].values()))

    def test_receipts(self):
        for row in self.assessment["evidenceReceipts"].values():
            data = (HERE / row["path"]).read_bytes()
            self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (row["bytes"], row["sha256"]))

    def test_packages_partition_surface(self):
        operations = [n for p in self.assessment["workPackages"] for n in p["operations"]]
        self.assertEqual(len(operations), len(set(operations)))
        self.assertEqual(set(operations), set(self.scope["selectedPublicNames"]))
        self.assertEqual(self.assessment["effort"]["derivedTotalImplementerDays"], {"low": 39, "high": 71})

    def test_closed_schema_and_gates(self):
        Draft202012Validator(self.schema).validate(self.assessment)
        mutated = json.loads(json.dumps(self.assessment)); mutated["extra"] = True
        with self.assertRaises(ValidationError): Draft202012Validator(self.schema).validate(mutated)
        self.assertTrue(all(self.assessment["gates"].values()))

    def test_independent_review(self):
        self.assertEqual(self.review["decision"], "approved")
        self.assertEqual(self.review["reviewedCommit"], "2e871111c5d90d2690f27d2e0ef236c74009b622")
        self.assertFalse(self.review["blockers"])


if __name__ == "__main__": unittest.main()
