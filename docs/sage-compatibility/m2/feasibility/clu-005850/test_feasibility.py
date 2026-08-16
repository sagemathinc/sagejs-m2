#!/usr/bin/env python3
"""Fail-closed checks for the ``clu-005850`` evidence package."""

from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]


def load(name: str):
    return json.loads((HERE / name).read_text())


class GenericPolynomialContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.authority = load("source-authority.json")
        cls.sage = load("sage-10.9.json")
        cls.providers = load("provider-measurement.json")
        cls.sagejs = load("sagejs-baseline.json")
        cls.review = load("review-receipt.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")

    def test_generators_are_current(self) -> None:
        for script in ("generate_scope.py", "generate_assessment.py"):
            subprocess.run(
                ["python3", str(HERE / script), "--check"], cwd=REPOSITORY, check=True
            )

    def test_closed_schema_rejects_drift(self) -> None:
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        mutated = json.loads(json.dumps(self.assessment))
        mutated["effort"]["derivedTotalImplementerDays"]["high"] += 1
        with self.assertRaises(ValidationError):
            Draft202012Validator(self.schema).validate(mutated)

    def test_receipts_match(self) -> None:
        for row in self.assessment["evidenceReceipts"].values():
            data = (HERE / row["path"]).read_bytes()
            self.assertEqual(len(data), row["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"])

    def test_exact_frozen_scope(self) -> None:
        self.assertEqual(len(self.scope["selectedPublicNames"]), 29)
        self.assertEqual(
            sum(len(row["occurrences"]) for row in self.scope["operationBindings"]), 29
        )
        self.assertEqual(self.scope["clueSummary"]["total"], 579)
        self.assertEqual(
            self.scope["clueSummary"]["byProvider"],
            {"gap": 2, "pari": 6, "singular": 571},
        )

    def test_pilot_is_neighbor_only(self) -> None:
        self.assertFalse(self.scope["workflowScopeFinding"]["selectedSurfaceExercised"])
        self.assertTrue(
            self.scope["workflowScopeFinding"]["neighborOperation"].endswith(
                ".__deepcopy__"
            )
        )

    def test_exact_source_boundaries(self) -> None:
        self.assertEqual(len(self.authority["files"]), 8)
        self.assertEqual(
            set(self.authority["selectedDefinitions"]),
            set(self.scope["selectedPublicNames"]),
        )
        alias = self.authority["specialBindings"][
            "sage.rings.polynomial.multi_polynomial_element.MPolynomial_polydict.is_generator"
        ]
        self.assertEqual(alias["target"], "MPolynomial_polydict.is_gen")

    def test_all_static_clues_are_disposed(self) -> None:
        facts = self.assessment["measuredFacts"]["staticClues"]
        self.assertEqual(facts["insideSelectedDefinitions"], 58)
        self.assertEqual(facts["insideSelectedDefinitionsByProvider"], {"singular": 58})
        self.assertEqual(facts["moduleNeighborOnly"], 521)

    def test_sage_oracle_is_complete_and_stable(self) -> None:
        self.assertEqual(len(self.sage["runs"]), 5)
        expected = set(self.scope["selectedPublicNames"])
        for run in self.sage["runs"]:
            self.assertEqual({row["publicName"] for row in run["cases"]}, expected)
        for name in expected:
            hashes = {
                row["resultSha256"]
                for run in self.sage["runs"]
                for row in run["cases"]
                if row["publicName"] == name
            }
            self.assertEqual(len(hashes), 1, name)

    def test_benchmark_size_ladder_is_stable(self) -> None:
        benchmark = self.assessment["measuredFacts"]["sageOracle"]["benchmark"]
        self.assertEqual(len(benchmark), 8)
        for implementation in ("polydict", "libsingular"):
            self.assertEqual(
                [
                    row["terms"]
                    for row in benchmark
                    if row["implementation"] == implementation
                ],
                [8, 32, 128, 512],
            )
        self.assertTrue(
            all(row["samples"] == 5 and row["stableOutputSha256"] for row in benchmark)
        )

    def test_provider_trace_is_exact(self) -> None:
        self.assertEqual(len(self.providers["results"]), 29)
        totals = Counter()
        for row in self.providers["results"]:
            totals.update(row["providerCalls"])
        self.assertEqual(
            dict(sorted(totals.items())),
            {"gmp": 1859, "mpfr": 2116, "ntl": 130, "singular": 13},
        )

    def test_sagejs_gap_reproduces_on_built_runtime(self) -> None:
        self.assertEqual(len(self.sagejs["runs"]), 5)
        self.assertEqual(len({row["resultSha256"] for row in self.sagejs["runs"]}), 1)
        result = self.sagejs["runs"][0]["result"]
        self.assertTrue(
            all(row["status"] == "missing" for row in result["moduleImports"].values())
        )
        self.assertTrue(
            all(
                row["status"] == "missing" for row in result["selectedSurface"].values()
            )
        )
        self.assertEqual(
            result["multivariateConstruction"]["namesList"]["status"], "present"
        )
        self.assertEqual(
            sum(
                row["status"] == "present"
                for row in result["unifiedMultivariate"].values()
            ),
            1,
        )

    def test_packages_partition_operations_and_close_dag(self) -> None:
        packages = self.assessment["workPackages"]
        operations = [operation for row in packages for operation in row["operations"]]
        self.assertEqual(len(operations), len(set(operations)))
        self.assertEqual(set(operations), set(self.scope["selectedPublicNames"]))
        ids = {row["id"] for row in packages}
        for row in packages:
            self.assertLessEqual(set(row["dependsOn"]), ids)
            self.assertEqual(row["platformPolicy"]["nativeWindowsX64"], "required")

    def test_effort_is_derived(self) -> None:
        self.assertEqual(
            self.assessment["effort"]["derivedTotalImplementerDays"],
            {"low": 38, "high": 67},
        )
        self.assertEqual(
            self.assessment["effort"]["forecastCriticalPathImplementerDays"],
            {"low": 29, "high": 51},
        )

    def test_all_fail_closed_gates_pass(self) -> None:
        self.assertTrue(all(self.assessment["gates"].values()))

    def test_independent_review_is_bound_to_candidate(self) -> None:
        self.assertEqual(self.review["decision"], "approved")
        self.assertEqual(
            self.review["reviewedCommit"],
            "e26297913cced99d0b69bfb39f09c75870cd6528",
        )
        self.assertFalse(self.review["blockers"])


if __name__ == "__main__":
    unittest.main()
