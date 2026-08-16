#!/usr/bin/env python3
"""Deterministic gates for the clu-005784 provider-replacement assessment."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

import jsonschema


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
OPERATION = "op-b9ead101f8e093a92f2e47c2"


class FeasibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scope = json.loads((HERE / "scope.json").read_text())
        cls.measurement = json.loads((HERE / "measurement.json").read_text())
        cls.sagejs = json.loads((HERE / "sagejs-measurement.json").read_text())
        cls.assessment = json.loads((HERE / "assessment.json").read_text())
        cls.schema = json.loads((HERE / "assessment.schema.json").read_text())

    def test_generated_artifacts_are_current(self):
        subprocess.run([sys.executable, str(HERE / "generate_scope.py"), "--check"], check=True)
        subprocess.run([sys.executable, str(HERE / "generate_assessment.py"), "--check"], check=True)

    def test_schema_validates_and_every_object_is_closed(self):
        jsonschema.Draft202012Validator.check_schema(self.schema)
        jsonschema.validate(self.assessment, self.schema)

        def visit(node):
            if not isinstance(node, dict):
                return
            if node.get("type") == "object":
                self.assertIs(node.get("additionalProperties"), False)
                self.assertEqual(set(node["required"]), set(node["properties"]))
            if node.get("type") == "array":
                self.assertIn("minItems", node)
                self.assertIn("maxItems", node)
                self.assertIn("items", node)
            for child in node.values():
                if isinstance(child, dict):
                    visit(child)
                elif isinstance(child, list):
                    for item in child:
                        visit(item)

        visit(self.schema)

    def test_exact_canonical_scope_is_partitioned_once(self):
        binding = self.scope["operationBinding"]
        self.assertEqual(binding["operation"]["id"], OPERATION)
        selected_occurrences = {x["id"] for x in binding["occurrences"]}
        self.assertEqual(len(selected_occurrences), 4)
        self.assertEqual({x["occurrenceId"] for x in binding["assignments"]}, selected_occurrences)
        assigned_operations = [op for package in self.assessment["workPackages"] for op in package["operationIds"]]
        assigned_occurrences = [occ for package in self.assessment["workPackages"] for occ in package["occurrenceIds"]]
        self.assertEqual(assigned_operations, [OPERATION])
        self.assertEqual(len(assigned_occurrences), len(set(assigned_occurrences)))
        self.assertEqual(set(assigned_occurrences), selected_occurrences)
        self.assertTrue(all(self.scope["gates"].values()))

    def test_every_static_clue_preserves_negative_evidence_qualification(self):
        clues = {x["clueId"]: x for x in self.scope["staticHistoricalClues"]}
        resolutions = {x["clueId"]: x for x in self.assessment["historicalProviderResolution"]}
        self.assertEqual(set(clues), set(resolutions))
        self.assertEqual(len(clues), 41)
        selected = [x for x in resolutions.values() if x["line"] == 517]
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["m2Disposition"], "selected-wrapper-provider-boundary-confirmed-by-controlled-proxy")
        self.assertTrue(all(not x["exactStaticLineObserved"] for x in resolutions.values()))
        self.assertTrue(all(x["m1Disposition"] == "unobserved-in-completed-workflow" for x in resolutions.values()))
        neighbors = [x for x in resolutions.values() if x["line"] != 517]
        self.assertEqual(len(neighbors), 40)
        self.assertTrue(all("unreachable" in x["qualifier"] for x in neighbors))

    def test_every_dynamic_pari_callsite_is_resolved_once(self):
        source_ids = {x["callsiteId"] for x in self.scope["dynamicPariCallsites"]}
        resolutions = self.assessment["dynamicProviderResolution"]
        self.assertEqual(len(source_ids), len(resolutions), 24)
        self.assertEqual({x["callsiteId"] for x in resolutions}, source_ids)
        self.assertEqual(sum(x["count"] for x in resolutions if x["tracePhase"] == "workflow"), 66)
        self.assertEqual(sum(x["count"] for x in resolutions if x["tracePhase"] == "initialization"), 11)
        workflow_functions = {x["nativeFunction"] for x in resolutions if x["tracePhase"] == "workflow"}
        self.assertEqual(workflow_functions, {"bitprecision00", "gclone", "gclone_refc", "gcopy", "glength", "gunclone_deep", "hash_GEN", "lfun0", "lfunqf", "qfgaussred0", "simplify"})
        by_function = {x["nativeFunction"]: x for x in resolutions if x["tracePhase"] == "workflow" and x["nativeFunction"] in {"lfun0", "lfunqf", "qfgaussred0"}}
        self.assertEqual({key: value["count"] for key, value in by_function.items()}, {"lfun0": 1, "lfunqf": 1, "qfgaussred0": 1})

    def test_measurements_have_independent_certificates_and_precise_sources(self):
        self.assertTrue(all(self.measurement["gates"].values()))
        self.assertTrue(all(self.sagejs["gates"].values()))
        self.assertEqual(self.measurement["sourceReceipts"]["sageWrapper"]["lineRange"], [501, 517])
        self.assertEqual(self.measurement["sourceReceipts"]["pariAlgorithm"]["lineRange"], [2669, 2711])
        self.assertEqual(self.measurement["sourceReceipts"]["pariAlgorithm"]["function"], "lfunqf")
        self.assertEqual(self.measurement["wrapperBoundary"]["calls"], [{"method": "lfunqf", "matrix": [[4, 3], [3, 8]]}])
        self.assertTrue(all([
            self.measurement["independentCertificates"]["selectedEnumerationMatches"],
            self.measurement["independentCertificates"]["unimodularEquivalentCoefficientsMatch"],
            self.measurement["independentCertificates"]["primitiveScalingCoefficientsMatch"],
            self.measurement["independentCertificates"]["sumOfTwoSquaresFormulaMatches128"],
        ]))
        self.assertIn("parent only", self.measurement["resources"]["qualifier"])

    def test_work_package_dag_is_finite_acyclic_and_closed(self):
        packages = self.assessment["workPackages"]
        self.assertEqual(len(packages), 5)
        graph = {x["id"]: set(x["prerequisitePackageIds"]) for x in packages}
        self.assertTrue(all(dependency in graph for deps in graph.values() for dependency in deps))
        visiting, visited = set(), set()

        def check(node):
            self.assertNotIn(node, visiting)
            if node in visited:
                return
            visiting.add(node)
            for dependency in graph[node]:
                check(dependency)
            visiting.remove(node)
            visited.add(node)

        for node in graph:
            check(node)
        self.assertEqual(visited, set(graph))
        self.assertTrue(self.assessment["packageDag"]["acyclic"])
        for package in packages:
            self.assertEqual(package["platformPolicy"]["windowsX64"], "required-native-Windows-CI; WSL/MSYS2/MinGW excluded")
            self.assertIn("fallback", package["platformPolicy"])
            self.assertGreater(package["resourceEnvelope"]["implementerPersonDays"][0], 0)
            self.assertGreater(package["benchmarkPlan"]["repetitions"], 0)
            self.assertTrue(package["oraclePlan"])
            self.assertTrue(package["exitCriteria"])

    def test_provider_policy_is_fail_closed(self):
        policy = self.assessment["providerPolicy"]
        self.assertFalse(policy["runtimeEligible"])
        self.assertFalse(policy["fallbackEligible"])
        self.assertFalse(policy["optionalProviderEligible"])
        self.assertFalse(policy["requiredTestDependencyEligible"])
        self.assertTrue(policy["offlineOracleEligible"])
        self.assertIn("PARI or CyPari native dependency", policy["forbiddenRuntimePaths"])

    def test_receipts_bind_checked_in_evidence(self):
        for name in ["scopeReceipt", "measurementReceipt", "sagejsMeasurementReceipt"]:
            receipt = self.assessment[name]
            data = (ROOT / receipt["path"]).read_bytes()
            self.assertEqual(len(data), receipt["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), receipt["sha256"])


if __name__ == "__main__":
    unittest.main()
