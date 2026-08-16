#!/usr/bin/env python3
"""Fail-closed checks for ``clu-002719`` bounded feasibility."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, ValidationError


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class NumberFieldEmbeddingFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.oracle = load("sage-oracle.json")
        cls.repetitions = load("sage-repetitions.json")
        cls.providers = load("provider-measurement.json")
        cls.sagejs = load("sagejs-baseline.json")
        cls.authority = load("source-authority.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")
        cls.review = load("review-receipt.json")

    def test_generated_files_and_exact_closed_schema(self) -> None:
        for script in ("generate_scope.py", "generate_assessment.py"):
            subprocess.run(
                [sys.executable, str(HERE / script), "--check"], cwd=REPO, check=True
            )
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)

        def closed(value: Any) -> None:
            if isinstance(value, dict):
                if value.get("type") == "object":
                    self.assertFalse(value.get("additionalProperties", True))
                for child in value.values():
                    closed(child)
            elif isinstance(value, list):
                for child in value:
                    closed(child)

        closed(self.schema)
        mutated = copy.deepcopy(self.assessment)
        mutated["effort"]["implementationForecast"]["totalPersonDays"]["high"] += 1
        with self.assertRaises(ValidationError):
            Draft202012Validator(self.schema).validate(mutated)

    def test_exact_eight_by_eight_by_sixty_five_scope(self) -> None:
        self.assertEqual(
            self.scope["counts"],
            {"operations": 8, "occurrences": 8, "assignments": 8, "staticClues": 65},
        )
        self.assertTrue(all(self.scope["gates"].values()))
        operations = {row["id"] for row in self.scope["operations"]}
        occurrences = {row["id"] for row in self.scope["occurrences"]}
        self.assertEqual(
            {item for row in self.scope["operations"] for item in row["occurrenceIds"]},
            occurrences,
        )
        self.assertEqual(len(operations), len(occurrences), 8)
        self.assertEqual(self.scope["clueSummary"]["byProvider"], {"gap": 7, "pari": 58})
        self.assertEqual(self.scope["pilotWorkflow"]["coverageKind"], "historical-clue-neighbor")

    def test_exact_source_and_static_clue_qualification(self) -> None:
        self.assertEqual(len(self.authority["selectedDefinitions"]), 8)
        self.assertEqual(len(self.authority["files"]), 5)
        self.assertTrue(all(self.authority["gates"].values()))
        facts = self.assessment["measuredFacts"]["staticClues"]
        self.assertEqual(facts["insideSelectedDefinitions"], 24)
        self.assertEqual(facts["insideSelectedDefinitionsByProvider"], {"pari": 24})
        self.assertEqual(facts["moduleNeighborOnly"], 41)
        current = self.authority["files"]
        frozen = {
            row["path"]: row["sourceBlob"]["sha256"]
            for row in self.scope["staticHistoricalClues"]
        }
        matching = {path for path, digest in frozen.items() if current[path]["sha256"] == digest}
        self.assertEqual(
            matching,
            {
                "src/sage/rings/number_field/number_field_rel.py",
                "src/sage/rings/number_field/totallyreal.pyx",
                "src/sage/rings/number_field/totallyreal_rel.py",
            },
        )
        self.assertNotEqual(
            current["src/sage/rings/number_field/number_field.py"]["sha256"],
            frozen["src/sage/rings/number_field/number_field.py"],
        )

    def test_sage_oracle_and_resource_repetitions(self) -> None:
        operation_ids = {row["id"] for row in self.scope["operations"]}
        self.assertEqual(len(self.oracle["cases"]), 8)
        self.assertEqual({row["operationId"] for row in self.oracle["cases"]}, operation_ids)
        self.assertTrue(all(row["outcome"]["status"] == "returned" for row in self.oracle["cases"]))
        values = {row["case"]: row["outcome"]["value"] for row in self.oracle["cases"]}
        self.assertEqual(values["p-adic-lll-bound"], 89)
        self.assertEqual(values["p-adic-lll-bound-one-prime"], {"bound": 0, "increasePrecision": True})
        self.assertEqual(values["primitive-totally-real"], [[5, "x^2 - x - 1"], [8, "x^2 - 2"]])
        self.assertEqual(len(self.repetitions["runs"]), 5)
        self.assertTrue(all(self.repetitions["gates"].values()))
        self.assertEqual(len({row["semanticSha256"] for row in self.repetitions["runs"]}), 1)
        self.assertLess(max(row["maxChildRssKilobytes"] for row in self.repetitions["runs"]), 400000)

    def test_focused_provider_frame_is_exact_and_qualified(self) -> None:
        operation_ids = {row["id"] for row in self.scope["operations"]}
        token_map = {operation_id[:15]: operation_id for operation_id in operation_ids}
        selected = Counter()
        observed_operations = set()
        for row in self.providers["calls"]:
            if row["traceToken"] in token_map:
                selected[row["providerId"]] += row["count"]
                observed_operations.add(token_map[row["traceToken"]])
        self.assertEqual(selected, {"pari": 13964})
        self.assertEqual(observed_operations, operation_ids)
        self.assertEqual(
            self.providers["collector"]["symbolsByProvider"],
            {"gap": 51, "pari": 1204, "singular": 33},
        )
        self.assertEqual(sum(self.providers["processExecutions"].values()), 6)
        self.assertTrue(self.providers["semanticOracleMatched"])
        self.assertIn("does not infer", self.providers["collector"]["qualification"])

    def test_sagejs_gap_is_stable_and_not_overstated(self) -> None:
        self.assertEqual(len(self.sagejs["runs"]), 5)
        self.assertEqual(len({row["resultSha256"] for row in self.sagejs["runs"]}), 1)
        result = self.sagejs["runs"][0]["result"]
        self.assertTrue(all(row["status"] == "missing" for row in result["moduleImports"]))
        self.assertTrue(all(row["status"] == "missing" for row in result["selectedSurface"]))
        self.assertEqual(result["prerequisites"]["absoluteNumberField"]["status"], "present")
        self.assertEqual(result["prerequisites"]["pAdicField"]["status"], "present")
        self.assertEqual(result["prerequisites"]["relativeTowerConstructor"]["status"], "missing")
        self.assertEqual(result["prerequisites"]["integerLll"]["status"], "missing")

    def test_packages_partition_all_authorities_and_close_dag(self) -> None:
        packages = self.assessment["workPackages"]
        operations = [item for row in packages for item in row["operationIds"]]
        occurrences = [item for row in packages for item in row["occurrenceIds"]]
        clues = [item for row in packages for item in row["staticClueIds"]]
        self.assertEqual(len(operations), len(set(operations)), 8)
        self.assertEqual(len(occurrences), len(set(occurrences)), 8)
        self.assertEqual(len(clues), len(set(clues)), 65)
        ids = {row["id"] for row in packages}
        for row in packages:
            self.assertLessEqual(set(row["dependsOn"]), ids)
            self.assertIn("native Windows x64", row["platformAndFallback"])
            self.assertIn("ordinary", row["platformAndFallback"].lower())
        forecast = self.assessment["effort"]["implementationForecast"]
        self.assertEqual(forecast["packageCount"], 7)
        self.assertEqual(forecast["totalPersonDays"], {"low": 172, "high": 310})
        self.assertEqual(forecast["criticalPathPersonDays"], {"low": 124, "high": 222})

    def test_review_gate_fails_closed(self) -> None:
        spec = importlib.util.spec_from_file_location("assessment", HERE / "generate_assessment.py")
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO, text=True
        ).strip()
        hashes = {
            name: hashlib.sha256(
                subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=REPO)
            ).hexdigest()
            for name in module.REVIEWED_FILES
        }
        valid = {
            "schemaVersion": 1,
            "artifactKind": "sagejs-m2-independent-review-receipt",
            "clusterId": "clu-002719",
            "disposition": "bounded-feasibility",
            "currentDecision": "accepted",
            "reviewer": module.EXPECTED_REVIEWER,
            "reviewerRole": module.EXPECTED_REVIEWER_ROLE,
            "reviewedCommit": commit,
            "verdict": "APPROVE",
            "reviewedFileSha256": hashes,
            "acceptedLimitations": list(module.EXPECTED_LIMITATIONS),
            "findings": [],
        }
        self.assertTrue(module.review_is_current(valid))

        def rejects(mutator) -> None:
            mutated = copy.deepcopy(valid)
            mutator(mutated)
            self.assertFalse(module.review_is_current(mutated))

        rejects(lambda row: row.__setitem__("reviewer", "self"))
        rejects(lambda row: row.__setitem__("reviewerRole", "implementation-owner"))
        rejects(lambda row: row.__setitem__("verdict", "APPROVE-ish"))
        rejects(lambda row: row.__setitem__("reviewedCommit", "0" * 40))
        rejects(lambda row: row.__setitem__("reviewedCommit", commit[:12]))
        rejects(lambda row: row["acceptedLimitations"].pop())
        rejects(lambda row: row["acceptedLimitations"].reverse())
        rejects(lambda row: row.__setitem__("findings", [{"status": "open"}]))
        rejects(
            lambda row: row["reviewedFileSha256"].pop(
                next(iter(row["reviewedFileSha256"]))
            )
        )
        rejects(
            lambda row: row["reviewedFileSha256"].__setitem__(
                next(iter(row["reviewedFileSha256"])), "0" * 64
            )
        )
        if self.review["currentDecision"] == "pending":
            self.assertFalse(self.assessment["gates"]["reviewedDispositionCandidate"])
        else:
            self.assertTrue(module.review_is_current(self.review))
            self.assertTrue(self.assessment["gates"]["reviewedDispositionCandidate"])

    def test_all_receipts_and_gates_match(self) -> None:
        for value in self.assessment["measurementReceipts"].values():
            rows = value.values() if isinstance(value, dict) and "path" not in value else [value]
            for row in rows:
                path = HERE / row["path"]
                self.assertEqual(path.stat().st_size, row["bytes"])
                self.assertEqual(sha256(path), row["sha256"])
        self.assertTrue(
            all(
                value
                for key, value in self.assessment["gates"].items()
                if key != "reviewedDispositionCandidate"
            )
        )


if __name__ == "__main__":
    unittest.main()
