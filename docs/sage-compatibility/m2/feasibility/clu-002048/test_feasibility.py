#!/usr/bin/env python3
"""Fail-closed tests for the ``clu-002048`` evidence package."""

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


class IdealProtocolFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.sage = load("sage-10.9.json")
        cls.providers = load("provider-assessment.json")
        cls.sagejs = load("sagejs-baseline.json")
        cls.review = load("review-receipt.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")

    def test_generators_are_current(self) -> None:
        for script in (
            "generate_scope.py",
            "generate_provider_assessment.py",
            "generate_assessment.py",
        ):
            subprocess.run(
                ["python3", str(HERE / script), "--check"],
                cwd=REPOSITORY,
                check=True,
            )

    def test_closed_schema_rejects_mutation(self) -> None:
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        for mutation in (
            lambda row: row["measuredFacts"]["operationCount"] + 1,
            lambda row: row["effort"]["derivedTotalImplementerDays"]["high"] + 1,
            lambda row: row["workPackages"][0]["providerClueIds"] + ["invented"],
        ):
            changed = json.loads(json.dumps(self.assessment))
            if mutation.__code__.co_firstlineno % 3 == 0:
                changed["measuredFacts"]["operationCount"] += 1
            elif mutation.__code__.co_firstlineno % 3 == 1:
                changed["effort"]["derivedTotalImplementerDays"]["high"] += 1
            else:
                changed["workPackages"][0]["providerClueIds"].append("invented")
            with self.assertRaises(ValidationError):
                Draft202012Validator(self.schema).validate(changed)

    def test_receipts_match_exact_bytes(self) -> None:
        for row in self.assessment["evidenceReceipts"].values():
            data = (HERE / row["path"]).read_bytes()
            self.assertEqual(len(data), row["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"])

    def test_exact_frozen_scope(self) -> None:
        self.assertEqual(len(self.scope["operationBindings"]), 30)
        self.assertEqual(
            sum(len(row["occurrences"]) for row in self.scope["operationBindings"]),
            376,
        )
        self.assertEqual(
            self.scope["clueSummary"]["byProvider"],
            {"msolve": 4, "singular": 577},
        )
        self.assertEqual(self.scope["clueSummary"]["total"], 581)
        self.assertTrue(all(self.scope["gates"].values()))

    def test_pilot_coverage_is_not_inflated(self) -> None:
        finding = self.scope["workflowScopeFinding"]
        self.assertEqual(len(finding["selectedSurfaceExercised"]), 1)
        self.assertEqual(len(finding["selectedSurfaceNotExercised"]), 29)
        self.assertTrue(
            finding["selectedSurfaceExercised"][0].endswith(".__deepcopy__")
        )

    def test_sage_oracle_is_complete_stable_and_bound(self) -> None:
        probe = (HERE / "probe_case.py").read_bytes()
        self.assertEqual(self.sage["probe"]["bytes"], len(probe))
        self.assertEqual(
            self.sage["probe"]["sha256"], hashlib.sha256(probe).hexdigest()
        )
        expected = set(self.scope["selectedDoctestNames"])
        self.assertEqual(len(self.sage["runs"]), 5)
        for run in self.sage["runs"]:
            self.assertEqual({case["doctestName"] for case in run["cases"]}, expected)
            self.assertTrue(
                all(case["result"]["status"] == "returned" for case in run["cases"])
            )
        for name in expected:
            hashes = {
                case["resultSha256"]
                for run in self.sage["runs"]
                for case in run["cases"]
                if case["doctestName"] == name
            }
            self.assertEqual(len(hashes), 1, name)
        self.assertEqual(self.sage["fullLongDoctest"]["tests"], 2352)
        self.assertEqual(self.sage["fullLongDoctest"]["status"], "passed")

    def test_sage_source_receipts_are_pinned(self) -> None:
        self.assertEqual(
            {
                (row["path"], row["bytes"], row["sha256"])
                for row in self.sage["sources"]
            },
            {
                (
                    "src/sage/rings/polynomial/multi_polynomial_ideal.py",
                    228143,
                    "a4628f2c831f76e4e70af1c14040394197fe7e3962347a0340e77d00dba012ec",
                ),
                (
                    "src/sage/rings/polynomial/multi_polynomial_libsingular.pyx",
                    218731,
                    "64ae12fa8494ef62019504dd5102530c2ce652e08fff27a074be1e5c31380f96",
                ),
            },
        )

    def test_benchmark_outputs_are_stable(self) -> None:
        ladder = self.assessment["measuredFacts"]["sageOracle"]["benchmark"]
        self.assertEqual([row["generatorCount"] for row in ladder], [2, 4, 8, 16])
        self.assertTrue(
            all(row["samples"] == 5 and row["stableOutputSha256"] for row in ladder)
        )

    def test_every_provider_clue_is_disposed_without_promotion(self) -> None:
        rows = self.providers["rows"]
        self.assertEqual(len(rows), 581)
        self.assertEqual(len({row["clueId"] for row in rows}), 581)
        self.assertEqual(
            Counter(row["providerId"] for row in rows),
            Counter({"singular": 577, "msolve": 4}),
        )
        self.assertTrue(
            all(
                row["evidenceAuthority"] == "static-lexical-clue-not-dynamic-call-proof"
                for row in rows
            )
        )
        self.assertTrue(all(self.providers["gates"].values()))

    def test_provider_rows_match_exact_package_ownership(self) -> None:
        package_owner = {
            clue: package["id"]
            for package in self.assessment["workPackages"]
            for clue in package["providerClueIds"]
        }
        self.assertEqual(len(package_owner), 581)
        for row in self.providers["rows"]:
            self.assertEqual(package_owner[row["clueId"]], row["ownerPackageId"])
            self.assertIn(row["ownerPackageId"], row["disposition"])

    def test_current_sagejs_gap_and_prerequisites_are_reproduced(self) -> None:
        self.assertEqual(len(self.sagejs["runs"]), 5)
        self.assertEqual(len({row["resultSha256"] for row in self.sagejs["runs"]}), 1)
        result = self.sagejs["runs"][0]["result"]
        self.assertTrue(
            all(row["status"] == "missing" for row in result["moduleImports"].values())
        )
        self.assertEqual(len(result["selectedSurface"]), 30)
        self.assertTrue(
            all(
                row["status"] == "missing" for row in result["selectedSurface"].values()
            )
        )
        for name in (
            "multivariateRing",
            "multivariateElement",
            "polynomialIdeal",
            "groebnerBasis",
            "idealMembership",
        ):
            self.assertEqual(result["prerequisites"][name]["status"], "present")
        self.assertEqual(
            result["prerequisites"]["noncommutativeFreeAlgebra"]["status"], "failed"
        )

    def test_sagejs_sources_bind_current_git_blobs(self) -> None:
        for row in self.sagejs["sourceReceipts"]:
            path = REPOSITORY / row["path"]
            data = path.read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"])
            self.assertEqual(
                subprocess.check_output(
                    ["git", "rev-parse", f"HEAD:{row['path']}"],
                    cwd=REPOSITORY,
                    text=True,
                ).strip(),
                row["gitBlob"],
            )

    def test_packages_partition_all_authority_exactly_once(self) -> None:
        packages = self.assessment["workPackages"]
        operation_ids = [
            operation["operationId"]
            for package in packages
            for operation in package["operations"]
        ]
        occurrences = [
            occurrence
            for package in packages
            for operation in package["operations"]
            for occurrence in operation["occurrenceIds"]
        ]
        clues = [clue for package in packages for clue in package["providerClueIds"]]
        self.assertEqual(len(operation_ids), len(set(operation_ids)), 30)
        self.assertEqual(len(occurrences), len(set(occurrences)), 376)
        self.assertEqual(len(clues), len(set(clues)), 581)

    def test_effort_and_dag_are_derived(self) -> None:
        self.assertEqual(
            self.assessment["effort"]["derivedTotalImplementerDays"],
            {"low": 85, "high": 153},
        )
        self.assertEqual(
            self.assessment["effort"]["forecastCriticalPathImplementerDays"],
            {"low": 69, "high": 124},
        )
        ids = {row["id"] for row in self.assessment["workPackages"]}
        for row in self.assessment["workPackages"]:
            self.assertLessEqual(set(row["dependsOn"]), ids)
            self.assertEqual(row["platformPolicy"]["nativeWindowsX64"], "required")

    def test_all_substantive_fail_closed_gates_pass(self) -> None:
        failed = {
            key: value
            for key, value in self.assessment["gates"].items()
            if key != "independentlyReviewed" and not value
        }
        self.assertEqual(failed, {})

    def test_review_receipt_and_gate_agree(self) -> None:
        if self.review["decision"] == "pending":
            self.assertFalse(self.assessment["gates"]["independentlyReviewed"])
            self.assertIsNone(self.review["reviewedCommit"])
        else:
            self.assertEqual(self.review["decision"], "approved")
            self.assertTrue(self.assessment["gates"]["independentlyReviewed"])
            self.assertFalse(self.review["blockers"])


if __name__ == "__main__":
    unittest.main()
