#!/usr/bin/env python3
"""Fail-closed tests for clu-000409 bounded-feasibility evidence."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent


def load(name: str) -> dict:
    return json.loads((HERE / name).read_text())


def digest(name: str) -> str:
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


class PadicGenericFeasibilityTest(unittest.TestCase):
    def test_exact_scope_and_every_provider_row(self):
        subprocess.run([sys.executable, HERE / "generate_scope.py", "--check"], check=True)
        subprocess.run([sys.executable, HERE / "generate_provider_clues.py", "--check"], check=True)
        scope = load("scope.json")
        clues = load("provider-clues.json")
        self.assertEqual(scope["counts"], {"operations": 30, "occurrences": 336})
        self.assertTrue(all(scope["gates"].values()))
        self.assertEqual(len(clues["rows"]), 4)
        self.assertEqual({row["rowNumber"] for row in clues["rows"]}, {4644, 4645, 4646, 4647})
        self.assertEqual(len({row["clue"]["clueId"] for row in clues["rows"]}), 4)
        self.assertTrue(all(clues["gates"].values()))

    def test_sage_oracle_hashes_coverage_and_invariants(self):
        scope = load("scope.json")
        oracle = load("sage-10.9-oracle.json")
        self.assertEqual(oracle["authority"]["captureScriptSha256"], digest("capture_sage_10_9.py"))
        self.assertEqual(oracle["authority"]["frozenSources"]["padic_generic"]["sha256"], scope["sourceAuthority"]["files"]["src/sage/rings/padics/padic_generic.py"])
        self.assertEqual(oracle["authority"]["frozenSources"]["padic_generic_element"]["sha256"], scope["sourceAuthority"]["files"]["src/sage/rings/padics/padic_generic_element.pyx"])
        self.assertEqual(set(oracle["operationCoverage"]), {row["id"] for row in scope["operations"]})
        self.assertTrue(all("directWitness" in row and row["linkedInvariant"] for row in oracle["operationCoverage"].values()))
        self.assertEqual(set(oracle["selectedCallables"]), {row["owner"] for row in scope["operations"]})
        self.assertTrue(all(oracle["independentInvariants"].values()))
        self.assertEqual(set(oracle["authority"]["installedModules"]), {"padic_generic", "padic_generic_element"})

    def test_provider_benchmark_and_platform_bounds(self):
        provider = load("provider-measurement.json")
        self.assertEqual(provider["traceScriptSha256"], digest("measure_providers.py"))
        self.assertTrue(provider["selectedWorkloadPassed"])
        self.assertFalse(provider["inProcessNativeCallsMeasured"])
        self.assertEqual(provider["selectedWorkloadChildren"], [])
        self.assertIn("not attributed", provider["conclusion"])

        benchmark = load("benchmark-sage-10.9.json")
        self.assertEqual(benchmark["benchmarkScriptSha256"], digest("benchmark_sage_10_9.py"))
        self.assertEqual(benchmark["enforcedEnvelope"]["runnerScriptSha256"], digest("run_benchmark.py"))
        self.assertTrue(benchmark["enforcedEnvelope"]["enforced"])
        self.assertEqual(benchmark["enforcedEnvelope"]["timeoutSeconds"], 120)
        self.assertEqual(len(benchmark["rows"]), 12)
        self.assertTrue(all(len(row["samplesNanoseconds"]) == 5 and row["invariantsPassed"] for row in benchmark["rows"]))
        self.assertLess(benchmark["peakResidentSetKiB"] * 1024, benchmark["enforcedEnvelope"]["addressSpaceLimitBytes"])

        platform = load("platform-resources.json")
        self.assertEqual(platform["scriptSha256"], digest("capture_platform.py"))
        self.assertEqual(platform["evidenceCoverage"]["linuxX64"], "measured")
        self.assertEqual(list(platform["evidenceCoverage"].values()).count("measured"), 1)
        for key in ("externalRuntimeDependencies", "externalProviderFallbacks", "rawGmpApiDependencies"):
            self.assertEqual(platform["implementationPolicy"][key], [])

    def test_prerequisites_closed_packages_partition_dag_and_bounds(self):
        observed = json.loads(subprocess.run([sys.executable, HERE / "audit_prerequisites.py"], check=True, capture_output=True, text=True).stdout)
        self.assertEqual(observed, load("prerequisite-audit.json"))
        self.assertEqual(observed["selectedApiCount"], 30)
        self.assertFalse(observed["decision"]["leafImplementationSound"])
        subprocess.run([sys.executable, HERE / "generate_assessment.py", "--check"], check=True)
        assessment = load("assessment.json")
        schema = load("assessment.schema.json")
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(assessment)
        scope_ids = {row["id"] for row in load("scope.json")["operations"]}
        assigned = [item for package in assessment["workPackages"] for item in package["operationIds"]]
        self.assertEqual(len(assigned), len(set(assigned)), 30)
        self.assertEqual(set(assigned), scope_ids)
        self.assertEqual(set(assessment["operationPrerequisiteEdges"]), scope_ids)
        provided = {item for package in assessment["workPackages"] for item in package["providedPrerequisites"]}
        self.assertTrue(all(set(edges) <= provided for edges in assessment["operationPrerequisiteEdges"].values()))
        packages = {package["id"]: package for package in assessment["workPackages"]}
        self.assertTrue(all(dependency in packages for package in packages.values() for dependency in package["dependsOn"]))
        visiting = set()
        visited = set()
        def visit(name):
            if name in visiting:
                self.fail("package dependency cycle")
            if name in visited:
                return
            visiting.add(name)
            for dependency in packages[name]["dependsOn"]:
                visit(dependency)
            visiting.remove(name)
            visited.add(name)
        for name in packages:
            visit(name)
        for package in packages.values():
            for key in ("externalRuntimeDependencies", "externalProviderFallbacks", "rawGmpApis"):
                self.assertEqual(package["providerPolicy"][key], [])
            for bounds, stems in ((package["effortBounds"], ("implementerHours", "integrationHours")), (package["resourceBounds"], ("ciCpuHours", "peakRamGiB", "peakScratchGiB"))):
                for stem in stems:
                    self.assertLessEqual(bounds[f"{stem}Low"], bounds[f"{stem}High"])
        self.assertFalse(assessment["gates"]["completeSemanticOracle"])
        self.assertFalse(assessment["gates"]["fourPlatformReceiptsComplete"])
        self.assertFalse(assessment["gates"]["leafImplementationSound"])


if __name__ == "__main__":
    unittest.main()
