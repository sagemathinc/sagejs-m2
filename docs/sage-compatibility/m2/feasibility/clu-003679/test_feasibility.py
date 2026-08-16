#!/usr/bin/env python3
"""Fail-closed deterministic gates for ternary-quadratic feasibility."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(name: str) -> str:
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


def load_module(name: str, filename: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TernaryQuadraticFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.measurement = load("measurement.json")
        cls.providers = load("provider-measurement.json")
        cls.source = load("source-analysis.json")
        cls.sagejs = load("sagejs-measurement.json")
        cls.review = load("review-receipt.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")

    def test_scope_is_exact_and_reproducible(self) -> None:
        scope_module = load_module("clu_003679_scope", "generate_scope.py")
        self.assertEqual(scope_module.build_scope(), self.scope)
        self.assertEqual(self.scope["counts"]["operations"], 15)
        self.assertEqual(self.scope["counts"]["occurrences"], 111)
        self.assertEqual(
            sum(len(row["occurrences"]) for row in self.scope["operations"]), 111
        )
        self.assertEqual(self.scope["counts"]["historicalProviderClues"], 0)
        self.assertEqual(self.scope["counts"]["focusedProviderClues"], 0)
        self.assertTrue(all(self.scope["gates"].values()))
        self.assertEqual(
            self.scope["sourceFiles"],
            [
                {
                    "path": "src/sage/quadratic_forms/ternary.pyx",
                    "sha256": "31827088a588a05d4c67e2667d53172fc25c4ea6b241c7476f2d2badf787e564",
                }
            ],
        )

    def test_all_sage_semantics_and_certificates_pass(self) -> None:
        by_case = {row["caseId"]: row["observation"] for row in self.measurement["results"]}
        self.assertEqual(len(by_case), 6)
        self.assertTrue(all(row["status"] == "passed" for row in self.measurement["results"]))
        self.assertEqual(self.measurement["doctest"]["status"], "passed")
        self.assertEqual(self.measurement["doctest"]["tests"], 111)

        primitive = by_case["primitive-arithmetic"]["observations"]
        self.assertEqual(primitive["evaluate"], 1105)
        self.assertEqual(primitive["basicLemma"], 2)
        for row in primitive["extend"]:
            self.assertEqual(row["firstColumn"], row["vector"])
            self.assertEqual(row["determinant"], row["expectedDeterminant"])

        for row in by_case["reduction"]["observations"]["cases"]:
            self.assertEqual(row["reduced"], row["withoutMatrix"])
            self.assertEqual(abs(row["determinant"]), 1)
            self.assertTrue(row["equivalent"])
            self.assertTrue(row["eisensteinReduced"])
            self.assertTrue(row["discriminantPreserved"])

        zeros = by_case["zero-enumeration"]["observations"]
        for row in zeros["cases"]:
            expected = 3 if row["prime"] == 2 else row["prime"] + 1
            self.assertEqual(row["count"], expected)
            self.assertEqual(row["uniqueCount"], expected)
            self.assertTrue(row["allZeros"])
            self.assertTrue(row["allPrimitive"])
        self.assertTrue(zeros["oddSeedIsZero"])
        self.assertEqual(zeros["expandedCount"], 1010)

        forms = by_case["form-enumeration"]["observations"]
        self.assertEqual([len(row["all"]) for row in forms["fixtures"]], [2, 2, 0])
        self.assertEqual(forms["fixtures"][2]["one"], None)
        self.assertTrue(
            all(
                certificate["reduced"]
                and certificate["level"] == fixture["level"]
                and certificate["discriminant"] == fixture["discriminant"]
                for fixture in forms["fixtures"]
                for certificate in fixture["certificates"]
            )
        )
        self.assertEqual(
            forms["invalidInputErrors"],
            [
                {
                    "type": "ValueError",
                    "message": "There are no ternary forms of this level and discriminant",
                },
                {
                    "type": "ValueError",
                    "message": "There are no ternary forms of this level and discriminant",
                },
            ],
        )

        neighbor = by_case["p-neighbor"]["observations"]
        self.assertEqual(neighbor["zeroCount"], 12)
        self.assertTrue(all(row["reduced"] for row in neighbor["neighbors"]))
        certificate = neighbor["matrixCertificate"]
        self.assertTrue(certificate["equivalent"])
        self.assertTrue(certificate["reduced"])
        self.assertTrue(certificate["discriminantPreserved"])

    def test_measurement_inputs_and_benchmark_ladders_are_bound(self) -> None:
        self.assertEqual(self.measurement["inputs"]["runnerSha256"], sha256("run_measurements.py"))
        self.assertEqual(self.measurement["inputs"]["probeSha256"], sha256("probe_case.py"))
        self.assertEqual(self.measurement["inputs"]["scopeSha256"], sha256("scope.json"))
        benchmark = next(
            row["observation"]["observations"]
            for row in self.measurement["results"]
            if row["caseId"] == "benchmark"
        )
        self.assertEqual([row["iterations"] for row in benchmark["evaluateLadder"]], [10_000, 100_000, 1_000_000])
        self.assertEqual([row["prime"] for row in benchmark["zeroEnumerationLadder"]], [101, 1009, 5003])
        self.assertEqual([row["resultSummary"] for row in benchmark["zeroEnumerationLadder"]], [102, 1010, 5004])
        self.assertTrue(
            all(row["minimumNanoseconds"] <= row["medianNanoseconds"] <= row["maximumNanoseconds"] for ladder in benchmark.values() for row in ladder)
        )

    def test_provider_ownership_is_exact_and_qualified(self) -> None:
        self.assertEqual(self.providers["inputs"]["runnerSha256"], sha256("run_provider_probes.py"))
        self.assertEqual(self.providers["inputs"]["probeSha256"], sha256("probe_case.py"))
        by_case = {row["caseId"]: row for row in self.providers["results"]}
        self.assertEqual(len(by_case), 8)
        observed = {case for case, row in by_case.items() if row["providerCalls"]}
        self.assertEqual(observed, {"provider-pseudorandom", "provider-zero-wrapper"})
        for case in observed:
            self.assertEqual(by_case[case]["providerCalls"], {"pari": 7})
            functions = {row["function"]: row["count"] for row in by_case[case]["nativeFunctions"]}
            self.assertEqual(
                functions,
                {"Zn_issquare": 1, "gclone": 2, "gcloneref": 2, "gunclone_deep": 2},
            )
            self.assertTrue(all(row["callerObject"].startswith("$SAGE_PREFIX/") for row in by_case[case]["nativeCallsites"]))
        for row in by_case.values():
            self.assertEqual(row["initializationProviderCalls"], {"pari": 11, "singular": 4})
        self.assertEqual(
            self.providers["collectorCoverage"]["coveredProviders"],
            ["gap", "pari", "singular"],
        )
        self.assertEqual(
            self.providers["collectorCoverage"]["uncoveredForbiddenProviders"],
            ["maxima"],
        )

    def test_source_structure_and_current_gap_are_receipt_bound(self) -> None:
        self.assertEqual(self.source["receipts"]["collectorSha256"], sha256("collect_source_analysis.py"))
        self.assertEqual(self.source["receipts"]["scopeSha256"], sha256("scope.json"))
        self.assertEqual(self.source["summary"]["operations"], 15)
        self.assertEqual(self.source["summary"]["selectedNonblankLines"], 970)
        self.assertEqual(self.source["summary"]["cythonScalarDeclarations"], 38)
        self.assertEqual(self.source["summary"]["typedSignatures"], 4)
        for key in ("cimports", "externalCDeclarations", "pointerTokens", "memoryviewTokens"):
            self.assertEqual(self.source["summary"][key], 0)
        self.assertTrue(self.source["portabilityConclusion"]["ordinaryPythonPortStructurallyFeasible"])
        self.assertTrue(all(self.sagejs["gates"].values()))
        probes = {row["id"]: row for row in self.sagejs["probes"]}
        for probe in ("exact-module-import", "global-TernaryQF", "selected-workflow"):
            self.assertEqual(probes[probe]["status"], "exception")
        for probe in ("existing-xgcd", "existing-inverse-mod", "existing-matrix-determinant"):
            self.assertEqual(probes[probe]["status"], "passed")

    def test_assessment_schema_partition_and_review_gate(self) -> None:
        subprocess.run([sys.executable, str(HERE / "generate_assessment.py"), "--check"], cwd=REPOSITORY, check=True)
        module = load_module("clu_003679_assessment", "generate_assessment.py")
        self.assertEqual(module.build(), self.assessment)
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        validator = Draft202012Validator(self.schema)

        corruptions = []
        wrong_hash = copy.deepcopy(self.assessment)
        wrong_hash["evidenceReceipts"][0]["sha256"] = "not-a-hash"
        corruptions.append(wrong_hash)
        wrong_operation = copy.deepcopy(self.assessment)
        wrong_operation["workPackages"][1]["operationIds"][0] = "not-an-operation"
        corruptions.append(wrong_operation)
        negative_effort = copy.deepcopy(self.assessment)
        negative_effort["workPackages"][0]["resourceEnvelope"]["implementerDays"][0] = -999
        corruptions.append(negative_effort)
        wrong_scope = copy.deepcopy(self.assessment)
        wrong_scope["scopeReceipt"]["occurrences"] = 999
        corruptions.append(wrong_scope)
        for corrupted in corruptions:
            self.assertTrue(list(validator.iter_errors(corrupted)))

        operation_ids = [row["id"] for row in self.scope["operations"]]
        occurrence_ids = [
            occurrence["id"]
            for operation in self.scope["operations"]
            for occurrence in operation["occurrences"]
        ]
        assigned_operations = [item for package in self.assessment["workPackages"] for item in package["operationIds"]]
        assigned_occurrences = [item for package in self.assessment["workPackages"] for item in package["occurrenceIds"]]
        self.assertCountEqual(assigned_operations, operation_ids)
        self.assertEqual(len(set(assigned_operations)), 15)
        self.assertCountEqual(assigned_occurrences, occurrence_ids)
        self.assertEqual(len(set(assigned_occurrences)), 111)
        self.assertTrue(self.assessment["packageGraph"]["closed"])
        self.assertTrue(self.assessment["packageGraph"]["acyclic"])
        self.assertTrue(
            all(
                package["resourceEnvelope"]["peakRamGiB"] > 0
                and package["resourceEnvelope"]["scratchDiskGiB"] > 0
                and package["platformPolicy"]["windowsX64"].startswith("required")
                for package in self.assessment["workPackages"]
            )
        )
        derived = module.derive_effort(self.assessment["workPackages"])
        self.assertEqual(derived["forecastCriticalPathImplementerDays"], [18, 31])
        self.assertEqual(derived["forecastTotalImplementerDays"], [26, 46])
        self.assertEqual(derived["forecastIntegrationDays"], [8, 17])
        self.assertEqual(derived["forecastComputeHours"], [70, 210])
        changed_packages = copy.deepcopy(self.assessment["workPackages"])
        changed_packages[5]["resourceEnvelope"]["implementerDays"][0] += 5
        self.assertNotEqual(
            module.derive_effort(changed_packages)["forecastCriticalPathImplementerDays"],
            derived["forecastCriticalPathImplementerDays"],
        )

        self.assertFalse(module.review_gate({"currentDecision": "pending"}))
        self.assertFalse(module.review_gate({"currentDecision": "accepted"}))
        with tempfile.TemporaryDirectory(prefix="clu-003679-review-gate-") as name:
            repository = Path(name)
            subprocess.run(["git", "init", "-q"], cwd=repository, check=True)
            subprocess.run(["git", "config", "user.name", "Review Fixture"], cwd=repository, check=True)
            subprocess.run(["git", "config", "user.email", "review@example.invalid"], cwd=repository, check=True)
            for index, path in enumerate(sorted(module.REQUIRED_REVIEW_BINDINGS)):
                target = repository / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f"reviewed artifact {index}\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repository, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "reviewed evidence"], cwd=repository, check=True)
            commit = subprocess.check_output(
                ["git", "rev-parse", "HEAD^{commit}"],
                cwd=repository,
                text=True,
                encoding="utf-8",
            ).strip()
            bindings = []
            for path in sorted(module.REQUIRED_REVIEW_BINDINGS):
                data = module.git_file(repository, commit, path)
                bindings.append(
                    {
                        "path": path,
                        "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                )
            accepted_fixture = {
                "currentDecision": "accepted",
                "reviewerTask": "/root/independent-reviewer",
                "reviewerRole": "independent-non-owner",
                "reviewedEvidenceCommit": commit,
                "evidenceBindings": bindings,
                "reviewRounds": [
                    {
                        "decision": "changes-requested",
                        "reviewedTip": "0" * 40,
                        "findings": [{"status": "resolved-in-next-evidence-commit"}],
                        "validation": [],
                    },
                    {
                        "decision": "accepted",
                        "reviewedTip": commit,
                        "findings": [],
                        "validation": ["scope", "assessment", "tests"],
                    },
                ],
            }
            self.assertTrue(module.review_gate(accepted_fixture, repository))
            stale_fixture = copy.deepcopy(accepted_fixture)
            stale_fixture["evidenceBindings"][0]["sha256"] = "0" * 64
            self.assertFalse(module.review_gate(stale_fixture, repository))
            stable_path = repository / sorted(module.REQUIRED_REVIEW_BINDINGS)[0]
            stable_path.write_text("changed after review\n", encoding="utf-8")
            self.assertFalse(module.review_gate(accepted_fixture, repository))
            subprocess.run(
                ["git", "checkout", "--", stable_path.relative_to(repository).as_posix()],
                cwd=repository,
                check=True,
            )
            (repository / "unrelated-lane.txt").write_text(
                "unrelated integrated work\n", encoding="utf-8"
            )
            subprocess.run(["git", "add", "unrelated-lane.txt"], cwd=repository, check=True)
            subprocess.run(
                ["git", "commit", "-q", "-m", "integrate unrelated lane"],
                cwd=repository,
                check=True,
            )
            self.assertTrue(module.review_gate(accepted_fixture, repository))
        self.assertEqual(
            self.assessment["gates"]["reviewedDispositionCandidate"],
            self.review["currentDecision"] == "accepted",
        )
        self.assertTrue(
            all(
                value
                for key, value in self.assessment["gates"].items()
                if key != "reviewedDispositionCandidate"
            )
        )


if __name__ == "__main__":
    unittest.main()
