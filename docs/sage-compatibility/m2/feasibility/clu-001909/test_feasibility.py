from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from pathlib import Path
from typing import Any

import jsonschema


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()


class SingularInterfaceFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.measurement = load("measurement.json")
        cls.assessment = load("assessment.json")

    def test_generators_are_deterministic(self) -> None:
        for script in ("generate_scope.py", "generate_assessment.py"):
            subprocess.run(
                ["python3", str(HERE / script), "--check"],
                cwd=REPOSITORY,
                check=True,
                timeout=60,
            )

    def test_internal_hashes_and_input_receipts(self) -> None:
        for document, field in (
            (self.scope, "scopeFactSha256"),
            (self.measurement, "measurementFactSha256"),
            (self.assessment, "assessmentFactSha256"),
        ):
            expected = document[field]
            unhashed = dict(document)
            del unhashed[field]
            self.assertEqual(canonical_hash(unhashed), expected)
        for item in self.scope["inputReceipts"]:
            path = REPOSITORY / item["path"]
            self.assertEqual(path.stat().st_size, item["bytes"])
            self.assertEqual(sha256(path), item["sha256"])
        self.assertEqual(
            sha256(HERE / "scope.json"), self.assessment["scopeReceipt"]["sha256"]
        )
        self.assertEqual(
            sha256(HERE / "measurement.json"),
            self.assessment["measurementReceipt"]["sha256"],
        )

    def test_exact_operation_and_occurrence_frame(self) -> None:
        operations = self.scope["operations"]
        self.assertEqual(len(operations), 25)
        self.assertEqual(len({row["id"] for row in operations}), 25)
        occurrences = [item for row in operations for item in row["occurrences"]]
        self.assertEqual(len(occurrences), 218)
        self.assertEqual(len({row["id"] for row in occurrences}), 218)
        self.assertTrue(all(row["kind"] == "doctest-block" for row in operations))
        self.assertEqual(
            {row["module"] for row in operations},
            {
                "sage.libs.singular.option",
                "sage.libs.singular.polynomial",
                "sage.libs.singular.ring",
                "sage.libs.singular.singular",
            },
        )

    def test_every_historical_clue_has_an_explicit_resolution(self) -> None:
        clues = self.scope["staticClues"]
        self.assertEqual(len(clues), 298)
        self.assertEqual(len({row["clueId"] for row in clues}), 298)
        self.assertTrue(all(row["providerId"] == "singular" for row in clues))
        self.assertEqual(
            {row["feasibilityResolution"] for row in clues}, {"observed", "unobserved"}
        )
        self.assertEqual(
            sum(row["feasibilityResolution"] == "observed" for row in clues), 218
        )
        self.assertEqual(
            sum(row["feasibilityResolution"] == "unobserved" for row in clues), 80
        )
        self.assertTrue(all(not row["exactStaticClueCallsiteObserved"] for row in clues))

    def test_trace_authority_is_not_overclaimed(self) -> None:
        trace = self.scope["trace"]
        calls = trace["singularWorkflowCalls"]
        self.assertEqual(trace["status"], "passed")
        self.assertEqual(len(trace["statementResults"]), 3)
        self.assertEqual(sum(row["count"] for row in calls), 5)
        self.assertEqual(
            {row["nativeFunction"] for row in calls}, {"_Z15rChangeCurrRingP8ip_sring"}
        )
        self.assertEqual(
            trace["evidenceAuthority"]["staticClues"],
            "module-provider-level-not-static-line-proof",
        )

    def test_measurement_is_bounded_and_has_independent_invariants(self) -> None:
        measurement = self.measurement
        self.assertEqual(measurement["clusterId"], "clu-001909")
        self.assertEqual(measurement["environment"]["sageSourceCommit"], "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50")
        self.assertEqual(measurement["environment"]["benchmarkPolicy"]["sizes"], [4, 16, 64, 128])
        self.assertEqual(measurement["environment"]["benchmarkPolicy"]["repetitions"], 7)
        self.assertEqual(len(measurement["sourceFiles"]), 7)
        self.assertTrue(
            all(not row["parse"]["cpythonParseable"] for row in measurement["sourceFiles"])
        )
        self.assertTrue(measurement["doctestObservation"]["allTestsPassed"])
        self.assertEqual(measurement["doctestObservation"]["totalTests"], 481)
        binary = measurement["binaryFootprint"]
        self.assertEqual(len(binary["uniqueDirectNeededLibraries"]), 11)
        self.assertEqual(binary["uniqueDirectNeededLibraryBytes"], 59838152)
        self.assertEqual(len(binary["uniqueResolvedDependencyClosureLibraries"]), 20)
        self.assertEqual(binary["uniqueResolvedDependencyClosureBytes"], 136775008)
        self.assertTrue(
            all(
                any(
                    soname.startswith("libSingular")
                    for soname in row["directNeededSonames"]
                )
                for row in binary["extensionModules"]
            )
        )
        resources = measurement["resourceObservations"]
        self.assertIn("parent only", resources["rssAuthority"])
        self.assertIn("excludes", resources["rssAuthority"])
        self.assertTrue(all(measurement["semanticProbes"]["invariants"].values()))
        for row in measurement["benchmark"]:
            size = row["inputTermsEach"]
            self.assertEqual(row["outputTerms"], size * size)
            self.assertEqual(len(row["samplesNanoseconds"]), 7)
            self.assertEqual(row["minimumNanoseconds"], min(row["samplesNanoseconds"]))
            self.assertEqual(row["maximumNanoseconds"], max(row["samplesNanoseconds"]))
            coefficient_sum = size * (size + 1) // 2
            self.assertEqual(int(row["evaluationAtOne"]), coefficient_sum**2)

    def test_assessment_schema_gates_and_finite_partition(self) -> None:
        jsonschema.Draft202012Validator(load("assessment.schema.json")).validate(
            self.assessment
        )
        self.assertEqual(
            self.assessment["reviewState"], "lane-reviewed-awaiting-integration"
        )
        self.assertTrue(all(self.assessment["gates"].values()))
        selected = {row["id"] for row in self.scope["operations"]}
        packages = self.assessment["workPackages"]
        packaged = [item for row in packages for item in row["operationIds"]]
        self.assertEqual(set(packaged), selected)
        self.assertEqual(len(packaged), len(set(packaged)))
        self.assertEqual(sum(row["occurrenceCount"] for row in packages), 218)
        selected_occurrences = {
            occurrence["id"]
            for operation in self.scope["operations"]
            for occurrence in operation["occurrences"]
        }
        packaged_occurrences = [
            item for row in packages for item in row["occurrenceIds"]
        ]
        self.assertEqual(set(packaged_occurrences), selected_occurrences)
        self.assertEqual(len(packaged_occurrences), len(set(packaged_occurrences)))
        self.assertTrue(
            all(row["occurrenceCount"] == len(row["occurrenceIds"]) for row in packages)
        )
        package_ids = {row["id"] for row in packages}
        self.assertTrue(
            all(set(row["dependencies"]).issubset(package_ids) for row in packages)
        )
        pending = {row["id"]: set(row["dependencies"]) for row in packages}
        observed_order = []
        while pending:
            ready = sorted(package_id for package_id, deps in pending.items() if not deps)
            self.assertTrue(ready, f"cyclic package dependency graph: {pending}")
            observed_order.extend(ready)
            for package_id in ready:
                del pending[package_id]
            for dependencies in pending.values():
                dependencies.difference_update(ready)
        dag = self.assessment["resourceObservations"]["packageDependencyDag"]
        self.assertTrue(dag["acyclic"])
        self.assertEqual(dag["topologicalOrder"], observed_order)
        self.assertEqual(dag["edgeCount"], 1)
        self.assertTrue(
            all(row["platformPlan"]["windowsX64"] == "required" for row in packages)
        )
        self.assertFalse(self.assessment["providerPolicy"]["wholeCasRuntimeEligible"])
        self.assertEqual(self.assessment["providerPolicy"]["runtimeDecision"], "rejected")
        self.assertEqual(
            self.assessment["compatibilityGap"]["status"], "preserved"
        )


if __name__ == "__main__":
    unittest.main()
