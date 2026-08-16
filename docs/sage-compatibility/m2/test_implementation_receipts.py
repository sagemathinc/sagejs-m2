#!/usr/bin/env python3
"""Integrity and conservative-gate tests for M2 implementation receipts."""

from __future__ import annotations

import copy
import gzip
import hashlib
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator


M2 = Path(__file__).resolve().parent
ROOT = M2.parents[2]
SCHEMA = M2 / "implementation-receipt.schema.json"
RECEIPT = M2 / "generated/implementations/clu-000876/receipt.json"
GENERATOR = M2 / "generate-implementation-receipt.py"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_generator():
    spec = importlib.util.spec_from_file_location(
        "m2_implementation_receipt", GENERATOR
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load implementation receipt generator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ImplementationReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        cls.receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
        cls.validator = Draft202012Validator(cls.schema)

    def test_schema_and_conservative_disposition(self):
        Draft202012Validator.check_schema(self.schema)
        self.validator.validate(self.receipt)
        self.assertEqual(
            self.receipt["progressDisposition"],
            "implementation-partial-validation-pending",
        )
        self.assertEqual(self.receipt["finalDisposition"], "pending")
        self.assertFalse(self.receipt["compatibilityAccepted"])
        self.assertFalse(self.receipt["gates"]["eligibleForFinalDisposition"])
        self.assertEqual(self.receipt["platformCi"]["status"], "passed")
        self.assertEqual(self.receipt["platformCi"]["runId"], 31949014450)
        self.assertEqual(len(self.receipt["platformCi"]["jobs"]), 2)
        self.assertTrue(self.receipt["gates"]["exactPlatformCiReceipt"])
        self.assertEqual(self.receipt["resourceEvidence"]["status"], "partial")
        self.assertIsNone(
            self.receipt["resourceEvidence"]["implementationPeakMemoryBytes"]
        )
        self.assertIsNone(self.receipt["resourceEvidence"]["implementationDiskBytes"])

    def test_exact_operation_and_occurrence_frame(self):
        coverage = self.receipt["operationCoverage"]
        self.assertEqual(len(coverage), 15)
        self.assertEqual(len({row["operationId"] for row in coverage}), 15)
        self.assertEqual(sum(row["occurrenceCount"] for row in coverage), 65)
        self.assertTrue(all(row["implementationEvidence"] for row in coverage))
        self.assertTrue(all(row["oracleEvidence"] for row in coverage))

        generator = load_generator()
        regenerated = generator.build_receipt()
        self.assertEqual(regenerated, self.receipt)

    def test_all_file_and_git_receipts_match(self):
        plain_receipts = [
            self.receipt["authorityInputs"][name]
            for name in [
                "pilotSelection",
                "clusterManifest",
                "workflowFrame",
                "traceFrame",
                "assessmentFrame",
                "generator",
            ]
        ]
        plain_receipts.append(self.receipt["platformCi"]["receipt"])
        for receipt in plain_receipts:
            with self.subTest(path=receipt["path"]):
                data = (ROOT / receipt["path"]).read_bytes()
                self.assertEqual(len(data), receipt["bytes"])
                self.assertEqual(sha256(data), receipt["sha256"])

        for receipt in self.receipt["authorityInputs"]["canonicalOperationShards"]:
            with self.subTest(path=receipt["path"]):
                compressed = (ROOT / receipt["path"]).read_bytes()
                decoded = gzip.decompress(compressed)
                self.assertEqual(len(compressed), receipt["bytes"])
                self.assertEqual(sha256(compressed), receipt["sha256"])
                self.assertEqual(len(decoded), receipt["uncompressedBytes"])
                self.assertEqual(sha256(decoded), receipt["uncompressedSha256"])
                self.assertEqual(len(decoded.splitlines()), receipt["rows"])

        git_receipts = [
            *self.receipt["implementation"]["sourceReceipts"],
            *self.receipt["implementation"]["testReceipts"],
            self.receipt["oracleEvidence"]["fixture"],
            self.receipt["oracleEvidence"]["captureTool"],
            self.receipt["oracleEvidence"]["test"],
            self.receipt["benchmarkEvidence"]["sageJsObservation"],
            self.receipt["benchmarkEvidence"]["sageObservation"],
            self.receipt["benchmarkEvidence"]["sageJsDriver"],
            self.receipt["benchmarkEvidence"]["sageDriver"],
            self.receipt["rendererBoundary"]["figureReceipt"],
            self.receipt["rendererBoundary"]["captureTool"],
            self.receipt["rendererBoundary"]["browserTest"],
            self.receipt["platformCi"]["workflow"],
        ]
        for receipt in git_receipts:
            with self.subTest(path=receipt["path"]):
                data = subprocess.run(
                    [
                        "git",
                        "show",
                        f"{receipt['gitCommit']}:{receipt['path']}",
                    ],
                    cwd=ROOT,
                    check=True,
                    stdout=subprocess.PIPE,
                ).stdout
                blob = subprocess.run(
                    [
                        "git",
                        "rev-parse",
                        f"{receipt['gitCommit']}:{receipt['path']}",
                    ],
                    cwd=ROOT,
                    check=True,
                    text=True,
                    stdout=subprocess.PIPE,
                ).stdout.strip()
                self.assertEqual(len(data), receipt["bytes"])
                self.assertEqual(sha256(data), receipt["sha256"])
                self.assertEqual(blob, receipt["gitBlob"])

    def test_benchmarks_are_observations_not_a_speed_claim(self):
        evidence = self.receipt["benchmarkEvidence"]
        self.assertEqual(evidence["comparisonPolicy"], "non-comparable-observations")
        self.assertFalse(evidence["speedRatioProduced"])
        self.assertFalse(self.receipt["gates"]["benchmarkTimingComparable"])
        for name in ["sageJsObservation", "sageObservation"]:
            artifact = json.loads(
                subprocess.run(
                    [
                        "git",
                        "show",
                        f"{evidence[name]['gitCommit']}:{evidence[name]['path']}",
                    ],
                    cwd=ROOT,
                    check=True,
                    stdout=subprocess.PIPE,
                ).stdout
            )
            self.assertNotIn("ratio", artifact)
            self.assertNotIn("speedup", artifact)
        self.assertNotEqual(
            json.loads(
                subprocess.run(
                    [
                        "git",
                        "show",
                        f"{evidence['sageJsObservation']['gitCommit']}:{evidence['sageJsObservation']['path']}",
                    ],
                    cwd=ROOT,
                    check=True,
                    stdout=subprocess.PIPE,
                ).stdout
            )["policy"]["timingBoundary"],
            json.loads(
                subprocess.run(
                    [
                        "git",
                        "show",
                        f"{evidence['sageObservation']['gitCommit']}:{evidence['sageObservation']['path']}",
                    ],
                    cwd=ROOT,
                    check=True,
                    stdout=subprocess.PIPE,
                ).stdout
            )["policy"]["timingBoundary"],
        )

    def test_open_renderer_gaps_cannot_validate_as_accepted(self):
        self.assertEqual(
            {gap["id"] for gap in self.receipt["rendererBoundary"]["openGaps"]},
            {
                "plotly-arrowshorten-shaft",
                "plotly-legend-color-rendering",
                "renderer-contract-boundary",
            },
        )
        self.assertTrue(
            all(
                gap["acceptanceImpact"] == "blocks-final-acceptance"
                for gap in self.receipt["rendererBoundary"]["openGaps"]
            )
        )
        mutation = copy.deepcopy(self.receipt)
        mutation["compatibilityAccepted"] = True
        self.assertTrue(list(self.validator.iter_errors(mutation)))
        mutation = copy.deepcopy(self.receipt)
        mutation["finalDisposition"] = "accepted-implementation"
        self.assertTrue(list(self.validator.iter_errors(mutation)))
        mutation = copy.deepcopy(self.receipt)
        mutation["platformCi"]["jobs"] = []
        self.assertTrue(list(self.validator.iter_errors(mutation)))

    def test_generator_check_fails_closed_on_output_drift(self):
        subprocess.run(["python3", str(GENERATOR), "--check"], cwd=ROOT, check=True)
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "receipt.json"
            output.write_text("{}\n", encoding="utf-8")
            process = subprocess.run(
                ["python3", str(GENERATOR), "--check", "--output", str(output)],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            self.assertNotEqual(process.returncode, 0)


if __name__ == "__main__":
    unittest.main()
