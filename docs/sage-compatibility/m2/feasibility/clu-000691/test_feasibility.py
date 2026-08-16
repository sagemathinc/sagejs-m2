#!/usr/bin/env python3
"""Focused fail-closed checks for the randstate M2 feasibility candidate."""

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


def load(name: str):
    return json.loads((HERE / name).read_text())


class RandstateFeasibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.oracle = load("sage-10.9.json")
        cls.baseline = load("sagejs-baseline.json")
        cls.source = load("assessment-source.json")
        cls.assessment = load("assessment.json")

    def test_generators_are_current(self) -> None:
        for script in (
            "generate_scope.py",
            "collect_sagejs_baseline.py",
            "generate_assessment.py",
        ):
            subprocess.run(
                [sys.executable, str(HERE / script), "--check"],
                cwd=ROOT,
                check=True,
            )

    def test_documents_match_exact_closed_schemas(self) -> None:
        for document, schema_name in (
            ("scope.json", "scope.schema.json"),
            ("sage-10.9.json", "sage-10.9.schema.json"),
            ("sagejs-baseline.json", "sagejs-baseline.schema.json"),
            ("assessment-source.json", "assessment-source.schema.json"),
            ("assessment.json", "assessment.schema.json"),
        ):
            schema = load(schema_name)
            self.assertEqual(
                schema["$schema"], "https://json-schema.org/draft/2020-12/schema"
            )
            jsonschema.Draft202012Validator(schema).validate(load(document))

    def test_scope_is_exact_complete_and_authoritative(self) -> None:
        self.assertEqual(self.scope["counts"]["operations"], 25)
        self.assertEqual(self.scope["counts"]["occurrences"], 150)
        self.assertEqual(self.scope["counts"]["runnableOccurrences"], 150)
        operation_ids = set(self.scope["reviewedCluster"]["operationIds"])
        occurrence_ids = set(self.scope["reviewedCluster"]["occurrenceIds"])
        self.assertEqual({row["id"] for row in self.scope["operations"]}, operation_ids)
        self.assertEqual(
            {row["id"] for row in self.scope["occurrences"]}, occurrence_ids
        )
        self.assertEqual(
            {
                value
                for row in self.scope["operations"]
                for value in row["occurrenceIds"]
            },
            occurrence_ids,
        )
        self.assertTrue(
            all(
                row["provenance"]["sourceFileSha256"] == self.scope["source"]["sha256"]
                for row in self.scope["occurrences"]
            )
        )
        self.assertEqual(
            self.scope["counts"]["staticProviderCluesByProvider"],
            {"gap": 10, "gmp": 1, "ntl": 2, "pari": 5},
        )

    def test_oracle_binds_current_probe_and_five_fresh_processes(self) -> None:
        probe = (HERE / "probe_case.py").read_bytes()
        self.assertEqual(self.oracle["probe"]["bytes"], len(probe))
        self.assertEqual(
            self.oracle["probe"]["sha256"], hashlib.sha256(probe).hexdigest()
        )
        self.assertEqual(len(self.oracle["runs"]), 5)
        self.assertEqual(
            [run["repetition"] for run in self.oracle["runs"]], list(range(5))
        )
        self.assertTrue(self.oracle["execution"]["freshProcessPerRepetition"])

    def test_core_seed_streams_and_context_are_exact(self) -> None:
        cores = [run["core"] for run in self.oracle["runs"]]
        self.assertTrue(all(core == cores[0] for core in cores[1:]))
        core = cores[0]
        self.assertEqual(
            core["randomSequences"]["0"],
            [968665204, 1490187595, 43003183, 1984426947, 1745599944, 347717857],
        )
        self.assertEqual(
            core["cRandomEqualsModuleRandom"],
            {"direct": 2008037228, "equal": True, "module": 2008037228},
        )
        self.assertEqual(
            core["zzSeedSequence"][0], 48314508034782595865062786044921182484
        )
        self.assertEqual(
            core["longSeedSequence"][0], 256056279774514099508607350947089272595
        )
        self.assertTrue(core["pythonRandom"]["cachedIdentity"])
        self.assertTrue(core["contextIsolation"]["matchesReference"])
        self.assertTrue(core["contextIsolation"]["enterIdentity"])
        self.assertTrue(core["contextIsolation"]["restoredAfterException"])

    def test_provider_boundaries_are_exact_and_repeatable(self) -> None:
        providers = [run["providers"] for run in self.oracle["runs"]]
        self.assertTrue(all(value == providers[0] for value in providers[1:]))
        value = providers[0]
        for name in ("ntl", "pari", "gp", "gap", "libgap"):
            self.assertEqual(value[name]["status"], "available")
        self.assertEqual(
            value["ntl"]["value"]["ZZRandom10Pow40"],
            "1495283511775355459459209288047895196007",
        )
        self.assertEqual(
            value["pari"]["value"], {"random": "1821882730", "seedType": "t_INT"}
        )
        self.assertEqual(value["gp"]["value"]["random"], "23289294")
        self.assertEqual(
            value["gap"]["value"]["random1To10Pow50"],
            "1496738263332555434474532297768680634540939580077",
        )
        self.assertEqual(
            value["gap"]["value"]["random1To10Pow50"],
            value["libgap"]["value"]["random1To10Pow50"],
        )

    def test_libc_is_explicitly_nonportable(self) -> None:
        for run in self.oracle["runs"]:
            self.assertTrue(run["providers"]["libc"]["documentedNonPortable"])
            self.assertEqual(len(run["providers"]["libc"]["values"]), 4)
        libc_contract = next(
            row for row in self.source["providerContracts"] if row["id"] == "libc"
        )
        self.assertFalse(libc_contract["portableStream"])
        self.assertIn(
            "Do not claim cross-platform libc numeric reproducibility.",
            self.source["forbiddenShortcuts"],
        )

    def test_sagejs_gap_is_not_misreported_as_implementation(self) -> None:
        observations = self.baseline["observations"]
        self.assertFalse(observations["sageMiscRandstateModulePresent"])
        self.assertFalse(observations["providerSynchronizationPresent"])
        self.assertTrue(observations["publicRandomReturnsBinary64"])
        self.assertTrue(observations["currentPublicRandomStreamConflictsWithSage109"])
        self.assertEqual(
            self.assessment["finalDisposition"], "bounded-feasibility-candidate"
        )
        self.assertFalse(
            self.assessment["implementationDecision"]["implementedInThisLane"]
        )

    def test_work_package_dag_covers_the_full_scope(self) -> None:
        packages = self.assessment["workPackages"]
        package_ids = {package["id"] for package in packages}
        self.assertEqual(len(packages), 8)
        self.assertTrue(
            all(set(package["dependsOn"]).issubset(package_ids) for package in packages)
        )
        operation_ids = {
            value for package in packages for value in package["operationIds"]
        }
        self.assertEqual(operation_ids, set(self.assessment["scope"]["operationIds"]))
        operation_occurrences = {
            operation["id"]: set(operation["occurrenceIds"])
            for operation in self.scope["operations"]
        }
        covered_occurrences = {
            occurrence
            for package in packages
            for operation in package["operationIds"]
            for occurrence in operation_occurrences[operation]
        }
        self.assertEqual(
            covered_occurrences, set(self.assessment["scope"]["occurrenceIds"])
        )
        self.assertEqual(
            self.assessment["planning"]["totalPersonDays"], {"low": 36, "high": 65}
        )
        self.assertEqual(
            self.assessment["planning"]["criticalPathPersonDays"],
            {"low": 22, "high": 38},
        )
        self.assertTrue(all(self.assessment["gates"].values()))

    def test_receipts_match_current_bytes(self) -> None:
        for receipt in self.assessment["receipts"]:
            data = (HERE / receipt["path"]).read_bytes()
            self.assertEqual(len(data), receipt["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), receipt["sha256"])
        for receipt in self.scope["receipts"]:
            data = (ROOT / receipt["path"]).read_bytes()
            self.assertEqual(len(data), receipt["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), receipt["sha256"])


if __name__ == "__main__":
    unittest.main()
