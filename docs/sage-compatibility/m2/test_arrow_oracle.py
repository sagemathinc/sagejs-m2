#!/usr/bin/env python3
"""Integrity tests for the pinned Sage Arrow oracle fixture."""

from __future__ import annotations

import hashlib
import json
import statistics
import unittest
from pathlib import Path


FIXTURE = Path(__file__).with_name("fixtures") / "arrow-sage-10.9.json"
IMPLEMENTATION_DIRECTORY = (
    Path(__file__).with_name("generated") / "implementations" / "clu-000876"
)
SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class ArrowOracleTests(unittest.TestCase):
    def test_fixture_is_pinned_and_internally_hashed(self):
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(fixture["clusterId"], "clu-000876")
        self.assertEqual(fixture["target"]["sageVersion"], "10.9")
        self.assertEqual(fixture["target"]["sageCommit"], SAGE_COMMIT)
        self.assertEqual(
            fixture["factSha256"],
            hashlib.sha256(canonical_json(fixture["facts"]).encode()).hexdigest(),
        )
        self.assertEqual(
            fixture["facts"]["curveCodes"],
            [1, 3, 3, 3, 3],
        )
        self.assertEqual(len(fixture["facts"]["straightAllowedOptions"]), 11)
        self.assertEqual(len(fixture["facts"]["curveAllowedOptions"]), 11)
        self.assertEqual(
            sorted(fixture["facts"]["straightAllowedOptionDescriptions"]),
            fixture["facts"]["straightAllowedOptions"],
        )
        self.assertEqual(
            sorted(fixture["facts"]["curveAllowedOptionDescriptions"]),
            fixture["facts"]["curveAllowedOptions"],
        )

    def test_benchmark_observations_are_well_formed(self):
        runtimes = {
            "m2-arrow-sage-benchmark.json": "sage-10.9-oracle",
            "m2-arrow-sagejs-benchmark.json": "sagejs-node",
        }
        for filename, runtime_name in runtimes.items():
            receipt = json.loads(
                (IMPLEMENTATION_DIRECTORY / filename).read_text(encoding="utf-8")
            )
            self.assertEqual(receipt["artifactKind"], "sagejs-m2-arrow-benchmark")
            self.assertEqual(receipt["clusterId"], "clu-000876")
            self.assertEqual(receipt["runtime"], runtime_name)
            self.assertEqual(receipt["policy"]["sizes"], [1, 10, 100, 1000])
            self.assertEqual(receipt["policy"]["repetitions"], 7)
            self.assertNotIn("speedup", receipt)
            self.assertNotIn("ratio", receipt)
            for expected_size, measurement in zip(
                receipt["policy"]["sizes"], receipt["measurements"], strict=True
            ):
                samples = measurement["nanoseconds"]
                self.assertEqual(measurement["size"], expected_size)
                self.assertEqual(measurement["repetitions"], len(samples))
                self.assertEqual(len(samples), receipt["policy"]["repetitions"])
                self.assertTrue(all(value > 0 for value in samples))
                self.assertEqual(measurement["minimumNanoseconds"], min(samples))
                self.assertEqual(measurement["maximumNanoseconds"], max(samples))
                self.assertEqual(
                    measurement["medianNanoseconds"], statistics.median(samples)
                )

    def test_plotly_figure_capture_is_internally_hashed(self):
        artifact = json.loads(
            (IMPLEMENTATION_DIRECTORY / "arrow-sagejs-plotly.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(artifact["artifactKind"], "sagejs-m2-arrow-plotly-figures")
        self.assertEqual(artifact["clusterId"], "clu-000876")
        self.assertEqual(
            sorted(artifact["figures"]),
            ["curve2", "head0", "head1", "head2", "short0", "short10"],
        )
        self.assertEqual(sorted(artifact["expressions"]), sorted(artifact["figures"]))
        self.assertEqual(
            artifact["figuresSha256"],
            hashlib.sha256(canonical_json(artifact["figures"]).encode()).hexdigest(),
        )


if __name__ == "__main__":
    unittest.main()
