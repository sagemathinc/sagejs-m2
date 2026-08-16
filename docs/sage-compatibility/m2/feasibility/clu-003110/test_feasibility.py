#!/usr/bin/env python3
"""Fail-closed checks for the clu-003110 bounded-feasibility evidence."""

from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]


def load(name: str):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


class FeasibilityEvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")

    def test_deterministic_generators_are_current(self) -> None:
        for script in ("generate_scope.py", "generate_assessment.py"):
            subprocess.run(
                ["python3", str(HERE / script), "--check"],
                cwd=REPOSITORY,
                check=True,
            )

    def test_exact_schema_accepts_only_current_assessment(self) -> None:
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        mutated = json.loads(json.dumps(self.assessment))
        mutated["measuredFacts"]["providerCalls"]["pari"] -= 1
        with self.assertRaises(ValidationError):
            Draft202012Validator(self.schema).validate(mutated)

    def test_receipts_match(self) -> None:
        for row in self.assessment["evidenceReceipts"].values():
            path = HERE / row["path"]
            data = path.read_bytes()
            self.assertEqual(len(data), row["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"])

    def test_scope_is_exact(self) -> None:
        self.assertEqual(
            self.assessment["artifactKind"],
            "sagejs-m2-bounded-feasibility-assessment",
        )
        self.assertEqual(self.scope["counts"]["operations"], 17)
        self.assertEqual(self.scope["counts"]["occurrences"], 17)
        self.assertEqual(self.scope["counts"]["staticClues"], 58)
        self.assertEqual(
            self.scope["counts"]["staticCluesByProvider"],
            {"flint": 3, "fplll": 26, "gmp": 2, "linbox": 1, "ntl": 8, "pari": 15, "singular": 3},
        )

    def test_operation_partition_and_package_graph(self) -> None:
        expected = {
            row["publicName"].rsplit(".", 1)[-1] for row in self.scope["operations"]
        }
        packages = self.assessment["workPackages"]
        observed = {operation for row in packages for operation in row["operations"]}
        self.assertEqual(expected, observed)
        ids = {row["id"] for row in packages}
        for row in packages:
            self.assertLessEqual(set(row["dependsOn"]), ids)
            self.assertEqual(row["platformPolicy"]["nativeWindowsX64"], "required")
            self.assertTrue(row["platformPolicy"]["dynamicFallback"].startswith("required"))

    def test_all_pre_review_gates_pass(self) -> None:
        gates = self.assessment["gates"]
        self.assertFalse(gates["reviewedDispositionCandidate"])
        self.assertTrue(all(value for key, value in gates.items() if key != "reviewedDispositionCandidate"))


if __name__ == "__main__":
    unittest.main()
