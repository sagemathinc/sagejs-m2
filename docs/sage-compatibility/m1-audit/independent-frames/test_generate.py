#!/usr/bin/env python3

import gzip
import importlib.util
import json
import unittest
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
COMPATIBILITY = HERE.parent.parent
OUTPUT = COMPATIBILITY / "generated" / "sage-10.9" / "audit-frames"
SPEC = importlib.util.spec_from_file_location(
    "m1_independent_frames", HERE / "generate.py"
)
assert SPEC and SPEC.loader
GENERATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GENERATOR)


def records(prefix: str):
    for path in sorted(OUTPUT.glob(f"{prefix}-*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                yield json.loads(line)


class IndependentFrameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((OUTPUT / "manifest.json").read_text())

    def test_target_and_authority_are_explicit(self):
        self.assertEqual(self.manifest["target"]["sageCommit"], GENERATOR.SAGE_COMMIT)
        self.assertFalse(self.manifest["gates"]["pinnedPublicSymbolAuthority"])
        self.assertTrue(self.manifest["gates"]["publicSymbolGapAccountingExact"])

    def test_receipts_cover_deterministic_gzip_shards(self):
        names = []
        for receipt in self.manifest["artifacts"]:
            names.append(receipt["name"])
            data = (OUTPUT / receipt["name"]).read_bytes()
            self.assertEqual(len(data), receipt["bytes"])
            self.assertEqual(GENERATOR.sha256(data), receipt["sha256"])
            self.assertEqual(receipt["bytes"], receipt["compressedBytes"])
            self.assertEqual(receipt["sha256"], receipt["compressedSha256"])
            plain = gzip.decompress(data)
            self.assertEqual(len(plain), receipt["uncompressedBytes"])
            self.assertEqual(GENERATOR.sha256(plain), receipt["uncompressedSha256"])
            self.assertEqual(plain.count(b"\n"), receipt["rows"])
            self.assertEqual(data[:10], bytes.fromhex("1f8b08000000000002ff"))
        self.assertEqual(names, sorted(names))

    def test_exact_public_gap_partition(self):
        gaps = list(records("public-symbol-gap-facts"))
        counts = Counter(row["factType"] for row in gaps)
        self.assertEqual(sum(counts.values()), 15_940)
        self.assertEqual(counts["module-worker-crash"], 29)
        self.assertEqual(counts["autodoc-import-target-unresolved"], 264)
        self.assertEqual(
            counts["python-domain-registration-without-signature-occurrence"], 8
        )
        self.assertEqual(
            counts["static-public-candidate-outside-reference-frame"], 1_960
        )
        self.assertEqual(counts["static-public-candidate-not-runtime-observed"], 1_437)
        self.assertEqual(
            sum(value for key, value in counts.items() if key.startswith("runtime-")),
            12_242,
        )
        semantic_ids = [row["semanticGapId"] for row in gaps]
        self.assertEqual(len(set(semantic_ids)), 15_548)
        self.assertTrue(
            all(value.startswith("semantic-gap-") for value in semantic_ids)
        )
        groups = list(records("semantic-gap-groups"))
        self.assertEqual(len(groups), 15_548)
        self.assertEqual(sum(row["multiplicity"] for row in groups), 15_940)
        self.assertEqual(
            Counter(row["multiplicity"] for row in groups),
            {1: 15_158, 2: 388, 3: 2},
        )

    def test_semantic_gap_identity_ignores_evidence_and_extraction_metadata(self):
        row = {
            "factType": "runtime-source-hash-mismatch",
            "subjectKind": "runtime-occurrence",
            "module": "sage.example",
            "moduleIndex": 2,
            "subject": {
                "occurrenceIndex": 3,
                "name": "sage.example.f",
                "objectType": "function",
                "signature": "f(x)",
                "nodeIds": ["sage.example.f"],
            },
            "evidence": {"autodocEvent": {"runtimePath": "/one"}},
        }
        changed = json.loads(json.dumps(row))
        changed["moduleIndex"] = 999
        changed["subject"]["occurrenceIndex"] = 1234
        changed["evidence"] = {"autodocEvent": {"runtimePath": "/two"}}
        self.assertEqual(
            GENERATOR.semantic_gap_id(row), GENERATOR.semantic_gap_id(changed)
        )

    def test_cluster_risk_metadata_and_assignment_partition(self):
        rows = list(records("cluster-assignment-reconciliation"))
        self.assertEqual(len(rows), 508_625)
        self.assertEqual(
            Counter(row["disposition"] for row in rows),
            {"assigned": 488_619, "unresolved": 20_006},
        )
        self.assertEqual(len({row["accountingId"] for row in rows}), 508_625)
        self.assertTrue(
            all(
                row["id"]
                == row["accountingId"]
                == row["factId"]
                == row["snapshotFactId"]
                for row in rows
            )
        )
        size_classes = {
            row["risk"]["clusterSizeClass"]
            for row in rows
            if row["disposition"] == "assigned"
        }
        self.assertEqual(
            size_classes, {"small-exception", "target-5-to-30", "large-exception"}
        )
        self.assertEqual(
            {
                row["risk"]["scheduleLayer"]
                for row in rows
                if row["risk"]["scheduleLayer"] is not None
            },
            {0, 1, 2},
        )

    def test_population_frame_counts(self):
        expected = {
            "reference-areas-git": 78,
            "documented-module-links-sphinx": 2_382,
            "source-files-git": 4_180,
            "public-symbol-facts-sphinx-runtime": 43_857,
            "public-symbol-gap-facts": 15_940,
            "semantic-gap-groups": 15_548,
            "namespace-export-facts-pinned-source": 5_002,
            "public-surface-union": 64_799,
            "doctest-prompt-examples": 448_828,
            "doctest-prompt-discrepancies": 6_463,
            "doctest-prompt-union": 455_291,
            "packages-git": 437,
            "cluster-assignment-reconciliation": 508_625,
            "publicSurfaceRuntimeOccurrences": 43_857,
            "publicSurfaceTypedGaps": 15_940,
            "publicSurfaceSemanticGapGroups": 15_548,
            "publicSurfaceNamespaceAliases": 5_002,
            "publicSurfaceTotal": 64_799,
            "doctestPromptNativeExamples": 448_828,
            "doctestPromptTypedDiscrepancies": 6_463,
            "doctestPromptTotal": 455_291,
            "clusterAssignmentsTotal": 508_625,
            "clusterAssignmentsObservedOccurrences": 492_685,
            "clusterAssignmentsReviewedGaps": 15_940,
            "clusterAssignmentsPrimary": 488_619,
            "clusterAssignmentsUnresolved": 20_006,
            "clusterAssignmentsUnreviewed": 0,
            "clusterAssignmentOrphans": 0,
            "namespaceExportsExcludedFromSemanticClustering": 5_002,
        }
        self.assertEqual(self.manifest["counts"], expected)

    def test_public_and_doctest_union_ids_are_unique(self):
        public_ids = [row["publicFactId"] for row in records("public-surface-union")]
        self.assertEqual(len(public_ids), 64_799)
        self.assertEqual(len(set(public_ids)), len(public_ids))
        prompt_ids = [
            (row["path"], row["line"], row["language"])
            for row in records("doctest-prompt-union")
        ]
        self.assertEqual(len(prompt_ids), 455_291)
        self.assertEqual(len(set(prompt_ids)), len(prompt_ids))
        required_risk = {
            "sourceExtension",
            "hasContinuation",
            "toleranceKind",
            "hasException",
            "hasOptionalTags",
            "random",
            "longTime",
            "nativeDisposition",
            "language",
        }
        self.assertTrue(
            all(
                set(row["risk"]) == required_risk
                for row in records("doctest-prompt-union")
            )
        )

    def test_independent_public_ids_match_generated_union_contract(self):
        generated_root = (
            COMPATIBILITY / "generated" / "sage-10.9" / "public-symbol-accounting"
        )
        generated = []
        for path in sorted(generated_root.glob("public-surface-facts-*.jsonl.gz")):
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                generated.extend(json.loads(line) for line in handle)
        generated_contract = {
            (row["publicFactId"], row["factKind"]) for row in generated
        }
        independent_contract = {
            (row["publicFactId"], row["factKind"])
            for row in records("public-surface-union")
        }
        self.assertEqual(len(generated_contract), 64_799)
        self.assertEqual(independent_contract, generated_contract)

    def test_semantic_groups_match_generated_subject_groups(self):
        generated_root = (
            COMPATIBILITY / "generated" / "sage-10.9" / "public-symbol-accounting"
        )
        generated = []
        for path in sorted(generated_root.glob("semantic-gap-groups-*.jsonl.gz")):
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                generated.extend(json.loads(line) for line in handle)
        self.assertEqual(list(records("semantic-gap-groups")), generated)

    def test_normalized_assignment_projection_matches_generated_review(self):
        generated_root = (
            COMPATIBILITY
            / "generated"
            / "sage-10.9"
            / "public-symbol-accounting"
            / "reviewed-capability-accounting"
        )
        generated = []
        for path in sorted(
            generated_root.glob("reviewed-capability-assignments-*.jsonl.gz")
        ):
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                generated.extend(json.loads(line) for line in handle)
        generated_by_id = {row["accountingId"]: row for row in generated}
        independent = list(records("cluster-assignment-reconciliation"))
        self.assertEqual(len(generated_by_id), len(independent))
        for row in independent:
            expected = generated_by_id[row["accountingId"]]
            self.assertEqual(
                {key: row[key] for key in expected},
                expected,
                row["accountingId"],
            )

    def test_prompt_scan_does_not_depend_on_generated_coverage(self):
        entries = [{"path": "src/example.py", "gitObjectId": "one"}]
        original = {"one": b"text\n    sage: 2 + 2\n"}
        mutated = {"one": b"text\n    sage: 2 + 2\n>>> 3 + 3\n"}
        self.assertEqual(len(GENERATOR.scan_prompt_locations(entries, original)), 1)
        self.assertEqual(len(GENERATOR.scan_prompt_locations(entries, mutated)), 2)
        self.assertFalse(
            self.manifest["independentPromptScan"]["generatedCoverageArtifactsConsumed"]
        )

    def test_namespace_identity_uses_ascii_canonical_json(self):
        value = ["sage.example", "π"]
        expected = (
            "namespace-export-" + GENERATOR.sha256('["sage.example","\\u03c0"]')[:24]
        )
        actual = (
            "namespace-export-"
            + GENERATOR.sha256(GENERATOR.canonical_ascii(value))[:24]
        )
        self.assertEqual(actual, expected)

    def test_direct_and_star_route_conditionality_are_recovered(self):
        direct = {
            "origin": {
                "conditional": True,
                "conditions": ["sys.platform != 'win32'"],
                "kind": "from-import",
                "line": 7,
                "module": "sage.direct.all",
                "name": "alarm",
                "sourceModule": "cysignals.alarm",
                "sourceName": "alarm",
            },
            "starImportPath": [],
        }
        routed = {
            "origin": {
                **direct["origin"],
                "module": "external.module",
                "conditional": False,
                "conditions": [],
            },
            "starImportPath": [{"conditional": True}],
        }
        self.assertTrue(GENERATOR.binding_has_conditional_route(direct))
        self.assertTrue(GENERATOR.binding_has_conditional_route(routed))

    def test_namespace_conditional_route_population_is_exact(self):
        rows = list(records("namespace-export-facts-pinned-source"))
        conditional = {
            (row["module"], row["name"])
            for row in rows
            if row["risk"]["conditionalRoute"]
        }
        self.assertEqual(
            conditional,
            {
                ("sage.all", "alarm"),
                ("sage.all", "cancel_alarm"),
                ("sage.all", "deprecationWarning"),
            },
        )
        self.assertEqual(
            self.manifest["namespaceConditionalRouteEvidence"],
            {"conditional": 3, "unconditional": 4_999},
        )


if __name__ == "__main__":
    unittest.main()
