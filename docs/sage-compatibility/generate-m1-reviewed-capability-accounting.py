#!/usr/bin/env python3
"""Generate the reviewed M1 capability-assignment accounting overlay."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
SEMANTIC_GAP_IDENTITY_VERSION = "m1-semantic-gap-subject-v1"
SHARD_BYTES = 8 * 1024 * 1024
EXPECTED = {
    "clusterOccurrences": 492685,
    "assignedClusterOccurrences": 488619,
    "unresolvedClusterOccurrences": 4066,
    "reviewedGaps": 15940,
    "normalizedAssignments": 508625,
    "assigned": 488619,
    "unresolved": 20006,
    "namespaceAliasExclusions": 5002,
    "semanticGapGroups": 15548,
}


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_gzip(data: bytes) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(
        filename="", fileobj=output, mode="wb", compresslevel=9, mtime=0
    ) as stream:
        stream.write(data)
    return output.getvalue()


def shard(rows: Iterable[dict[str, Any]], prefix: str) -> dict[str, bytes]:
    outputs: dict[str, bytes] = {}
    parts: list[bytes] = []
    size = 0
    index = 0
    for row in rows:
        line = (canonical(row) + "\n").encode()
        if parts and size + len(line) > SHARD_BYTES:
            outputs[f"{prefix}-{index:03d}.jsonl.gz"] = stable_gzip(b"".join(parts))
            parts, size, index = [], 0, index + 1
        parts.append(line)
        size += len(line)
    if parts:
        outputs[f"{prefix}-{index:03d}.jsonl.gz"] = stable_gzip(b"".join(parts))
    return outputs


def receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
    }


def verify_nested_artifact(directory: Path, item: dict[str, Any]) -> bytes:
    path = directory / item["name"]
    data = path.read_bytes()
    if len(data) != item["compressedBytes"] or sha256(data) != item["compressedSha256"]:
        raise ValueError(f"compressed artifact receipt mismatch: {path}")
    plain = gzip.decompress(data)
    if (
        len(plain) != item["uncompressedBytes"]
        or sha256(plain) != item["uncompressedSha256"]
        or plain.count(b"\n") != item["rows"]
    ):
        raise ValueError(f"uncompressed artifact receipt mismatch: {path}")
    return plain


def rows_for_prefix(
    directory: Path, manifest: dict[str, Any], prefix: str
) -> list[dict[str, Any]]:
    artifacts = sorted(
        (row for row in manifest["artifacts"] if row["name"].startswith(prefix)),
        key=lambda row: row["name"],
    )
    if not artifacts:
        raise ValueError(f"manifest has no {prefix} artifacts")
    rows = []
    for artifact in artifacts:
        plain = verify_nested_artifact(directory, artifact)
        rows.extend(
            json.loads(line) for line in plain.decode().splitlines() if line.strip()
        )
    return rows


def unique_by(
    rows: Iterable[dict[str, Any]], key: str, label: str
) -> dict[str, dict[str, Any]]:
    result = {}
    for row in rows:
        identity = row[key]
        if identity in result:
            raise ValueError(f"duplicate {label}: {identity}")
        result[identity] = row
    return result


def normalize_cluster_assignment(
    occurrence: dict[str, Any], assignment: dict[str, Any]
) -> dict[str, Any]:
    disposition = assignment["disposition"]
    if disposition not in {"assigned", "unresolved"}:
        raise ValueError(f"unreviewed cluster assignment: {occurrence['id']}")
    primary_cluster_id = assignment.get("primaryClusterId")
    reason_code = assignment.get("reasonCode")
    if disposition == "assigned" and (
        not primary_cluster_id or reason_code is not None
    ):
        raise ValueError(f"malformed assigned cluster occurrence: {occurrence['id']}")
    if disposition == "unresolved" and (
        primary_cluster_id is not None or not reason_code
    ):
        raise ValueError(f"malformed unresolved cluster occurrence: {occurrence['id']}")
    return {
        "schemaVersion": 1,
        "accountingId": occurrence["id"],
        "factId": occurrence["id"],
        "snapshotFactId": occurrence["id"],
        "accountingKind": "reviewed-cluster-occurrence-assignment",
        "factKind": occurrence["kind"],
        "disposition": disposition,
        "primaryClusterId": primary_cluster_id,
        "reasonCode": reason_code,
        "reviewRevision": assignment["reviewRevision"],
        "sourcePath": occurrence.get("path"),
    }


def normalize_gap_assignment(
    gap: dict[str, Any], assignment: dict[str, Any]
) -> dict[str, Any]:
    gap_id = gap["gapId"]
    semantic_id = gap["semanticGapId"]
    if (
        assignment["semanticGapId"] != semantic_id
        or assignment["gapId"] != gap["gapId"]
        or assignment["semanticGapIdentityVersion"] != SEMANTIC_GAP_IDENTITY_VERSION
        or assignment["gapResolutionStatus"] != "unresolved"
        or assignment["clusterAssignmentStatus"] != "unresolved-evidence-gap"
        or assignment["primaryClusterId"] is not None
    ):
        raise ValueError(f"reviewed gap assignment contract differs: {semantic_id}")
    return {
        "schemaVersion": 1,
        "accountingId": gap_id,
        "factId": gap_id,
        "snapshotFactId": gap_id,
        "accountingKind": "reviewed-public-symbol-gap-assignment",
        "factKind": "public-symbol-gap",
        "semanticGapId": semantic_id,
        "semanticGapIdentityVersion": SEMANTIC_GAP_IDENTITY_VERSION,
        "disposition": "unresolved",
        "primaryClusterId": None,
        "reasonCode": assignment["gapReasonCode"],
        "reviewRevision": assignment["review"]["reviewRevision"],
        "sourcePath": gap.get("subject", {}).get("path"),
    }


def namespace_exclusion(row: dict[str, Any]) -> dict[str, Any]:
    if (
        row["factKind"] != "namespace-export"
        or row["semanticOperationStatus"] != "excluded-alias-provenance-fact"
        or row["eligibleForSemanticClustering"] is not False
    ):
        raise ValueError(f"namespace exclusion contract differs: {row['publicFactId']}")
    export = row["namespaceExport"]
    return {
        "schemaVersion": 1,
        "publicFactId": row["publicFactId"],
        "factKind": "namespace-export",
        "module": export["module"],
        "name": export["name"],
        "eligibleForCapabilityAssignment": False,
        "exclusionReasonCode": "namespace-alias-provenance-not-semantic-operation",
    }


def load_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def build(root: Path) -> tuple[dict[str, Any], dict[str, bytes]]:
    snapshot = root / "docs/sage-compatibility/generated/sage-10.9"
    cluster_dir = snapshot / "clusters"
    public_dir = snapshot / "public-symbol-accounting"
    review_dir = public_dir / "gap-review"
    cluster_manifest_path = cluster_dir / "manifest.json"
    public_manifest_path = public_dir / "manifest.json"
    review_manifest_path = review_dir / "manifest.json"
    cluster_manifest = load_manifest(cluster_manifest_path)
    public_manifest = load_manifest(public_manifest_path)
    review_manifest = load_manifest(review_manifest_path)

    if cluster_manifest["target"]["sageCommit"] != SAGE_COMMIT:
        raise ValueError("cluster manifest Sage commit differs")
    if cluster_manifest["counts"] != {
        **cluster_manifest["counts"],
        "occurrences": EXPECTED["clusterOccurrences"],
        "reviewedAssignedOccurrences": EXPECTED["assignedClusterOccurrences"],
        "reviewedUnresolvedOccurrences": EXPECTED["unresolvedClusterOccurrences"],
        "unreviewedOccurrences": 0,
        "orphanOccurrences": 0,
    }:
        raise ValueError("cluster manifest assignment counts differ")
    if public_manifest["sageCommit"] != SAGE_COMMIT:
        raise ValueError("public-symbol manifest Sage commit differs")
    if (
        public_manifest["semanticGapIdentity"]["version"]
        != SEMANTIC_GAP_IDENTITY_VERSION
    ):
        raise ValueError("public-symbol semantic gap identity version differs")
    if review_manifest["sageCommit"] != SAGE_COMMIT:
        raise ValueError("gap-review manifest Sage commit differs")
    bound_public = review_manifest["inputs"]["publicSymbolAccountingManifest"]
    actual_public = receipt(root, public_manifest_path)
    if bound_public != actual_public:
        raise ValueError("gap review is not bound to current public-symbol accounting")

    occurrences = unique_by(
        rows_for_prefix(cluster_dir, cluster_manifest, "input-occurrences-"),
        "id",
        "cluster occurrence",
    )
    assignments = unique_by(
        rows_for_prefix(cluster_dir, cluster_manifest, "reviewed-assignments-"),
        "occurrenceId",
        "reviewed cluster assignment",
    )
    if set(occurrences) != set(assignments):
        raise ValueError(
            "reviewed cluster assignments do not exactly cover occurrences"
        )
    if len(occurrences) != EXPECTED["clusterOccurrences"]:
        raise ValueError("cluster occurrence population differs")

    accounting = [
        normalize_cluster_assignment(occurrences[identity], assignments[identity])
        for identity in sorted(occurrences)
    ]
    public_accounting = rows_for_prefix(
        public_dir, public_manifest, "accounting-facts-"
    )
    gaps = unique_by(
        (
            row["gapFact"]
            for row in public_accounting
            if row["accountingKind"] == "typed-gap-fact"
        ),
        "gapId",
        "public-symbol gap occurrence",
    )
    reviewed_gaps = unique_by(
        rows_for_prefix(review_dir, review_manifest, "reviewed-gap-assignments"),
        "gapId",
        "reviewed gap occurrence assignment",
    )
    if set(gaps) != set(reviewed_gaps) or len(gaps) != EXPECTED["reviewedGaps"]:
        raise ValueError("reviewed gap assignments do not exactly cover semantic gaps")
    accounting.extend(
        normalize_gap_assignment(gaps[identity], reviewed_gaps[identity])
        for identity in sorted(gaps)
    )
    accounting.sort(key=lambda row: row["accountingId"])

    public_surface = rows_for_prefix(
        public_dir, public_manifest, "public-surface-facts-"
    )
    exclusions = sorted(
        (
            namespace_exclusion(row)
            for row in public_surface
            if row["factKind"] == "namespace-export"
        ),
        key=lambda row: row["publicFactId"],
    )

    identifiers = [row["accountingId"] for row in accounting]
    semantic_gap_multiplicities = Counter(
        row["semanticGapId"]
        for row in accounting
        if row["accountingKind"] == "reviewed-public-symbol-gap-assignment"
    )
    semantic_gap_multiplicity_histogram = Counter(semantic_gap_multiplicities.values())
    disposition_counts = Counter(row["disposition"] for row in accounting)
    kind_counts = Counter(row["accountingKind"] for row in accounting)
    if len(accounting) != EXPECTED["normalizedAssignments"]:
        raise ValueError("normalized capability-assignment count differs")
    if len(set(identifiers)) != len(accounting):
        raise ValueError("normalized capability-assignment IDs are not unique")
    if disposition_counts != Counter(
        {"assigned": EXPECTED["assigned"], "unresolved": EXPECTED["unresolved"]}
    ):
        raise ValueError("normalized capability-assignment disposition counts differ")
    if len(exclusions) != EXPECTED["namespaceAliasExclusions"]:
        raise ValueError("namespace alias exclusion count differs")
    if set(identifiers) & {row["publicFactId"] for row in exclusions}:
        raise ValueError("namespace aliases collide with capability assignments")
    if len(semantic_gap_multiplicities) != EXPECTED["semanticGapGroups"]:
        raise ValueError("semantic gap group count differs")

    outputs = {}
    outputs.update(shard(accounting, "reviewed-capability-assignments"))
    outputs.update(shard(exclusions, "namespace-alias-exclusions"))
    manifest = {
        "schemaVersion": 1,
        "artifactKind": "m1-reviewed-capability-accounting",
        "sageCommit": SAGE_COMMIT,
        "semanticGapIdentity": {
            "version": SEMANTIC_GAP_IDENTITY_VERSION,
            "snapshotGapJoinField": "gapId",
            "normalizedAccountingJoinField": "accountingId",
            "semanticGroupField": "semanticGapId",
            "cardinality": "repeatable-group-identity-not-a-row-primary-key",
            "groupIdsSha256": sha256(
                "".join(
                    f"{value}\n" for value in sorted(semantic_gap_multiplicities)
                ).encode()
            ),
            "multiplicitiesSha256": sha256(
                canonical(dict(sorted(semantic_gap_multiplicities.items()))).encode()
            ),
        },
        "authority": {
            "clusterOccurrences": "reviewed-cluster-assignments",
            "publicSymbolGaps": "reviewed-but-unresolved-evidence-gaps",
            "namespaceExports": "explicitly-excluded-alias-provenance-facts",
            "pinnedPublicSymbolAuthority": False,
        },
        "counts": {
            "normalizedCapabilityAssignments": len(accounting),
            "reviewedClusterOccurrenceAssignments": len(occurrences),
            "reviewedPublicSymbolGapAssignments": len(gaps),
            "semanticGapGroups": len(semantic_gap_multiplicities),
            "repeatedSemanticGapObservations": len(gaps)
            - len(semantic_gap_multiplicities),
            "semanticGapMultiplicityHistogram": {
                str(multiplicity): groups
                for multiplicity, groups in sorted(
                    semantic_gap_multiplicity_histogram.items()
                )
            },
            "assigned": disposition_counts["assigned"],
            "unresolved": disposition_counts["unresolved"],
            "unreviewed": 0,
            "orphan": 0,
            "namespaceAliasExclusions": len(exclusions),
            "byAccountingKind": dict(sorted(kind_counts.items())),
        },
        "gates": {
            "exactlyOneReviewedAssignmentPerClusterOccurrence": True,
            "exactlyOneReviewedUnresolvedAssignmentPerGapOccurrence": True,
            "allAccountingIdsUnique": True,
            "allAssignmentsReviewed": True,
            "allGapIdsUnique": len(gaps) == EXPECTED["reviewedGaps"],
            "semanticGapMultiplicityAccounted": (
                len(semantic_gap_multiplicities) == EXPECTED["semanticGapGroups"]
                and sum(
                    multiplicity * groups
                    for multiplicity, groups in semantic_gap_multiplicity_histogram.items()
                )
                == EXPECTED["reviewedGaps"]
            ),
            "semanticGapIdentityVersionApplied": all(
                row["semanticGapIdentityVersion"] == SEMANTIC_GAP_IDENTITY_VERSION
                for row in reviewed_gaps.values()
            ),
            "namespaceAliasesExplicitlyExcluded": True,
            "namespaceAliasesAbsentFromAssignments": True,
            "zeroUnreviewed": True,
            "zeroOrphans": True,
            "pinnedPublicSymbolAuthority": False,
        },
        "inputs": [
            receipt(root, cluster_manifest_path),
            receipt(root, public_manifest_path),
            receipt(root, review_manifest_path),
        ],
        "generator": receipt(root, Path(__file__).resolve()),
        "compression": {
            "algorithm": "gzip",
            "level": 9,
            "mtime": 0,
            "headerFilename": "",
            "shardMaxUncompressedBytes": SHARD_BYTES,
        },
        "artifacts": [],
    }
    for name, content in sorted(outputs.items()):
        raw = gzip.decompress(content)
        manifest["artifacts"].append(
            {
                "name": name,
                "rows": raw.count(b"\n"),
                "compressedBytes": len(content),
                "compressedSha256": sha256(content),
                "uncompressedBytes": len(raw),
                "uncompressedSha256": sha256(raw),
            }
        )
    return manifest, outputs


def expected_outputs(root: Path) -> dict[str, bytes]:
    manifest, artifacts = build(root)
    return {
        **artifacts,
        "manifest.json": (
            json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        ).encode(),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[2]
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent
        / "generated/sage-10.9/public-symbol-accounting/reviewed-capability-accounting",
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    expected = expected_outputs(root)
    if args.check:
        actual_names = {path.name for path in output.iterdir() if path.is_file()}
        if actual_names != set(expected):
            raise SystemExit("reviewed capability-accounting artifact set differs")
        for name, content in expected.items():
            if (output / name).read_bytes() != content:
                raise SystemExit(
                    f"reviewed capability-accounting artifact differs: {name}"
                )
        print(
            "reviewed capability-accounting check passed: "
            f"{EXPECTED['normalizedAssignments']} assignments"
        )
        return
    output.mkdir(parents=True, exist_ok=True)
    for path in output.iterdir():
        if path.is_file():
            path.unlink()
    for name, content in expected.items():
        (output / name).write_bytes(content)
    print(
        "wrote reviewed capability accounting: "
        f"{EXPECTED['normalizedAssignments']} assignments, "
        f"{EXPECTED['namespaceAliasExclusions']} explicit namespace exclusions"
    )


if __name__ == "__main__":
    main()
