#!/usr/bin/env python3
"""Deterministic gates for the ``clu-000075`` feasibility record."""

from __future__ import annotations

import importlib.util
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scope_generator = load_module("clu_000075_scope", HERE / "generate_scope.py")


class ScopeTests(unittest.TestCase):
    def test_scope_is_current(self):
        subprocess.run(
            [sys.executable, str(HERE / "generate_scope.py"), "--check"],
            check=True,
        )

    def test_scope_binds_every_selected_operation_and_occurrence(self):
        scope = json.loads((HERE / "scope.json").read_text(encoding="utf-8"))
        self.assertEqual(scope["clusterId"], "clu-000075")
        self.assertEqual(len(scope["operationBindings"]), 20)
        self.assertEqual(
            sum(len(row["occurrences"]) for row in scope["operationBindings"]),
            20,
        )
        self.assertEqual(len(scope["staticHistoricalClues"]), 9)
        self.assertTrue(all(scope["gates"].values()))
        self.assertEqual(
            {row["providerId"] for row in scope["staticHistoricalClues"]},
            {"maxima"},
        )

    def test_neighbor_workflow_is_not_misrepresented_as_operation_coverage(self):
        scope = json.loads((HERE / "scope.json").read_text(encoding="utf-8"))
        workflow = scope["workflow"]
        self.assertEqual(workflow["coverageKind"], "historical-clue-neighbor")
        self.assertEqual(workflow["source"]["doctestName"], "sage.calculus.calculus.minpoly")
        operation_names = {
            row["operation"]["publicName"] for row in scope["operationBindings"]
        }
        self.assertEqual(len(operation_names), 20)
        self.assertIn("sage.calculus.calculus.minpoly", operation_names)
        self.assertNotEqual(len(workflow["source"]["statements"]), len(operation_names))


class AssessmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scope = json.loads((HERE / "scope.json").read_text(encoding="utf-8"))
        cls.measurement = json.loads(
            (HERE / "measurement.json").read_text(encoding="utf-8")
        )
        cls.sagejs = json.loads(
            (HERE / "sagejs-measurement.json").read_text(encoding="utf-8")
        )
        cls.schema = json.loads(
            (HERE / "assessment.schema.json").read_text(encoding="utf-8")
        )
        cls.assessment = json.loads(
            (HERE / "assessment.json").read_text(encoding="utf-8")
        )

    def test_assessment_matches_strict_top_level_schema(self):
        self.assertEqual(
            set(self.assessment), set(self.schema["required"])
        )
        self.assertEqual(self.assessment["schemaVersion"], 1)
        self.assertEqual(
            self.assessment["assessmentContract"],
            "sagejs-m2-bounded-feasibility-v1",
        )
        self.assertEqual(
            self.assessment["dispositionCandidate"], "bounded-feasibility"
        )
        self.assertEqual(
            set(self.assessment["gates"]),
            set(self.schema["properties"]["gates"]["required"]),
        )
        self.assertTrue(all(self.assessment["gates"].values()))

    def test_receipts_bind_the_checked_in_evidence(self):
        for key in (
            "scopeReceipt",
            "measurementReceipt",
            "sagejsMeasurementReceipt",
        ):
            receipt = self.assessment[key]
            path = HERE.parents[4] / receipt["path"]
            data = path.read_bytes()
            self.assertEqual(len(data), receipt["bytes"], key)
            self.assertEqual(hashlib.sha256(data).hexdigest(), receipt["sha256"], key)

    def test_operation_partition_is_exact_and_finite(self):
        selected = {
            row["operation"]["id"] for row in self.scope["operationBindings"]
        }
        assigned = [
            operation_id
            for package in self.assessment["workPackages"]
            for operation_id in package["operationIds"]
        ]
        self.assertEqual(len(self.assessment["workPackages"]), 8)
        self.assertEqual(len(assigned), len(set(assigned)))
        self.assertEqual(set(assigned), selected)
        selected_occurrences = {
            occurrence["id"]
            for binding in self.scope["operationBindings"]
            for occurrence in binding["occurrences"]
        }
        assigned_occurrences = [
            occurrence_id
            for package in self.assessment["workPackages"]
            for occurrence_id in package["occurrenceIds"]
        ]
        self.assertEqual(len(assigned_occurrences), len(set(assigned_occurrences)))
        self.assertEqual(set(assigned_occurrences), selected_occurrences)
        package_ids = {package["id"] for package in self.assessment["workPackages"]}
        external_ids = {
            receipt["id"]
            for receipt in self.assessment["semanticBoundary"][
                "externalPrerequisiteReceipts"
            ]
        }
        for package in self.assessment["workPackages"]:
            low, high = package["effortBandPersonDays"]
            self.assertGreater(low, 0)
            self.assertGreaterEqual(high, low)
            self.assertTrue(
                set(package["prerequisitePackageIds"]).issubset(package_ids)
            )
            self.assertTrue(
                set(package["externalPrerequisiteReceiptIds"]).issubset(
                    external_ids
                )
            )
            self.assertTrue(package["benchmarkPlan"])
            self.assertTrue(package["oraclePlan"])
            self.assertIn("Windows", package["platformPolicy"])
            self.assertIn("Planning cap:", package["resourceEnvelope"])
            self.assertTrue(package["exit"])

    def test_every_maxima_clue_has_forced_branch_evidence(self):
        selected = {row["clueId"] for row in self.scope["staticHistoricalClues"]}
        resolutions = self.assessment["historicalProviderResolution"]
        self.assertEqual({row["clueId"] for row in resolutions}, selected)
        self.assertEqual(len(resolutions), 9)
        self.assertTrue(all(row["disposition"] == "observed" for row in resolutions))
        measured_probes = {
            row["caseId"]
            for row in self.measurement["cases"]
            if row["workerMode"] == "probe"
        }
        for resolution in resolutions:
            self.assertTrue(resolution["probeIds"])
            self.assertTrue(set(resolution["probeIds"]).issubset(measured_probes))
            self.assertFalse(resolution["exactStaticLineObserved"])
            self.assertEqual(
                resolution["observationQualifier"],
                "forced-source-branch-and-module-boundary-observed-not-line-profiled",
            )
        expected_probes_by_line = {
            430: "probe-maxima-symbolic-sum",
            637: "probe-maxima-symbolic-sum",
            900: "probe-maxima-symbolic-product",
            1596: "probe-maxima-limit",
            1598: "probe-maxima-limit-plus",
            1600: "probe-maxima-limit-minus",
            1603: "probe-maxima-limit-taylor",
            1605: "probe-maxima-limit-taylor-plus",
            1607: "probe-maxima-limit-taylor-minus",
        }
        self.assertEqual(
            {
                row["line"]: row["probeIds"][0]
                for row in resolutions
            },
            expected_probes_by_line,
        )

    def test_timeout_is_separated_from_the_real_provider_blocker(self):
        by_case = {row["caseId"]: row for row in self.measurement["cases"]}
        unprofiled = by_case["exact-workflow-unprofiled"]
        profiled = by_case["exact-workflow-legacy-profile"]
        self.assertEqual(unprofiled["status"], "passed")
        self.assertEqual(profiled["status"], "hard-timeout")
        self.assertEqual(
            sum(row["event"] == "statement-result" for row in unprofiled["checkpoints"]),
            len(self.scope["workflow"]["source"]["statements"]),
        )
        self.assertEqual(
            sum(row["event"] == "statement-result" for row in profiled["checkpoints"]),
            0,
        )
        default_probes = [
            row
            for row in self.measurement["cases"]
            if row["workerMode"] == "probe"
            and row["probe"].startswith("maxima-")
        ]
        self.assertEqual(len(default_probes), 12)
        self.assertTrue(all(row["status"] == "passed" for row in default_probes))
        self.assertTrue(all(not row["maximaProcessExecuted"] for row in default_probes))
        for row in default_probes:
            result = next(
                item for item in row["checkpoints"] if item["event"] == "probe-result"
            )
            self.assertIn("sage.interfaces.maxima_lib", result["maximaModulesImported"])

    def test_sagejs_gap_is_dynamic_and_provider_policy_fails_closed(self):
        self.assertTrue(all(self.sagejs["gates"].values()))
        globals_present = {
            row["id"].removeprefix("global-")
            for row in self.sagejs["probes"]
            if row["id"].startswith("global-") and row["status"] == "passed"
        }
        self.assertEqual(globals_present, {"inverse_laplace", "limit"})
        policy = self.assessment["providerPolicy"]
        self.assertFalse(policy["runtimeEligible"])
        self.assertFalse(policy["fallbackEligible"])
        self.assertFalse(policy["optionalProviderEligible"])
        self.assertFalse(policy["requiredTestDependencyEligible"])


if __name__ == "__main__":
    unittest.main()
