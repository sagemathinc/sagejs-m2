#!/usr/bin/env python3
"""Fail-closed tests for the clu-000001 bounded-feasibility package."""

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


class TransitiveGroupsFeasibilityTest(unittest.TestCase):
    def test_scope_is_exact_reviewed_authority(self):
        subprocess.run([sys.executable, HERE / "generate_scope.py", "--check"], check=True)
        scope = load("scope.json")
        self.assertEqual(scope["counts"], {"operations": 29, "occurrences": 207})
        self.assertTrue(all(scope["gates"].values()))

    def test_sage_oracle_hashes_coverage_and_invariants(self):
        scope = load("scope.json")
        oracle = load("sage-10.9-oracle.json")
        self.assertEqual(oracle["authority"]["captureScriptSha256"], digest("capture_sage_10_9.py"))
        for module, authority in scope["sourceAuthority"]["modules"].items():
            self.assertEqual(oracle["authority"]["sources"][module]["bytes"], authority["bytes"])
            self.assertEqual(oracle["authority"]["sources"][module]["sha256"], authority["sha256"])
        self.assertEqual(set(oracle["operationCoverage"]), {row["id"] for row in scope["operations"]})
        for references in oracle["operationCoverage"].values():
            for reference in references:
                root, key = reference.split(".", 1)
                if root == "signatures":
                    self.assertIn(key, oracle["signatures"])
                else:
                    value = oracle[root]
                    for part in key.split("."):
                        value = value[part]
        self.assertTrue(all(oracle["independentInvariants"].values()))
        self.assertEqual(oracle["cases"]["transitiveGroups"]["countsDegree0Through12"][-1], 301)
        self.assertEqual(oracle["cases"]["transitiveGroups"]["degree32Error"]["type"], "NotImplementedError")

    def test_provider_clues_are_explicit_and_fail_closed(self):
        provider = load("provider-measurement.json")
        self.assertEqual(provider["traceScriptSha256"], digest("measure_providers.py"))
        self.assertTrue(provider["selectedWorkloadPassed"])
        self.assertTrue(all(provider["providerSourceClues"].values()))
        self.assertIn("sage.libs.gap.libgap.Gap", provider["libgapRuntimeType"])
        self.assertTrue(provider["selectedWorkloadChildren"])
        self.assertFalse(provider["inProcessProviderCallsMeasured"])
        self.assertEqual(provider["sageJsQualification"], "offline-replacement-evidence-only")
        self.assertFalse(provider["runtimeDependencyPermitted"])
        self.assertIn("do not authorize", provider["conclusion"])

        subprocess.run(
            [sys.executable, HERE / "generate_historical_gap_clues.py", "--check"],
            check=True,
        )
        account = load("historical-gap-clue-account.json")
        account_schema = load("historical-gap-clue-account.schema.json")
        Draft202012Validator.check_schema(account_schema)
        Draft202012Validator(account_schema).validate(account)
        self.assertEqual(account["counts"], {"total": 66, "observedModuleBoundary": 53, "unresolvedSourceModule": 13})
        clue_ids = [row["clueId"] for row in account["rows"]]
        self.assertEqual(len(clue_ids), len(set(clue_ids)), 66)
        self.assertTrue(all(account["gates"].values()))

    def test_benchmark_and_platform_bounds(self):
        benchmark = load("benchmark-sage-10.9.json")
        self.assertEqual(benchmark["benchmarkScriptSha256"], digest("benchmark_sage_10_9.py"))
        self.assertEqual(benchmark["policy"]["degrees"], [4, 8, 10, 12])
        self.assertEqual(benchmark["policy"]["repetitions"], 7)
        self.assertTrue(benchmark["enforcedEnvelope"]["enforced"])
        self.assertEqual(benchmark["enforcedEnvelope"]["timeoutSeconds"], 120)
        self.assertEqual(benchmark["enforcedEnvelope"]["runnerScriptSha256"], digest("run_benchmark.py"))
        self.assertTrue(all(row["invariantsPassed"] for row in benchmark["rows"]))
        self.assertTrue(all(len(row["countTiming"]["samplesNanoseconds"]) == 7 for row in benchmark["rows"]))
        self.assertLess(benchmark["peakResidentSetKiB"] * 1024, benchmark["enforcedEnvelope"]["addressSpaceLimitBytes"])
        platform_receipt = load("platform-resources.json")
        self.assertEqual(platform_receipt["scriptSha256"], digest("capture_platform.py"))
        self.assertEqual(platform_receipt["observation"]["sageRelease"], "10.9")
        self.assertEqual(platform_receipt["evidenceCoverage"]["linuxX64"], "measured")
        self.assertEqual([value for value in platform_receipt["evidenceCoverage"].values()].count("measured"), 1)
        platform_policy = platform_receipt["implementationPolicy"]
        self.assertEqual(platform_policy["externalRuntimeDependencies"], [])
        self.assertEqual(platform_policy["externalProviderFallbacks"], [])
        self.assertEqual(platform_policy["externalDistributionDependencies"], [])

    def test_audit_schema_partition_dag_resources_and_replacement_policy(self):
        observed = json.loads(subprocess.run([sys.executable, HERE / "audit_prerequisites.py"], check=True, capture_output=True, text=True).stdout)
        self.assertEqual(observed, load("prerequisite-audit.json"))
        self.assertFalse(observed["decision"]["leafImplementationSound"])
        assessment = load("assessment.json")
        schema = load("assessment.schema.json")
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(assessment)
        scope_ids = {row["id"] for row in load("scope.json")["operations"]}
        assigned = [item for package in assessment["workPackages"] for item in package["operationIds"]]
        self.assertEqual(set(assigned), scope_ids)
        self.assertEqual(len(assigned), len(set(assigned)), 29)
        packages = {package["id"]: package for package in assessment["workPackages"]}
        replacement = assessment["replacementPolicy"]
        self.assertEqual(replacement["externalRuntimeDependencies"], [])
        self.assertEqual(replacement["externalProviderFallbacks"], [])
        self.assertEqual(replacement["externalDistributionDependencies"], [])
        self.assertFalse(any(token in package_id.lower() for package_id in packages for token in ("gap", "libgap", "hap")))
        self.assertTrue(all(dependency in packages for package in packages.values() for dependency in package["dependsOn"]))
        for package in packages.values():
            self.assertIn("no external", package["providerAndFallback"].lower())
            self.assertEqual(package["externalRuntimeDependencies"], [])
            self.assertEqual(package["externalProviderFallbacks"], [])
            self.assertEqual(package["externalDistributionDependencies"], [])
            resources = package["resourceEnvelope"]
            for stem in ("implementerHours", "integrationHours", "ciCpuHours", "peakRamGiB", "peakScratchGiB"):
                self.assertLessEqual(resources[f"{stem}Low"], resources[f"{stem}High"])
        self.assertTrue(all(assessment["gates"].values()))


if __name__ == "__main__":
    unittest.main()
