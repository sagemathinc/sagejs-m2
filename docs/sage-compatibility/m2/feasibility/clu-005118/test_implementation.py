#!/usr/bin/env python3
"""Deterministic evidence gates for the clu-005118 implementation."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

import jsonschema


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


class ImplementationEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scope = json.loads((HERE / "scope.json").read_text())
        cls.oracle = json.loads((HERE / "sage-10.9.json").read_text())
        cls.sage = json.loads((HERE / "sage-measurement.json").read_text())
        cls.sagejs = json.loads((HERE / "sagejs-measurement.json").read_text())
        cls.assessment = json.loads((HERE / "assessment.json").read_text())
        cls.schema = json.loads((HERE / "assessment.schema.json").read_text())

    def test_generators_are_current(self):
        subprocess.run([sys.executable, str(HERE / "generate_scope.py"), "--check"], check=True)
        subprocess.run([sys.executable, str(HERE / "generate_assessment.py"), "--check"], check=True)

    def test_schema_validates_and_is_recursively_closed(self):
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

    def test_exact_selected_operations_and_occurrences_are_covered_once(self):
        selected_operations = {x["operation"]["id"] for x in self.scope["operationBindings"]}
        selected_occurrences = {occ["id"] for x in self.scope["operationBindings"] for occ in x["occurrences"]}
        coverage = self.assessment["operationCoverage"]
        self.assertEqual(len(selected_operations), 15)
        self.assertEqual(len(selected_occurrences), 15)
        self.assertEqual(len(coverage), 15)
        self.assertEqual({x["operationId"] for x in coverage}, selected_operations)
        assigned = [occ for x in coverage for occ in x["occurrenceIds"]]
        self.assertEqual(len(assigned), len(set(assigned)))
        self.assertEqual(set(assigned), selected_occurrences)
        self.assertTrue(all(x["status"] == "implemented-and-differentially-tested" for x in coverage))

    def test_public_source_defines_the_selected_surface(self):
        source_path = ROOT / "src/lib/sage/graphs/pq_trees.py"
        module = ast.parse(source_path.read_text())
        classes = {node.name: node for node in module.body if isinstance(node, ast.ClassDef)}
        functions = {node.name for node in module.body if isinstance(node, ast.FunctionDef)}
        self.assertEqual(set(classes), {"PQ", "P", "Q"})
        self.assertIn("reorder_sets", functions)
        methods = {name: {node.name for node in value.body if isinstance(node, ast.FunctionDef)} for name, value in classes.items()}
        self.assertTrue({"reverse", "flatten", "ordering", "number_of_children", "simplify"}.issubset(methods["PQ"]))
        self.assertTrue({"set_contiguous", "cardinality", "orderings"}.issubset(methods["P"]))
        self.assertTrue({"set_contiguous", "cardinality", "orderings"}.issubset(methods["Q"]))
        subprocess.run([sys.executable, "-m", "py_compile", str(source_path)], check=True)

    def test_oracles_are_independent_and_bounded(self):
        self.assertEqual(self.sage["doctest"]["tests"], 90)
        self.assertEqual(self.sage["doctest"]["status"], "passed")
        invariant = self.oracle["exhaustiveInvariant"]
        self.assertEqual(invariant, {"allMatched": True, "cases": 98, "groundSetSize": 3, "maximumFamilySize": 4, "rejected": 6, "satisfiable": 92})
        self.assertTrue(self.oracle["facts"]["reorder"]["identitySetPreserved"])
        self.assertTrue(self.oracle["facts"]["reorder"]["allValuesContiguous"])

    def test_provider_evidence_is_separated_by_phase(self):
        evidence = self.assessment["providerEvidence"]
        self.assertEqual(evidence["staticClueCount"], 0)
        self.assertEqual(evidence["workflowProviderCallCount"], 0)
        self.assertEqual(evidence["initializationCallsiteCount"], 13)
        self.assertEqual(evidence["initializationCallCount"], 15)
        self.assertTrue(all(x["tracePhase"] == "initialization" for x in evidence["initializationRows"]))
        self.assertEqual({x["providerId"] for x in evidence["initializationRows"]}, {"pari", "singular"})
        self.assertTrue(all(self.sagejs["gates"].values()))

    def test_benchmark_platform_and_resource_envelopes_are_complete(self):
        expected = [8, 16, 32, 64, 128]
        self.assertEqual([x["familySize"] for x in self.sagejs["benchmark"]], expected)
        self.assertTrue(all(len(x["wallNanoseconds"]) == 7 for x in self.sagejs["benchmark"]))
        platform = self.assessment["platformPolicy"]
        self.assertIn("native-Windows-CI", platform["windowsX64"])
        self.assertIn("ordinary Python", platform["fallback"])
        caps = self.assessment["resourceEnvelope"]["integrationCaps"]
        self.assertGreater(caps["peakRamGiB"], 0)
        self.assertGreater(caps["scratchDiskGiB"], 0)
        self.assertGreater(caps["wallSecondsPerBenchmarkCell"], 0)

    def test_remaining_integration_dag_is_finite_and_acyclic(self):
        work = self.assessment["remainingIntegrationWork"]
        graph = {x["id"]: set(x["prerequisites"]) for x in work}
        self.assertEqual(len(graph), 3)
        self.assertTrue(all(dep in graph for deps in graph.values() for dep in deps))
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

    def test_receipts_bind_every_checked_in_input(self):
        for name, receipt in self.assessment["receipts"].items():
            data = (ROOT / receipt["path"]).read_bytes()
            self.assertEqual(len(data), receipt["bytes"], name)
            self.assertEqual(hashlib.sha256(data).hexdigest(), receipt["sha256"], name)


if __name__ == "__main__":
    unittest.main()
