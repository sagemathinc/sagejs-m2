#!/usr/bin/env python3
"""Integrity and accounting tests for the M2 pilot assessments."""

from __future__ import annotations

import gzip
import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
DIRECTORY = Path(__file__).with_name("generated") / "assessments"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rows(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


class PilotAssessmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((DIRECTORY / "manifest.json").read_text())
        cls.receipts = {
            artifact["name"]: artifact for artifact in cls.manifest["artifacts"]
        }

    def test_all_input_and_artifact_receipts_match(self):
        for name, receipt in self.manifest["inputs"].items():
            with self.subTest(input=name):
                data = (ROOT / receipt["path"]).read_bytes()
                self.assertEqual(len(data), receipt["bytes"])
                self.assertEqual(sha256(data), receipt["sha256"])
        self.assertEqual(
            set(self.receipts),
            {
                "pilot-clue-dispositions.jsonl.gz",
                "pilot-native-callsites.jsonl.gz",
                "pilot-cluster-assessments.jsonl.gz",
            },
        )
        for name, receipt in self.receipts.items():
            with self.subTest(artifact=name):
                compressed = (DIRECTORY / name).read_bytes()
                decoded = gzip.decompress(compressed)
                self.assertEqual(len(compressed), receipt["compressedBytes"])
                self.assertEqual(sha256(compressed), receipt["compressedSha256"])
                self.assertEqual(len(decoded), receipt["uncompressedBytes"])
                self.assertEqual(sha256(decoded), receipt["uncompressedSha256"])
                self.assertEqual(len(decoded.splitlines()), receipt["rows"])

    def test_exact_frames_and_conservative_authority(self):
        clues = rows(DIRECTORY / "pilot-clue-dispositions.jsonl.gz")
        callsites = rows(DIRECTORY / "pilot-native-callsites.jsonl.gz")
        assessments = rows(DIRECTORY / "pilot-cluster-assessments.jsonl.gz")
        self.assertEqual(len(clues), 1540)
        self.assertEqual(len({row["clueId"] for row in clues}), 1540)
        self.assertEqual(len(callsites), 914)
        self.assertEqual(len({row["callsiteId"] for row in callsites}), 914)
        self.assertEqual(len(assessments), 50)
        self.assertEqual(len({row["clusterId"] for row in assessments}), 50)
        self.assertTrue(all(row["pilotWorkflowIds"] for row in clues))
        self.assertTrue(
            all(not row["exactStaticClueCallsiteObserved"] for row in clues)
        )
        self.assertTrue(all(not row["debugLineAuthority"] for row in callsites))
        self.assertTrue(
            all(row["finalDisposition"] == "pending" for row in assessments)
        )
        self.assertTrue(
            all(not row["forbiddenWholeCasRuntimeEligible"] for row in assessments)
        )
        referenced = {
            clue_id for row in assessments for clue_id in row["staticClueIds"]
        }
        self.assertEqual(referenced, {row["clueId"] for row in clues})

    def test_manifest_counts_recompute(self):
        clues = rows(DIRECTORY / "pilot-clue-dispositions.jsonl.gz")
        assessments = rows(DIRECTORY / "pilot-cluster-assessments.jsonl.gz")
        self.assertEqual(
            dict(sorted(Counter(row["dynamicDisposition"] for row in clues).items())),
            self.manifest["counts"]["clueDispositions"],
        )
        self.assertEqual(
            dict(
                sorted(
                    Counter(
                        row["recommendedNextDisposition"] for row in assessments
                    ).items()
                )
            ),
            self.manifest["counts"]["clusterRecommendations"],
        )
        self.assertTrue(all(self.manifest["gates"].values()))


if __name__ == "__main__":
    unittest.main()
