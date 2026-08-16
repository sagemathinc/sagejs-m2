#!/usr/bin/env python3

import gzip
import importlib.util
import copy
import unittest
from pathlib import Path


PATH = Path(__file__).with_name("generate-m1-public-symbol-accounting.py")
SPEC = importlib.util.spec_from_file_location("public_symbol_accounting", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class PublicSymbolAccountingTest(unittest.TestCase):
    @staticmethod
    def occurrence(index):
        return {
            "occurrenceIndex": index,
            "name": f"sage.x.s{index}",
            "objectType": "function",
            "signature": "s()",
            "documentedByModule": "sage.x",
        }

    @staticmethod
    def cluster_occurrence(index, identity=None):
        identity = identity or f"occ-symbol-{index}"
        return {
            "sourceRecordOrdinal": index,
            "id": identity,
            "kind": "documented-public-symbol",
            "name": f"sage.x.s{index}",
            "objectType": "function",
            "signature": "s()",
            "documentedByModule": "sage.x",
        }

    @staticmethod
    def export_source(module="sage.x.all", names=("A", "B")):
        return {
            "bytes": 100,
            "deletions": [],
            "directBindings": [],
            "explicitAll": None,
            "module": module,
            "path": module.replace(".", "/") + ".py",
            "resolvedPublicBindings": [
                {
                    "name": name,
                    "origin": {
                        "kind": "from-import",
                        "line": index + 1,
                        "module": module,
                        "name": name,
                        "sourceModule": "sage.x.source",
                        "sourceName": name,
                    },
                    "starImportPath": [],
                }
                for index, name in enumerate(names)
            ],
            "resolvedPublicNames": list(names),
            "resolvedStarImports": [],
            "sha256": "a" * 64,
            "starImports": [],
            "unresolved": [],
            "unresolvedStarImports": [],
        }

    def test_deterministic_gzip(self):
        content = b'{"a":1}\n'
        first = MODULE.stable_gzip(content)
        self.assertEqual(first, MODULE.stable_gzip(content))
        self.assertEqual(gzip.decompress(first), content)
        self.assertEqual(first[3], 0)
        self.assertEqual(first[4:8], b"\0\0\0\0")

    def test_runtime_gap_partition(self):
        def occurrence(index, event):
            return {
                "occurrenceIndex": index,
                "name": f"sage.x.s{index}",
                "objectType": "function",
                "signature": "s()",
                "nodeIds": [],
                "documentedByModule": "sage.x",
                "directiveProvenance": {"generatedDocument": "modules/m0001"},
                "autodocEvent": event,
            }

        values = [
            occurrence(0, None),
            occurrence(1, {"definitionSource": None}),
            occurrence(2, {"definitionSource": {"runtimePath": "/usr/x"}}),
            occurrence(3, {"definitionSource": {"matchesPinnedSource": True}}),
            occurrence(
                4,
                {
                    "definitionSource": {
                        "matchesPinnedSource": False,
                        "runtimeSha256": "a",
                        "pinnedSha256": "b",
                    }
                },
            ),
            occurrence(
                5,
                {
                    "definitionSource": {
                        "matchesPinnedSource": False,
                        "pinnedPathCandidate": "src/sage/x.so",
                    }
                },
            ),
            occurrence(6, {"definitionSource": {"matchesPinnedSource": False}}),
        ]
        kinds = [row["factType"] for row in MODULE.runtime_gap(values)]
        self.assertEqual(
            kinds,
            [
                "runtime-signature-event-unavailable",
                "runtime-definition-source-unavailable",
                "runtime-definition-outside-pinned-sage-tree",
                "runtime-source-hash-mismatch",
                "runtime-binary-not-comparable-to-pinned-source",
                "runtime-generated-package-file-without-pinned-source",
            ],
        )

    def test_shards_are_bounded_and_lossless(self):
        records = [{"i": i, "text": "x" * 20} for i in range(20)]
        old = MODULE.SHARD_BYTES
        try:
            MODULE.SHARD_BYTES = 100
            shards = MODULE.shard(records, "facts")
        finally:
            MODULE.SHARD_BYTES = old
        decoded = []
        for content in shards.values():
            decoded.extend(gzip.decompress(content).decode().splitlines())
        self.assertEqual(decoded, [MODULE.canonical(row) for row in records])

    def test_occurrence_mapping(self):
        objects = [self.occurrence(0), self.occurrence(1)]
        clusters = [self.cluster_occurrence(0), self.cluster_occurrence(1)]
        self.assertEqual(
            MODULE.validate_occurrence_mapping(objects, clusters),
            {0: "occ-symbol-0", 1: "occ-symbol-1"},
        )

    def test_occurrence_mapping_rejects_runtime_index_gap(self):
        objects = [self.occurrence(0), self.occurrence(2)]
        clusters = [self.cluster_occurrence(0), self.cluster_occurrence(1)]
        with self.assertRaisesRegex(ValueError, "Sphinx occurrence indices"):
            MODULE.validate_occurrence_mapping(objects, clusters)

    def test_occurrence_mapping_rejects_cluster_ordinal_gap(self):
        objects = [self.occurrence(0), self.occurrence(1)]
        clusters = [self.cluster_occurrence(0), self.cluster_occurrence(2)]
        with self.assertRaisesRegex(ValueError, "cluster symbol ordinals"):
            MODULE.validate_occurrence_mapping(objects, clusters)

    def test_occurrence_mapping_rejects_duplicate_cluster_id(self):
        objects = [self.occurrence(0), self.occurrence(1)]
        clusters = [
            self.cluster_occurrence(0, "same"),
            self.cluster_occurrence(1, "same"),
        ]
        with self.assertRaisesRegex(ValueError, "occurrence IDs"):
            MODULE.validate_occurrence_mapping(objects, clusters)

    def test_occurrence_mapping_rejects_identity_mismatch(self):
        objects = [self.occurrence(0)]
        clusters = [self.cluster_occurrence(0)]
        clusters[0]["signature"] = "different()"
        with self.assertRaisesRegex(ValueError, "identity differs"):
            MODULE.validate_occurrence_mapping(objects, clusters)

    def test_normalized_public_surface_contract(self):
        runtime = {
            "schemaVersion": 1,
            "accountingIndex": 0,
            "accountingKind": "runtime-object-occurrence",
            "accountingId": "runtime-occurrence-00000",
            "clusterOccurrenceId": "occ-symbol-reviewed-id",
            "authority": "runtime-scoped-observation",
            "runtimeOccurrence": self.occurrence(0),
        }
        gap = {
            "schemaVersion": 1,
            "accountingIndex": 1,
            "accountingKind": "typed-gap-fact",
            "accountingId": "gap-reviewed-id",
            "authority": "unresolved",
            "gapFact": {
                "gapId": "gap-reviewed-id",
                "semanticGapId": "semantic-gap-reviewed-id",
            },
        }
        source = self.export_source(names=("B", "A"))
        surface, source_records, receipts = MODULE.normalize_public_surface(
            [runtime, gap], [source]
        )
        self.assertEqual(
            [row["publicFactId"] for row in surface],
            [
                "occ-symbol-reviewed-id",
                "gap-reviewed-id",
                MODULE.namespace_export_id("sage.x.all", "A"),
                MODULE.namespace_export_id("sage.x.all", "B"),
            ],
        )
        self.assertEqual(
            [row["factKind"] for row in surface],
            [
                "runtime-object-occurrence",
                "public-symbol-gap",
                "namespace-export",
                "namespace-export",
            ],
        )
        self.assertEqual(surface[0]["accountingFact"], runtime)
        self.assertEqual(source_records[0]["sourceRecord"], source)
        self.assertEqual(receipts["publicSurfaceFactCount"], 4)
        self.assertEqual([row["publicFactIndex"] for row in surface], list(range(4)))

    def test_namespace_exports_reject_name_binding_mismatch(self):
        source = self.export_source()
        source["resolvedPublicBindings"].pop()
        with self.assertRaisesRegex(ValueError, "name/binding mismatch"):
            MODULE.flatten_namespace_exports([source])

    def test_namespace_exports_reject_duplicate_identity(self):
        source = self.export_source(names=("A", "A"))
        with self.assertRaisesRegex(ValueError, "duplicate resolved public name"):
            MODULE.flatten_namespace_exports([source])

    def test_public_surface_rejects_cross_kind_id_collision(self):
        collision = MODULE.namespace_export_id("sage.x.all", "A")
        gap = {
            "schemaVersion": 1,
            "accountingIndex": 0,
            "accountingKind": "typed-gap-fact",
            "accountingId": collision,
            "authority": "unresolved",
            "gapFact": {"gapId": collision, "semanticGapId": "semantic-gap-group"},
        }
        with self.assertRaisesRegex(ValueError, "collision across normalized union"):
            MODULE.normalize_public_surface([gap], [self.export_source(names=("A",))])

    def test_public_surface_rejects_noncontiguous_accounting(self):
        gap = {
            "schemaVersion": 1,
            "accountingIndex": 1,
            "accountingKind": "typed-gap-fact",
            "accountingId": "gap-x",
            "authority": "unresolved",
            "gapFact": {"gapId": "legacy-gap-x", "semanticGapId": "gap-x"},
        }
        with self.assertRaisesRegex(ValueError, "accounting indices"):
            MODULE.normalize_public_surface([gap], [])

    def test_namespace_export_policy_rejects_missing_status(self):
        row = {
            "factKind": "namespace-export",
            "eligibleForSemanticClustering": False,
        }
        with self.assertRaisesRegex(ValueError, "lacks semantic-operation exclusion"):
            MODULE.validate_namespace_export_policy([row])

    def test_namespace_export_policy_rejects_eligible_fact(self):
        row = {
            "factKind": "namespace-export",
            "semanticOperationStatus": "excluded-alias-provenance-fact",
            "eligibleForSemanticClustering": True,
        }
        with self.assertRaisesRegex(ValueError, "eligible for semantic clustering"):
            MODULE.validate_namespace_export_policy([row])

    def test_semantic_gap_id_ignores_payload_indices_hashes_and_runtime_paths(self):
        gap = {
            "factType": "runtime-source-hash-mismatch",
            "subjectKind": "runtime-occurrence",
            "module": "sage.x",
            "moduleIndex": 7,
            "generatedDocument": "modules/m0007",
            "authority": "runtime-only",
            "reason": "old reason",
            "subject": {
                "occurrenceIndex": 123,
                "name": "sage.x.f",
                "objectType": "function",
                "signature": "f(x)",
                "nodeIds": ["sage.x.f"],
            },
            "evidence": {
                "autodocEvent": {
                    "definitionSource": {
                        "runtimePath": "/old/runtime/path.py",
                        "runtimeSha256": "a",
                    }
                }
            },
        }
        changed = copy.deepcopy(gap)
        changed.update(
            moduleIndex=999,
            generatedDocument="modules/m0999",
            authority="enriched-authority",
            reason="enriched reason",
        )
        changed["subject"]["occurrenceIndex"] = 999999
        changed["subject"]["signature"] = "f(y, z=1)"
        changed["evidence"]["autodocEvent"]["definitionSource"].update(
            runtimePath="/new/runtime/path.py", runtimeSha256="b"
        )
        self.assertEqual(MODULE.semantic_gap_id(gap), MODULE.semantic_gap_id(changed))
        preimage = MODULE.canonical(MODULE.semantic_gap_identity(gap))
        self.assertNotIn("runtimePath", preimage)
        self.assertNotIn("occurrenceIndex", preimage)
        self.assertNotIn("moduleIndex", preimage)
        self.assertNotIn("signature", preimage)
        self.assertIn("nodeIds", preimage)

    def test_duplicate_semantic_subjects_intentionally_share_an_id(self):
        first = {
            "factType": "runtime-definition-source-unavailable",
            "subjectKind": "runtime-occurrence",
            "module": "sage.x",
            "subject": {
                "occurrenceIndex": 1,
                "name": "sage.x.f",
                "objectType": "method",
                "signature": "f(x)",
                "nodeIds": ["id1"],
            },
        }
        second = copy.deepcopy(first)
        second["subject"].update(
            occurrenceIndex=2, signature="f(x, y=None)", nodeIds=["id1"]
        )
        self.assertEqual(MODULE.semantic_gap_id(first), MODULE.semantic_gap_id(second))

    def test_semantic_gap_id_changes_with_subject(self):
        first = {
            "factType": "module-worker-crash",
            "subjectKind": "module",
            "module": "sage.a",
            "subject": {"module": "sage.a"},
        }
        second = copy.deepcopy(first)
        second["module"] = second["subject"]["module"] = "sage.b"
        self.assertNotEqual(
            MODULE.semantic_gap_id(first), MODULE.semantic_gap_id(second)
        )

    def test_semantic_gap_node_ids_are_sorted_and_subject_defining(self):
        first = {
            "factType": "runtime-definition-source-unavailable",
            "subjectKind": "runtime-occurrence",
            "module": "sage.x",
            "subject": {
                "name": "sage.x.f",
                "objectType": "method",
                "nodeIds": ["b", "a"],
            },
        }
        reordered = copy.deepcopy(first)
        reordered["subject"]["nodeIds"] = ["a", "b"]
        changed = copy.deepcopy(first)
        changed["subject"]["nodeIds"] = ["c"]
        self.assertEqual(
            MODULE.semantic_gap_id(first), MODULE.semantic_gap_id(reordered)
        )
        self.assertNotEqual(
            MODULE.semantic_gap_id(first), MODULE.semantic_gap_id(changed)
        )


if __name__ == "__main__":
    unittest.main()
