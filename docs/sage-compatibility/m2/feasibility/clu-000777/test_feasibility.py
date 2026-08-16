#!/usr/bin/env python3
"""Fail-closed checks for the ``clu-000777`` evidence package."""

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


class MatrixPolynomialDenseFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.authority = load("source-authority.json")
        cls.sage = load("sage-10.9.json")
        cls.sagejs = load("sagejs-baseline.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")

    def test_deterministic_generators_are_current(self) -> None:
        for script in ("generate_scope.py", "generate_assessment.py"):
            subprocess.run(
                ["python3", str(HERE / script), "--check"],
                cwd=REPOSITORY,
                check=True,
            )

    def test_exact_generated_schema_rejects_drift(self) -> None:
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        mutated = json.loads(json.dumps(self.assessment))
        mutated["effort"]["derivedTotalImplementerDays"]["high"] += 1
        with self.assertRaises(ValidationError):
            Draft202012Validator(self.schema).validate(mutated)

    def test_all_evidence_receipts_match(self) -> None:
        for row in self.assessment["evidenceReceipts"].values():
            data = (HERE / row["path"]).read_bytes()
            self.assertEqual(len(data), row["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"])

    def test_scope_is_exact_and_workflow_is_only_a_neighbor(self) -> None:
        self.assertEqual(self.scope["clusterId"], "clu-000777")
        self.assertEqual(len(self.scope["selectedMethodNames"]), 15)
        self.assertEqual(
            sum(len(row["occurrences"]) for row in self.scope["operationBindings"]),
            15,
        )
        self.assertFalse(self.scope["workflowScopeFinding"]["selectedSurfaceExercised"])
        self.assertTrue(
            self.scope["pilotWorkflow"]["source"]["doctestName"].endswith(
                ".is_constant"
            )
        )

    def test_exact_sage_source_and_definitions_are_bound(self) -> None:
        self.assertEqual(
            self.authority["source"]["sha256"],
            "b52dd76b9557f2fb822dfa1fb86e648edf60aad4171d87ff1d4ab54efc5a5412",
        )
        self.assertEqual(
            set(self.authority["selectedDefinitions"]),
            set(self.scope["selectedMethodNames"]),
        )
        self.assertEqual(self.authority["allClassMethodCount"], 42)

    def test_lexical_provider_mentions_are_context_bound(self) -> None:
        mentions = self.authority["staticWholeCasMentions"]
        self.assertEqual(len(mentions), 6)
        self.assertEqual([row["provider"] for row in mentions].count("pari"), 2)
        self.assertEqual([row["provider"] for row in mentions].count("singular"), 4)
        self.assertTrue(
            all(
                "sage.libs.pari" in row["text"]
                for row in mentions
                if row["provider"] == "pari"
            )
        )

    def test_sage_oracle_is_five_fresh_complete_runs(self) -> None:
        self.assertEqual(
            self.sage["execution"]["processIsolation"],
            "fresh Sage process per repetition",
        )
        self.assertEqual(len(self.sage["runs"]), 5)
        expected = set(self.scope["selectedMethodNames"])
        for run in self.sage["runs"]:
            self.assertEqual({row["operation"] for row in run["cases"]}, expected)

    def test_sage_semantics_are_stable(self) -> None:
        for operation in self.scope["selectedMethodNames"]:
            hashes = {
                case["resultSha256"]
                for run in self.sage["runs"]
                for case in run["cases"]
                if case["operation"] == operation
            }
            self.assertEqual(len(hashes), 1, operation)

    def test_selected_provider_evidence_is_zero_and_qualified(self) -> None:
        for run in self.sage["runs"]:
            for case in run["cases"]:
                self.assertEqual(case["providerCalls"], {})
                self.assertEqual(case["providerModulesImported"], [])
        qualifier = self.assessment["measuredFacts"]["sageOracle"]["profilingQualifier"]
        self.assertIn("does not expose internal frames", qualifier)

    def test_benchmark_has_stable_size_ladder(self) -> None:
        benchmark = self.assessment["measuredFacts"]["sageOracle"]["benchmark"]
        structural = [row for row in benchmark if row["workload"] == "structural-suite"]
        self.assertEqual([row["size"] for row in structural], [1, 2, 4, 8, 16])
        self.assertTrue(all(row["samples"] == 5 for row in benchmark))
        self.assertTrue(all(row["stableOutputSha256"] for row in benchmark))

    def test_sagejs_representation_blocker_reproduces(self) -> None:
        self.assertEqual(len(self.sagejs["runs"]), 5)
        self.assertEqual(len({row["resultSha256"] for row in self.sagejs["runs"]}), 1)
        for run in self.sagejs["runs"]:
            result = run["result"]
            self.assertEqual(result["moduleImport"]["status"], "missing")
            self.assertEqual(result["construction"]["status"], "failed")
            self.assertTrue(
                all(
                    row["status"] == "failed"
                    for row in result["constructionAttempts"].values()
                )
            )
            self.assertTrue(
                all(
                    row["status"] == "unreachable-without-construction"
                    for row in result["methods"].values()
                )
            )

    def test_work_packages_partition_surface_and_close_dag(self) -> None:
        packages = self.assessment["workPackages"]
        operations = [operation for row in packages for operation in row["operations"]]
        self.assertEqual(len(operations), len(set(operations)))
        self.assertEqual(set(operations), set(self.scope["selectedMethodNames"]))
        ids = {row["id"] for row in packages}
        for row in packages:
            self.assertLessEqual(set(row["dependsOn"]), ids)
            self.assertEqual(row["platformPolicy"]["nativeWindowsX64"], "required")
            self.assertTrue(
                row["platformPolicy"]["dynamicFallback"].startswith("required")
            )

    def test_effort_is_derived_and_finite(self) -> None:
        effort = self.assessment["effort"]
        self.assertEqual(effort["derivedTotalImplementerDays"], {"low": 33, "high": 59})
        self.assertEqual(
            effort["forecastCriticalPathImplementerDays"], {"low": 28, "high": 50}
        )

    def test_every_fail_closed_gate_passes(self) -> None:
        self.assertTrue(all(self.assessment["gates"].values()))


if __name__ == "__main__":
    unittest.main()
