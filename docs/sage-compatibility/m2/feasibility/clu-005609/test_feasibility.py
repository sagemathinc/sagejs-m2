#!/usr/bin/env python3
"""Deterministic gates for the ``clu-005609`` feasibility assessment."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FeasibilityAssessmentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.measurement = load("measurement.json")
        cls.providers = load("provider-measurement.json")
        cls.facts = load("evidence-facts.json")
        cls.review = load("review-receipt.json")
        cls.schema = load("assessment.schema.json")
        cls.assessment = load("assessment.json")

    def test_scope_is_reproducible_and_complete(self) -> None:
        generator_path = HERE / "generate_scope.py"
        spec = importlib.util.spec_from_file_location("clu_005609_scope", generator_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.generate(REPO), self.scope)
        self.assertEqual(self.scope["counts"]["operations"], 5)
        self.assertEqual(self.scope["counts"]["occurrences"], 23)
        self.assertEqual(
            sum(len(row["occurrences"]) for row in self.scope["operations"]), 23
        )
        self.assertEqual(
            len(self.scope["focusedProviderClueResolutions"]), 4
        )
        self.assertTrue(all(self.scope["gates"].values()))

        expected = {
            occurrence["id"]: {
                "owner": operation["owner"],
                "path": operation["source"],
                "line": occurrence["line"],
            }
            for operation in self.scope["operations"]
            for occurrence in operation["occurrences"]
        }
        bindings = {
            row["id"]: row for row in self.scope["authoritativeOccurrenceBindings"]
        }
        self.assertEqual(set(bindings), set(expected))
        self.assertEqual(len(bindings), 23)
        for occurrence_id, authoritative in bindings.items():
            for key, value in expected[occurrence_id].items():
                self.assertEqual(authoritative[key], value)
            self.assertRegex(authoritative["sourceSha256"], r"^[0-9a-f]{64}$")
            self.assertRegex(authoritative["sourceFileSha256"], r"^[0-9a-f]{64}$")
        corpus = REPO / "docs/sage-compatibility/generated/sage-10.9"
        for shard in self.scope["authoritativeInputOccurrenceShards"]:
            self.assertEqual(
                shard["compressedSha256"], sha256(corpus / shard["path"])
            )
            self.assertGreater(shard["rows"], 0)
            self.assertGreater(shard["uncompressedBytes"], shard["compressedBytes"])
            self.assertRegex(shard["uncompressedSha256"], r"^[0-9a-f]{64}$")

    def test_derived_facts_and_assessment_are_reproducible(self) -> None:
        self.assertNotIn("gates", load("assessment-source.json"))
        self.assertNotIn(
            "{key: True",
            (HERE / "generate_assessment.py").read_text(encoding="utf-8"),
        )
        for script in ("generate_evidence_facts.py", "generate_assessment.py"):
            subprocess.run(
                [sys.executable, str(HERE / script), "--check"],
                cwd=REPO,
                check=True,
            )
        generator_path = HERE / "generate_assessment.py"
        spec = importlib.util.spec_from_file_location("clu_005609_assessment", generator_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        accepted_review = {**self.review, "currentDecision": "accepted"}
        accepted_gates = module.derive_gates(
            self.assessment,
            self.scope,
            self.measurement,
            self.providers,
            self.facts,
            accepted_review,
        )
        self.assertTrue(all(accepted_gates.values()))
        blocked_review = {**self.review, "currentDecision": "blocked"}
        blocked_gates = module.derive_gates(
            self.assessment,
            self.scope,
            self.measurement,
            self.providers,
            self.facts,
            blocked_review,
        )
        self.assertFalse(blocked_gates["reviewedDispositionCandidate"])
        self.assertTrue(
            all(
                value
                for name, value in blocked_gates.items()
                if name != "reviewedDispositionCandidate"
            )
        )

    def test_semantic_measurement_is_receipt_bound(self) -> None:
        inputs = self.measurement["inputs"]
        self.assertEqual(inputs["runnerSha256"], sha256(HERE / "run_capped_probes.py"))
        self.assertEqual(inputs["probeSha256"], sha256(HERE / "probe_case.py"))
        self.assertEqual(
            inputs["operationFrameSha256"], sha256(HERE / "operation-frame.json")
        )
        by_case = {row["caseId"]: row for row in self.measurement["results"]}
        self.assertEqual(len(by_case), 8)
        for case in (
            "representative-baseline",
            "normalize-number-field",
            "factory-prime",
            "factory-valuation",
            "factory-ideal",
            "null-profile-control",
            "boundary-profile-sample",
        ):
            self.assertEqual(by_case[case]["status"], "passed")
        self.assertEqual(by_case["boundary-profile-full"]["status"], "hard-timeout")

        representative = by_case["representative-baseline"]["observation"]
        self.assertEqual(
            representative["observations"],
            {
                "converted": "a",
                "definingPolynomial": "x^3 + 3*x + 3",
                "relativeDegree": 3,
            },
        )
        ideal = by_case["factory-ideal"]["observation"]["observations"]
        self.assertEqual(ideal["issue28976"]["idealNorm"], "2")
        self.assertTrue(ideal["issue28976"]["isPrimeAboveTwo"])
        self.assertEqual(
            ideal["issue28976"]["valuation"],
            "[ 2-adic valuation, v(x + 1) = 1/2 ]-adic valuation",
        )

    def test_profiler_timeout_is_instrumentation_not_semantics(self) -> None:
        by_case = {row["caseId"]: row for row in self.measurement["results"]}
        baseline = by_case["representative-baseline"]["observation"]["timing"]
        null = by_case["null-profile-control"]["observation"]
        sample = by_case["boundary-profile-sample"]["observation"]
        self.assertLess(baseline["caseNanoseconds"], 1_000_000_000)
        self.assertGreater(null["observations"]["profileEvents"], 1_000_000)
        self.assertEqual(sample["observations"]["profileEventsSampled"], 25_000)
        self.assertEqual(sample["observations"]["uniqueBoundaryEdges"], 0)
        self.assertGreater(
            sample["observations"]["sampleWallNanoseconds"], 1_000_000_000
        )

    def test_provider_measurement_is_case_specific_and_receipt_bound(self) -> None:
        inputs = self.providers["inputs"]
        self.assertEqual(inputs["runnerSha256"], sha256(HERE / "run_provider_probes.py"))
        self.assertEqual(inputs["probeSha256"], sha256(HERE / "probe_case.py"))
        self.assertEqual(
            inputs["interposerBuilderSha256"],
            sha256(REPO / "docs/sage-compatibility/m2/build-provider-interposer.py"),
        )
        by_case = {row["caseId"]: row for row in self.providers["results"]}
        self.assertEqual(
            {case: row["providerCalls"] for case, row in by_case.items()},
            {
                "representative-baseline": {"pari": 2},
                "normalize-number-field": {},
                "factory-prime": {"pari": 144},
                "factory-valuation": {"pari": 228},
                "factory-ideal": {"pari": 3164},
            },
        )
        self.assertEqual(
            self.providers["collectorCoverage"],
            {
                "coveredProviders": ["gap", "pari", "singular"],
                "uncoveredForbiddenProviders": ["maxima"],
                "zeroSemantics": "An omitted covered provider has zero interposed calls for that phase. An uncovered provider has no numeric zero claim.",
            },
        )
        for row in by_case.values():
            self.assertEqual(row["initializationProviderCalls"], {"pari": 11, "singular": 4})
            self.assertNotIn("singular", row["providerCalls"])
        ideal_functions = {
            row["function"] for row in by_case["factory-ideal"]["nativeFunctions"]
        }
        self.assertTrue(
            {
                "nfinit0",
                "idealhnf0",
                "idealnorm",
                "idealadd",
                "gpidealfactor",
                "idealtwoelt0",
            }.issubset(ideal_functions)
        )

    def test_assessment_contract_and_receipts(self) -> None:
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        self.assertEqual(set(self.schema["required"]), set(self.assessment))
        self.assertEqual(self.assessment["dispositionCandidate"], "bounded-feasibility")
        self.assertEqual(
            self.assessment["reviewState"],
            "lane-remediated-awaiting-same-reviewer",
        )
        self.assertEqual(
            self.assessment["scopeReceipt"]["sha256"], sha256(HERE / "scope.json")
        )
        self.assertEqual(
            self.assessment["measurementReceipt"]["semantic"]["sha256"],
            sha256(HERE / "measurement.json"),
        )
        self.assertEqual(
            self.assessment["measurementReceipt"]["providers"]["sha256"],
            sha256(HERE / "provider-measurement.json"),
        )
        self.assertEqual(
            self.assessment["measurementReceipt"]["facts"]["sha256"],
            sha256(HERE / "evidence-facts.json"),
        )
        self.assertEqual(
            self.assessment["measurementReceipt"]["review"]["sha256"],
            sha256(HERE / "review-receipt.json"),
        )
        expected_gates = set(self.schema["properties"]["gates"]["required"])
        self.assertEqual(set(self.assessment["gates"]), expected_gates)
        self.assertFalse(self.assessment["gates"]["reviewedDispositionCandidate"])
        self.assertTrue(
            all(
                value
                for name, value in self.assessment["gates"].items()
                if name != "reviewedDispositionCandidate"
            )
        )
        self.assertEqual(
            self.review["currentDecision"], "pending-same-reviewer-re-review"
        )

    def test_provider_zeros_are_qualified_by_collector_coverage(self) -> None:
        provider_facts = self.facts["providerCollectorFacts"]
        self.assertEqual(provider_facts["coveredProviders"], ["gap", "pari", "singular"])
        self.assertEqual(provider_facts["uncoveredProviders"], ["maxima"])
        self.assertEqual(
            provider_facts["coveredCaseTotals"], {"gap": 0, "pari": 3538, "singular": 0}
        )
        for row in provider_facts["caseFacts"]:
            self.assertIsNone(row["counts"]["maxima"])
            self.assertEqual(row["coverage"]["maxima"], "not-covered-by-collector")
            for provider in ("gap", "pari", "singular"):
                self.assertIsInstance(row["counts"][provider], int)
                self.assertEqual(row["coverage"][provider], "elf-symbol-frame-covered")
        by_case = {row["caseId"]: row for row in provider_facts["caseFacts"]}
        for resolution in self.assessment["historicalProviderResolution"]:
            receipt = resolution["providerFactReceipt"]
            self.assertEqual(receipt["path"], "evidence-facts.json")
            self.assertEqual(by_case[receipt["caseId"]]["counts"]["pari"], resolution["nativeCalls"])

    def test_work_packages_are_finite_and_cover_every_operation(self) -> None:
        packages = self.assessment["workPackages"]
        package_ids = [row["id"] for row in packages]
        self.assertEqual(len(package_ids), len(set(package_ids)))
        package_id_set = set(package_ids)
        receipt_ids = {
            "receipt:scope",
            "receipt:semantic",
            "receipt:provider",
            "receipt:facts",
            *(package["acceptanceReceiptId"] for package in packages),
        }
        covered: set[str] = set()
        implementation_assignments: list[str] = []
        for package in packages:
            self.assertTrue(set(package["dependsOn"]).issubset(package_id_set))
            covered.update(package["operations"])
            if package["accountingRole"] == "implementation":
                implementation_assignments.extend(package["operations"])
            estimate = package["estimateImplementerDays"]
            self.assertGreater(estimate["low"], 0)
            self.assertGreaterEqual(estimate["high"], estimate["low"])
            self.assertTrue(set(package["requiresReceiptIds"]).issubset(receipt_ids))
            self.assertEqual(package["acceptanceReceiptContract"]["status"], "required-not-produced")
            ladder = package["benchmarkLadder"]
            self.assertGreaterEqual(ladder["measuredRuns"], 5)
            self.assertTrue(ladder["dimensions"])
            self.assertIn("outputSha256", ladder["metrics"])
            verification = package["verificationPlan"]
            self.assertTrue(verification["independentOracle"])
            self.assertTrue(verification["invariants"])
            self.assertTrue(verification["outputEquivalence"])
            platform = package["platformPolicy"]
            self.assertIn("required", platform["nativeWindowsX64"])
            self.assertTrue(platform["fallback"])
            envelope = package["resourceEnvelope"]
            for key in ("elapsedSecondsPerLargestCase", "cpuCores", "rssMiB", "diskMiB"):
                self.assertGreater(envelope[key], 0)
        self.assertEqual(
            covered, {row["id"] for row in self.scope["operations"]}
        )
        self.assertEqual(len(implementation_assignments), len(set(implementation_assignments)))
        self.assertEqual(set(implementation_assignments), covered)

        visiting: set[str] = set()
        visited: set[str] = set()
        by_id = {package["id"]: package for package in packages}

        def visit(package_id: str) -> None:
            self.assertNotIn(package_id, visiting, "cyclic package prerequisites")
            if package_id in visited:
                return
            visiting.add(package_id)
            for dependency in by_id[package_id]["dependsOn"]:
                visit(dependency)
            visiting.remove(package_id)
            visited.add(package_id)

        for package_id in package_ids:
            visit(package_id)
        self.assertEqual(visited, package_id_set)
        memo: dict[tuple[str, str], int] = {}

        def path_cost(package_id: str, bound: str) -> int:
            key = (package_id, bound)
            if key not in memo:
                predecessor = max(
                    (path_cost(item, bound) for item in by_id[package_id]["dependsOn"]),
                    default=0,
                )
                memo[key] = predecessor + by_id[package_id][
                    "estimateImplementerDays"
                ][bound]
            return memo[key]

        derived = {
            bound: max(path_cost(package_id, bound) for package_id in package_ids)
            for bound in ("low", "high")
        }
        self.assertEqual(derived, {"low": 26, "high": 44})
        self.assertEqual(
            self.assessment["effort"]["forecastCriticalPathImplementerDays"],
            derived,
        )
        self.assertEqual(
            {
                "low": self.assessment["effort"]["derivedCriticalPath"][
                    "lowPersonDays"
                ],
                "high": self.assessment["effort"]["derivedCriticalPath"][
                    "highPersonDays"
                ],
            },
            derived,
        )
        derived_total = {
            bound: sum(
                package["estimateImplementerDays"][bound] for package in packages
            )
            for bound in ("low", "high")
        }
        self.assertEqual(derived_total, {"low": 30, "high": 51})
        self.assertEqual(
            self.assessment["effort"]["derivedTotalImplementerDays"],
            derived_total,
        )
        resolutions = self.assessment["historicalProviderResolution"]
        self.assertEqual(
            {row["operationId"] for row in resolutions}, covered
        )
        self.assertEqual(sum(row["nativeCalls"] for row in resolutions), 3538)


if __name__ == "__main__":
    unittest.main()
