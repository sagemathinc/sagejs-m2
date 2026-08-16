#!/usr/bin/env python3

import gzip
import importlib.util
import unittest
from pathlib import Path


PATH = Path(__file__).with_name("generate-m1-reviewed-capability-accounting.py")
SPEC = importlib.util.spec_from_file_location("reviewed_capability_accounting", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class ReviewedCapabilityAccountingTest(unittest.TestCase):
    def test_deterministic_gzip(self):
        data = b'{"x":1}\n'
        compressed = MODULE.stable_gzip(data)
        self.assertEqual(compressed, MODULE.stable_gzip(data))
        self.assertEqual(gzip.decompress(compressed), data)
        self.assertEqual(compressed[4:8], b"\0\0\0\0")

    def test_cluster_normalization_preserves_unique_snapshot_identity(self):
        occurrence = {"id": "occ-1", "kind": "native-doctest", "path": "src/x.py"}
        assignment = {
            "occurrenceId": "occ-1",
            "disposition": "assigned",
            "primaryClusterId": "clu-1",
            "reviewRevision": "review-v1",
        }
        row = MODULE.normalize_cluster_assignment(occurrence, assignment)
        self.assertEqual(row["accountingId"], "occ-1")
        self.assertEqual(row["factId"], "occ-1")
        self.assertEqual(row["snapshotFactId"], "occ-1")
        self.assertEqual(row["disposition"], "assigned")

    def test_gap_normalization_keeps_snapshot_and_semantic_identities_distinct(self):
        gap = {
            "gapId": "gap-occurrence-1",
            "semanticGapId": "semantic-gap-group-1",
            "subject": {"path": "src/x.py"},
        }
        assignment = {
            "gapId": "gap-occurrence-1",
            "semanticGapId": "semantic-gap-group-1",
            "semanticGapIdentityVersion": MODULE.SEMANTIC_GAP_IDENTITY_VERSION,
            "gapResolutionStatus": "unresolved",
            "clusterAssignmentStatus": "unresolved-evidence-gap",
            "primaryClusterId": None,
            "gapReasonCode": "test-gap",
            "review": {"reviewRevision": "review-v1"},
        }
        row = MODULE.normalize_gap_assignment(gap, assignment)
        self.assertEqual(row["accountingId"], "gap-occurrence-1")
        self.assertEqual(row["snapshotFactId"], "gap-occurrence-1")
        self.assertEqual(row["semanticGapId"], "semantic-gap-group-1")
        self.assertEqual(row["disposition"], "unresolved")

    def test_duplicate_semantic_groups_remain_distinct_snapshot_rows(self):
        semantic = "semantic-gap-shared"
        rows = []
        for index in (1, 2):
            rows.append(
                MODULE.normalize_gap_assignment(
                    {
                        "gapId": f"gap-{index}",
                        "semanticGapId": semantic,
                        "subject": {},
                    },
                    {
                        "gapId": f"gap-{index}",
                        "semanticGapId": semantic,
                        "semanticGapIdentityVersion": MODULE.SEMANTIC_GAP_IDENTITY_VERSION,
                        "gapResolutionStatus": "unresolved",
                        "clusterAssignmentStatus": "unresolved-evidence-gap",
                        "primaryClusterId": None,
                        "gapReasonCode": "same-subject",
                        "review": {"reviewRevision": "review-v1"},
                    },
                )
            )
        self.assertEqual(len({row["accountingId"] for row in rows}), 2)
        self.assertEqual(len({row["semanticGapId"] for row in rows}), 1)

    def test_namespace_alias_exclusion_is_explicit(self):
        row = MODULE.namespace_exclusion(
            {
                "publicFactId": "namespace-export-1",
                "factKind": "namespace-export",
                "semanticOperationStatus": "excluded-alias-provenance-fact",
                "eligibleForSemanticClustering": False,
                "namespaceExport": {"module": "sage.all", "name": "ZZ"},
            }
        )
        self.assertFalse(row["eligibleForCapabilityAssignment"])
        self.assertEqual(
            row["exclusionReasonCode"],
            "namespace-alias-provenance-not-semantic-operation",
        )


if __name__ == "__main__":
    unittest.main()
