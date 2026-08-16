#!/usr/bin/env python3
"""Fail-closed checks for the conservative M2 progress index."""

from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PROGRESS = HERE / "generated" / "pilot-progress.json"
ALLOWED_STAGES = {
    "final-disposition-recorded",
    "independently-reviewed-candidate",
    "evidence-candidate",
    "no-cluster-disposition-artifact",
}


class PilotProgressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.progress = json.loads(PROGRESS.read_text())
        cls.selection = json.loads((HERE / "pilot-selection.json").read_text())

    def test_generator_is_current(self) -> None:
        subprocess.run(
            ["python3", str(HERE / "generate-pilot-progress.py"), "--check"],
            cwd=REPO,
            check=True,
        )

    def test_exact_frozen_cluster_set(self) -> None:
        actual = [row["clusterId"] for row in self.progress["clusters"]]
        expected = [row["clusterId"] for row in self.selection["clusters"]]
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual), 50)
        self.assertEqual(len(set(actual)), 50)

    def test_summary_is_derived_and_not_closure(self) -> None:
        counts = Counter(row["stage"] for row in self.progress["clusters"])
        self.assertTrue(set(counts).issubset(ALLOWED_STAGES))
        summary = self.progress["summary"]
        self.assertEqual(summary["selectedClusters"], 50)
        self.assertEqual(
            summary["finalDispositionRecorded"],
            counts["final-disposition-recorded"],
        )
        self.assertEqual(
            summary["independentlyReviewedCandidate"],
            counts["independently-reviewed-candidate"],
        )
        self.assertEqual(summary["evidenceCandidate"], counts["evidence-candidate"])
        self.assertEqual(
            summary["noClusterDispositionArtifact"],
            counts["no-cluster-disposition-artifact"],
        )
        closure_established = counts["final-disposition-recorded"] == 50
        self.assertEqual(summary["pilotClosureEstablished"], closure_established)
        self.assertEqual(
            self.progress["policy"]["notAClosureReceipt"],
            not closure_established,
        )

    def test_every_artifact_receipt_matches(self) -> None:
        for cluster in self.progress["clusters"]:
            for row in cluster["artifacts"]:
                path = REPO / row["path"]
                data = path.read_bytes()
                self.assertEqual(row["bytes"], len(data), row["path"])
                self.assertEqual(row["sha256"], hashlib.sha256(data).hexdigest())
                blob = subprocess.check_output(
                    ["git", "hash-object", "--", row["path"]],
                    cwd=REPO,
                    text=True,
                ).strip()
                self.assertEqual(row["gitBlob"], blob, row["path"])

    def test_reviewed_bounded_feasibility_ledger_is_final(self) -> None:
        by_cluster = {row["clusterId"]: row for row in self.progress["clusters"]}
        ledger = json.loads((HERE / "final-dispositions.json").read_text())
        for record in ledger["records"]:
            row = by_cluster[record["clusterId"]]
            self.assertEqual(row["stage"], "final-disposition-recorded")
            self.assertIn("bounded-feasibility", row["finalDispositionSignals"])
            self.assertNotIn("accepted-implementation", row["finalDispositionSignals"])


if __name__ == "__main__":
    unittest.main()
