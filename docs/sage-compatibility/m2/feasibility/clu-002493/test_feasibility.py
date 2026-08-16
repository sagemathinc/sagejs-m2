#!/usr/bin/env python3
"""Fail-closed checks for the ``clu-002493`` evidence package."""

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
    return json.loads((HERE / name).read_text(encoding="utf-8"))


class DesignTheoryContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.authority = load("source-authority.json")
        cls.sage = load("sage-10.9.json")
        cls.providers = load("provider-measurement.json")
        cls.sagejs = load("sagejs-baseline.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")

    def test_generators_are_current(self) -> None:
        for script in ("generate_scope.py", "generate_assessment.py"):
            subprocess.run(
                ["python3", str(HERE / script), "--check"],
                cwd=REPOSITORY,
                check=True,
            )

    def test_closed_schema_rejects_structural_and_value_drift(self) -> None:
        validator = Draft202012Validator(self.schema)
        Draft202012Validator.check_schema(self.schema)
        validator.validate(self.assessment)
        mutations = []
        root_extra = json.loads(json.dumps(self.assessment))
        root_extra["extra"] = True
        mutations.append(root_extra)
        deep_extra = json.loads(json.dumps(self.assessment))
        deep_extra["effort"]["extra"] = True
        mutations.append(deep_extra)
        changed_value = json.loads(json.dumps(self.assessment))
        changed_value["effort"]["derivedTotalImplementerDays"]["high"] += 1
        mutations.append(changed_value)
        dropped_field = json.loads(json.dumps(self.assessment))
        del dropped_field["providerPolicy"]
        mutations.append(dropped_field)
        extended_list = json.loads(json.dumps(self.assessment))
        extended_list["workPackages"].append(extended_list["workPackages"][0])
        mutations.append(extended_list)
        for mutation in mutations:
            with self.assertRaises(ValidationError):
                validator.validate(mutation)

    def test_receipts_match(self) -> None:
        for row in self.assessment["evidenceReceipts"].values():
            data = (HERE / row["path"]).read_bytes()
            self.assertEqual(len(data), row["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"])

    def test_exact_frozen_scope(self) -> None:
        self.assertEqual(len(self.scope["selectedPublicNames"]), 29)
        self.assertEqual(
            sum(len(row["occurrences"]) for row in self.scope["operationBindings"]),
            29,
        )
        self.assertEqual(
            self.scope["clueSummary"], {"total": 58, "byProvider": {"gap": 58}}
        )
        self.assertTrue(all(self.scope["gates"].values()))

    def test_pilot_is_neighbor_only(self) -> None:
        finding = self.scope["workflowScopeFinding"]
        self.assertFalse(finding["selectedSurfaceExercised"])
        self.assertEqual(
            finding["neighborOperation"], "sage.combinat.designs.database.BIBD_201_6_1"
        )

    def test_exact_source_boundaries(self) -> None:
        self.assertEqual(
            self.authority["sageGitCommit"],
            "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
        )
        self.assertEqual(len(self.authority["files"]), 12)
        self.assertEqual(
            set(self.authority["selectedDefinitions"]),
            set(self.scope["selectedPublicNames"]),
        )
        self.assertTrue(all(self.authority["gates"].values()))

    def test_all_static_clues_are_neighbor_disposed(self) -> None:
        rows = self.authority["staticClueDispositions"]
        self.assertEqual(len(rows), 58)
        self.assertEqual({row["providerId"] for row in rows}, {"gap"})
        self.assertEqual(
            {row["disposition"] for row in rows}, {"selected-module-neighbor"}
        )
        self.assertTrue(all(not row["selectedDefinitions"] for row in rows))

    def test_sage_oracle_is_complete_stable_and_certified(self) -> None:
        expected = set(self.scope["selectedPublicNames"])
        self.assertEqual(len(self.sage["runs"]), 5)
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

    def test_higman_sims_authority_is_honestly_package_gated(self) -> None:
        observed = self.assessment["measuredFacts"]["sageOracle"][
            "higmanSimsObservedResults"
        ]
        self.assertEqual(len(observed), 5)
        self.assertEqual(
            {row["message"] for row in observed},
            {self.assessment["authorityQualification"]["exactObservedFailure"]},
        )
        self.assertEqual({row["status"] for row in observed}, {"error"})

    def test_benchmark_ladders_are_stable(self) -> None:
        benchmark = self.assessment["measuredFacts"]["sageOracle"]["benchmark"]
        self.assertEqual(len(benchmark), 8)
        self.assertEqual(
            [
                row["order"]
                for row in benchmark
                if row["workload"] == "is_orthogonal_array"
            ],
            [31, 61, 127, 251],
        )
        self.assertEqual(
            [
                row["rows"]
                for row in benchmark
                if row["workload"] == "Kleitman_Spencer_Katona"
            ],
            [11, 13, 15, 17],
        )
        self.assertTrue(
            all(row["samples"] == 5 and row["stableOutputSha256"] for row in benchmark)
        )

    def test_provider_trace_is_complete_and_variability_safe(self) -> None:
        self.assertEqual(len(self.providers["results"]), 145)
        self.assertEqual(
            self.providers["measurementSemantics"]["repetitionsPerPublicName"], 5
        )
        expected = set(self.scope["selectedPublicNames"])
        for repetition in range(5):
            self.assertEqual(
                {
                    row["publicName"]
                    for row in self.providers["results"]
                    if row["repetition"] == repetition
                },
                expected,
            )
        summary = self.providers["boundarySummary"]
        self.assertEqual({row["publicName"] for row in summary}, expected)
        self.assertTrue(all(row["providerPresenceStable"] for row in summary))
        self.assertTrue(all(row["nativeFunctionPresenceStable"] for row in summary))
        self.assertTrue(all(len(row["semanticResultSha256"]) == 1 for row in summary))
        operations_by_provider = Counter(
            provider for row in summary for provider in row["observedProviders"]
        )
        self.assertEqual(
            dict(sorted(operations_by_provider.items())),
            {"gap": 1, "gmp": 17, "ntl": 1, "pari": 4, "singular": 2},
        )
        variable = [
            row
            for row in summary
            if any(
                bounds["minimum"] != bounds["maximum"]
                for bounds in row["providerCountRanges"].values()
            )
        ]
        self.assertEqual(
            [row["publicName"] for row in variable],
            ["sage.combinat.designs.orthogonal_arrays.largest_available_k"],
        )
        self.assertEqual(self.providers["interposer"]["symbolCount"], 2089)
        self.assertEqual(
            self.providers["interposer"]["symbolFrameSha256"],
            "d2b9eab1d595c8f2ba5dfb9b9b982bdeface4abc59643389195d5ad1489445ab",
        )

    def test_sagejs_gap_reproduces_on_built_runtime(self) -> None:
        self.assertEqual(len(self.sagejs["runs"]), 5)
        self.assertEqual(len({row["resultSha256"] for row in self.sagejs["runs"]}), 1)
        result = self.sagejs["runs"][0]["result"]
        self.assertEqual(len(result["modules"]), 12)
        self.assertTrue(
            all(row["status"] == "missing" for row in result["modules"].values())
        )
        self.assertEqual(len(result["symbols"]), 29)
        self.assertTrue(
            all(row["status"] == "missing" for row in result["symbols"].values())
        )
        self.assertTrue(
            all(row["status"] == "present" for row in result["prerequisites"].values())
        )

    def test_packages_partition_operations_and_close_dag(self) -> None:
        packages = self.assessment["workPackages"]
        operations = [name for row in packages for name in row["operations"]]
        self.assertEqual(len(operations), len(set(operations)))
        self.assertEqual(set(operations), set(self.scope["selectedPublicNames"]))
        ids = {row["id"] for row in packages}
        for row in packages:
            self.assertLessEqual(set(row["dependsOn"]), ids)

    def test_platform_resource_and_fallback_contracts_are_closed(self) -> None:
        for row in self.assessment["workPackages"]:
            platform = row["platformPolicy"]
            self.assertEqual(platform["linuxX64"], "required")
            self.assertEqual(platform["linuxArm64"], "required")
            self.assertEqual(platform["nativeWindowsX64"], "required")
            self.assertEqual(platform["macosArm64"], "required")
            self.assertTrue(platform["dynamicFallback"].startswith("required"))
            resource = row["resourceEnvelope"]
            self.assertEqual(resource["timeoutSeconds"], 900)
            self.assertEqual(resource["cpuCores"], 8)
            self.assertEqual(resource["ramGibibytes"], 16)
            self.assertEqual(resource["temporaryDiskGibibytes"], 8)

    def test_effort_is_derived(self) -> None:
        self.assertEqual(
            self.assessment["effort"]["derivedTotalImplementerDays"],
            {"low": 86, "high": 150},
        )
        self.assertEqual(
            self.assessment["effort"]["forecastCriticalPathImplementerDays"],
            {"low": 62, "high": 108},
        )

    def test_all_fail_closed_gates_pass(self) -> None:
        self.assertTrue(all(self.assessment["gates"].values()))


if __name__ == "__main__":
    unittest.main()
