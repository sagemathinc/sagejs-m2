#!/usr/bin/env python3

import gzip
import importlib.util
import copy
import unittest
from pathlib import Path


PATH = Path(__file__).with_name("review.py")
SPEC = importlib.util.spec_from_file_location("public_symbol_gap_review", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class PublicSymbolGapReviewTest(unittest.TestCase):
    def test_stable_gzip(self):
        data = b'{"x":1}\n'
        compressed = MODULE.stable_gzip(data)
        self.assertEqual(compressed, MODULE.stable_gzip(data))
        self.assertEqual(gzip.decompress(compressed), data)
        self.assertEqual(compressed[4:8], b"\0\0\0\0")

    def test_unique_by_rejects_duplicate(self):
        with self.assertRaisesRegex(ValueError, "duplicate test row"):
            MODULE.unique_by([{"id": "x"}, {"id": "x"}], "id", "test row")

    def test_cluster_occurrence_id_uses_utf8_javascript_canonicalization(self):
        occurrence = {
            "occurrenceIndex": 7,
            "name": "sage.x.τ",
            "objectType": "function",
            "documentedByModule": "sage.x",
            "signature": "τ()",
            "nodeIds": ["sage.x.τ"],
            "autodocEvent": {"definitionLine": 3},
            "renderedSource": "source",
            "renderedSourceLine": 1,
        }
        self.assertEqual(
            MODULE.expected_cluster_occurrence_id(occurrence),
            "occ-symbol-6dc4c68d1d56d830b711fbb5",
        )

    def test_full_overlay_is_unresolved_and_exact(self):
        root = PATH.resolve().parents[3]
        manifest, artifact = MODULE.build(root)
        rows = MODULE.read_jsonl_bytes(artifact, "reviewed-gap-assignments.jsonl.gz")
        self.assertEqual(len(rows), MODULE.EXPECTED_GAPS)
        self.assertEqual(len({row["gapId"] for row in rows}), MODULE.EXPECTED_GAPS)
        self.assertEqual(
            len({row["semanticGapId"] for row in rows}),
            MODULE.EXPECTED_SEMANTIC_GAP_GROUPS,
        )
        self.assertTrue(all(row["gapResolutionStatus"] == "unresolved" for row in rows))
        self.assertTrue(all(not row["promotesToPublicSymbol"] for row in rows))
        self.assertTrue(all(not row["promotesToPinnedSourceAuthority"] for row in rows))
        self.assertEqual(
            sum(
                row["portfolioEvidence"]["status"]
                == "preserved-direct-reviewed-occurrence-context"
                for row in rows
            ),
            MODULE.EXPECTED_RUNTIME_GAPS,
        )
        self.assertTrue(all(row["primaryClusterId"] is None for row in rows))
        self.assertFalse(manifest["authority"]["pinnedPublicSymbolAuthority"])

    def test_semantic_gap_identity_is_payload_independent(self):
        gap = {
            "factType": "runtime-source-hash-mismatch",
            "subjectKind": "runtime-occurrence",
            "module": "sage.x",
            "moduleIndex": 1,
            "subject": {
                "occurrenceIndex": 4,
                "name": "sage.x.f",
                "objectType": "function",
                "signature": "f()",
                "nodeIds": ["sage.x.f"],
            },
            "evidence": {
                "autodocEvent": {"definitionSource": {"runtimePath": "/runtime/one.py"}}
            },
        }
        changed = copy.deepcopy(gap)
        changed["moduleIndex"] = 999
        changed["subject"]["occurrenceIndex"] = 4000
        changed["subject"]["signature"] = "f(x, y=None)"
        changed["evidence"]["autodocEvent"]["definitionSource"]["runtimePath"] = (
            "/runtime/two.py"
        )
        self.assertEqual(
            MODULE.expected_semantic_gap_id(gap),
            MODULE.expected_semantic_gap_id(changed),
        )


if __name__ == "__main__":
    unittest.main()
