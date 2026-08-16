#!/usr/bin/env python3
"""Focused fail-closed checks for the Cremona M2 feasibility candidate."""

from __future__ import annotations

import hashlib
import json
import copy
import subprocess
import sys
import unittest
from pathlib import Path

import jsonschema

import generate_scope


HERE = Path(__file__).resolve().parent


def load(name: str):
    return json.loads((HERE / name).read_text())


class CremonaFeasibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.oracle = load("sage-10.9.json")
        cls.data = load("data-source.json")
        cls.baseline = load("sagejs-baseline.json")
        cls.assessment = load("assessment.json")

    def test_generators_are_current(self) -> None:
        for script in (
            "generate_scope.py",
            "collect_sagejs_baseline.py",
            "generate_assessment.py",
        ):
            subprocess.run(
                [sys.executable, str(HERE / script), "--check"],
                cwd=HERE,
                check=True,
            )

    def test_every_document_matches_its_closed_schema(self) -> None:
        pairs = (
            ("scope.json", "scope.schema.json"),
            ("sage-10.9.json", "sage-10.9.schema.json"),
            ("data-source.json", "data-source.schema.json"),
            ("sagejs-baseline.json", "sagejs-baseline.schema.json"),
            ("assessment-source.json", "assessment-source.schema.json"),
            ("assessment.json", "assessment.schema.json"),
        )
        for document_name, schema_name in pairs:
            schema = load(schema_name)
            self.assertEqual(
                schema["$schema"], "https://json-schema.org/draft/2020-12/schema"
            )
            self.assertFalse(schema["additionalProperties"])
            jsonschema.Draft202012Validator(schema).validate(load(document_name))

    def test_frozen_operation_and_occurrences_are_exact(self) -> None:
        self.assertEqual(
            self.scope["selection"]["operationIds"],
            ["op-fdb480a04a13a7808c84248d"],
        )
        self.assertEqual(
            self.scope["selection"]["counts"], {"operations": 1, "occurrences": 7}
        )
        self.assertEqual(len(self.scope["occurrences"]), 7)
        self.assertEqual(
            [occurrence["id"] for occurrence in self.scope["occurrences"]],
            self.scope["selection"]["occurrenceIds"],
        )
        self.assertTrue(
            all(
                row["nativeDisposition"] == "runnable"
                for row in self.scope["occurrences"]
            )
        )
        self.assertEqual(
            sum(
                "database_cremona_ellcurve" in row["nativeOptionalTags"]
                for row in self.scope["occurrences"]
            ),
            2,
        )

    def test_pilot_representative_operation_identity_fails_closed(self) -> None:
        pilot = generate_scope.load("docs/sage-compatibility/m2/pilot-selection.json")
        selection = next(
            row for row in pilot["clusters"] if row["clusterId"] == "clu-000577"
        )
        generate_scope.assert_pilot_authority(selection)
        for key in ("id", "module", "name"):
            drifted = copy.deepcopy(selection)
            drifted["representativeOperations"][0][key] = "drifted"
            with self.assertRaisesRegex(
                RuntimeError, "pilot representative operation identity drifted"
            ):
                generate_scope.assert_pilot_authority(drifted)

    def test_optional_data_policy_fails_closed(self) -> None:
        policy = self.data["optionalFullData"]["capabilityPolicy"]
        self.assertEqual(policy["autoModeOptionalDataAbsent"], "use-standard-mini")
        self.assertEqual(
            policy["autoModeConfiguredDataCorruptOrHashMismatch"],
            "fail-closed-integrity-error",
        )
        self.assertEqual(
            policy["explicitFullDataAbsent"], "fail-closed-capability-error"
        )
        self.assertEqual(
            policy["explicitFullDataCorruptOrHashMismatch"],
            "fail-closed-integrity-error",
        )
        self.assertEqual(policy["silentNetworkRecovery"], "forbidden")
        loader = next(
            package
            for package in self.assessment["workPackages"]
            if package["id"] == "clu-000577-wp2-resource-loader"
        )
        criteria = " ".join(loader["exitCriteria"])
        self.assertIn("auto mode falls back", criteria)
        self.assertIn("fails closed", criteria)
        self.assertIn("neither falls back to mini", criteria)

    def test_pilot_workflow_gap_and_all_clues_are_dispositioned(self) -> None:
        self.assertFalse(
            self.scope["workflowScopeFinding"]["workflowExercisesSelectedOperation"]
        )
        clues = self.scope["historicalClueDispositions"]
        self.assertEqual(len(clues), 4)
        self.assertEqual({row["providerId"] for row in clues}, {"pari"})
        self.assertEqual(
            {row["dynamicDisposition"] for row in clues},
            {"unobserved-in-completed-workflow"},
        )
        self.assertTrue(
            all(not row["exactStaticClueCallsiteObserved"] for row in clues)
        )

    def test_five_isolated_runs_per_mode_are_semantically_identical(self) -> None:
        by_mode = {}
        for run in self.oracle["runs"]:
            by_mode.setdefault(run["mode"], []).append(run)
        self.assertEqual(set(by_mode), {"standard-mini-data", "full-optional-data"})
        self.assertEqual(
            {mode: len(runs) for mode, runs in by_mode.items()},
            {
                "standard-mini-data": 5,
                "full-optional-data": 5,
            },
        )
        expected = {
            "conductor": 1953,
            "cremona_label": "1953c1",
            "rank": 1,
            "torsion_order": 2,
        }
        for run in self.oracle["runs"]:
            self.assertEqual(run["sageVersion"], "10.9")
            self.assertEqual(run["selected"]["fields"], expected)
            self.assertTrue(run["selected"]["tupleEquivalent"])
            self.assertTrue(run["selected"]["generatorEquivalent"])
            self.assertEqual(run["providerObservation"]["profiledCalls"], {})
            self.assertEqual(
                run["providerObservation"]["providerModulesImportedDuringSelection"], []
            )
            self.assertEqual(
                run["providerObservation"]["providerModulesLoadedBeforeSelection"],
                run["providerObservation"]["providerModulesLoadedAfterSelection"],
            )
        for run in by_mode["full-optional-data"]:
            self.assertTrue(run["optional"]["containsGens"])
            self.assertEqual(run["optional"]["ainvs"], [0, 0, 1, 0, -93459427])
            self.assertEqual(
                run["labelLookup"],
                {
                    "label": "100467a2",
                    "ainvs": [0, 0, 1, 0, -93459427],
                    "exception": None,
                },
            )
        for run in by_mode["standard-mini-data"]:
            self.assertEqual(
                run["labelLookup"],
                {
                    "label": "100467a2",
                    "ainvs": None,
                    "exception": {
                        "type": "ValueError",
                        "message": (
                            "There is no elliptic curve with label 100467a2 in the "
                            "default database; try installing the optional package "
                            "database_cremona_ellcurve which contains the complete "
                            "Cremona database"
                        ),
                    },
                },
            )

    def test_exact_database_artifacts_and_sizes_are_bound(self) -> None:
        mini = self.data["standardMiniData"]
        full = self.data["optionalFullData"]
        self.assertEqual(
            (mini["databaseBytes"], mini["curveRows"], mini["classRows"]),
            (8392704, 64687, 38042),
        )
        self.assertEqual(
            (
                full["packageTarballBytes"],
                full["databaseBytes"],
                full["curveRows"],
                full["classRows"],
            ),
            (232476868, 613924864, 3064705, 2164260),
        )
        self.assertEqual(
            full["packageTarballSha256"],
            "5d1d6aa35a95f9df123c87c1894791580d067444e1145bbd6ec20b4840f22053",
        )
        expected_hashes = {
            "standard-mini-data": mini["databaseSha256"],
            "full-optional-data": full["databaseSha256"],
        }
        for run in self.oracle["runs"]:
            self.assertEqual(run["database"]["sha256"], expected_hashes[run["mode"]])

    def test_oracle_binds_current_probe_bytes(self) -> None:
        probe = (HERE / "probe_case.py").read_bytes()
        self.assertEqual(self.oracle["probe"]["path"], "probe_case.py")
        self.assertEqual(self.oracle["probe"]["bytes"], len(probe))
        self.assertEqual(
            self.oracle["probe"]["sha256"], hashlib.sha256(probe).hexdigest()
        )

    def test_work_packages_are_finite_bounded_and_acyclic(self) -> None:
        packages = self.assessment["workPackages"]
        ids = {package["id"] for package in packages}
        self.assertEqual(len(ids), 5)
        self.assertTrue(
            all(set(package["dependsOn"]).issubset(ids) for package in packages)
        )
        selected_operations = set(self.assessment["scope"]["operationIds"])
        selected_occurrences = set(self.assessment["scope"]["occurrenceIds"])
        self.assertEqual(
            {
                operation
                for package in packages
                for operation in package["operationIds"]
            },
            selected_operations,
        )
        self.assertEqual(
            {
                occurrence
                for package in packages
                for occurrence in package["occurrenceIds"]
            },
            selected_occurrences,
        )
        self.assertEqual(
            {
                occurrence
                for package in packages
                if package["kind"] == "implementation"
                for occurrence in package["occurrenceIds"]
            },
            selected_occurrences,
        )
        self.assertEqual(
            self.assessment["derivedPlanning"]["totalPersonDays"],
            {"low": 8, "high": 15},
        )
        self.assertEqual(
            self.assessment["derivedPlanning"]["criticalPathPersonDays"],
            {"low": 8, "high": 15},
        )
        self.assertTrue(all(self.assessment["gates"].values()))

    def test_sagejs_gap_is_not_misreported_as_an_implementation(self) -> None:
        observations = self.baseline["observations"]
        self.assertTrue(observations["cremonaDatabaseClassPresent"])
        self.assertFalse(observations["selectedMethodPresent"])
        self.assertFalse(observations["focusedTestExercisesSelectedMethod"])
        self.assertTrue(observations["labelConstructorUsesHardCodedTable"])
        self.assertFalse(observations["optionalLabel100467a2Bundled"])
        self.assertFalse(observations["focusedTestExercisesOptionalLabel100467a2"])
        self.assertEqual(
            self.assessment["finalDisposition"], "bounded-feasibility-candidate"
        )
        self.assertFalse(
            self.assessment["implementationDecision"]["implementedInThisLane"]
        )

    def test_receipts_match_current_bytes(self) -> None:
        for receipt in self.assessment["receipts"]:
            path = HERE / receipt["path"]
            contents = path.read_bytes()
            self.assertEqual(len(contents), receipt["bytes"])
            self.assertEqual(hashlib.sha256(contents).hexdigest(), receipt["sha256"])


if __name__ == "__main__":
    unittest.main()
