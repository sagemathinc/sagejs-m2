#!/usr/bin/env python3
"""Build and validate the independent M1 public-symbol gap review overlay."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


SCHEMA_VERSION = 1
REVIEWER_ID = "codex-independent-public-symbol-gap-review"
REVIEW_REVISION = "m1-public-symbol-gap-review-v1"
SOURCE_MANIFEST_SHA256 = (
    "6524c33d5aed2759021cc2ef140bce0f883c2310d4ca280b028ecafe9e434de9"
)
EXPECTED_GAP_COUNTS = {
    "autodoc-import-target-unresolved": 264,
    "module-worker-crash": 29,
    "python-domain-registration-without-signature-occurrence": 8,
    "runtime-binary-not-comparable-to-pinned-source": 885,
    "runtime-definition-outside-pinned-sage-tree": 8,
    "runtime-definition-source-unavailable": 10368,
    "runtime-generated-package-file-without-pinned-source": 1,
    "runtime-signature-event-unavailable": 794,
    "runtime-source-hash-mismatch": 186,
    "static-public-candidate-not-runtime-observed": 1437,
    "static-public-candidate-outside-reference-frame": 1960,
}
EXPECTED_GAPS = sum(EXPECTED_GAP_COUNTS.values())
EXPECTED_SEMANTIC_GAP_GROUPS = 15548
EXPECTED_RUNTIME_GAPS = sum(
    count
    for reason, count in EXPECTED_GAP_COUNTS.items()
    if reason.startswith("runtime-")
)
SEMANTIC_GAP_IDENTITY_VERSION = "m1-semantic-gap-subject-v1"


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def js_canonical(value: Any) -> str:
    """Match the cluster generator's UTF-8 JavaScript JSON canonicalization."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def expected_cluster_occurrence_id(occurrence: dict[str, Any]) -> str:
    ordinal = occurrence["occurrenceIndex"]
    event = occurrence.get("autodocEvent") or {}
    identity = {
        "kind": "documented-public-symbol",
        "name": occurrence["name"],
        "objectType": occurrence["objectType"],
        "documentedByModule": occurrence.get("documentedByModule"),
        "signature": occurrence.get("signature"),
        "nodeIds": occurrence.get("nodeIds", []),
        "definitionLine": event.get("definitionLine"),
        "renderedSource": occurrence.get("renderedSource"),
        "renderedSourceLine": occurrence.get("renderedSourceLine"),
        "ordinal": ordinal,
    }
    return f"occ-symbol-{sha256(js_canonical(identity).encode())[:24]}"


def expected_gap_id(gap: dict[str, Any]) -> str:
    core = {
        key: value
        for key, value in gap.items()
        if key
        not in {
            "gapIndex",
            "gapId",
            "semanticGapId",
            "semanticGapIdentityVersion",
            "clusterAssignmentStatus",
        }
    }
    return f"gap-{sha256(canonical(core).encode())[:24]}"


def semantic_gap_identity(gap: dict[str, Any]) -> dict[str, Any]:
    """Independently reconstruct the stable subject identity for one gap."""
    fact_type = gap["factType"]
    subject = gap["subject"]
    identity: dict[str, Any] = {
        "identityVersion": SEMANTIC_GAP_IDENTITY_VERSION,
        "factType": fact_type,
        "subjectKind": gap["subjectKind"],
    }
    if fact_type.startswith("runtime-"):
        identity.update(
            {
                "module": gap["module"],
                "subject": {
                    "name": subject.get("name"),
                    "nodeIds": sorted(subject.get("nodeIds") or []),
                },
            }
        )
    elif fact_type == "module-worker-crash":
        identity["subject"] = {"module": subject["module"]}
    elif fact_type == "autodoc-import-target-unresolved":
        identity.update(
            {
                "module": gap["module"],
                "subject": {
                    key: subject.get(key) for key in ("kind", "target", "sourceModule")
                },
            }
        )
    elif fact_type.startswith("static-public-candidate-"):
        identity["subject"] = {
            key: subject.get(key) for key in ("module", "qualifiedName", "kind")
        }
    elif fact_type == "python-domain-registration-without-signature-occurrence":
        node_id = subject.get("nodeId")
        identity.update(
            {
                "module": gap["module"],
                "subject": {
                    "name": subject.get("name"),
                    "nodeIds": sorted([] if node_id is None else [node_id]),
                },
            }
        )
    else:
        raise ValueError(f"semantic gap identity has no rule for {fact_type}")
    return identity


def expected_semantic_gap_id(gap: dict[str, Any]) -> str:
    return f"semantic-gap-{sha256(canonical(semantic_gap_identity(gap)).encode())[:24]}"


def stable_gzip(data: bytes) -> bytes:
    target = io.BytesIO()
    with gzip.GzipFile(
        filename="", fileobj=target, mode="wb", compresslevel=9, mtime=0
    ) as stream:
        stream.write(data)
    return target.getvalue()


def read_jsonl_bytes(data: bytes, label: str) -> list[dict[str, Any]]:
    try:
        plain = gzip.decompress(data) if label.endswith(".gz") else data
        return [
            json.loads(line) for line in plain.decode().splitlines() if line.strip()
        ]
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"invalid JSONL artifact {label}: {error}") from error


def receipt(root: Path, path: Path, rows: int | None = None) -> dict[str, Any]:
    data = path.read_bytes()
    result = {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
    }
    if rows is not None:
        result["rows"] = rows
    return result


def verify_receipt(root: Path, item: dict[str, Any]) -> bytes:
    path = root / item["path"]
    data = path.read_bytes()
    if len(data) != item["bytes"] or sha256(data) != item["sha256"]:
        raise ValueError(f"input receipt mismatch: {item['path']}")
    return data


def verify_nested_artifact(directory: Path, item: dict[str, Any]) -> bytes:
    path = directory / item["name"]
    data = path.read_bytes()
    if len(data) != item["compressedBytes"]:
        raise ValueError(f"compressed byte receipt mismatch: {path}")
    if sha256(data) != item["compressedSha256"]:
        raise ValueError(f"compressed digest receipt mismatch: {path}")
    plain = gzip.decompress(data)
    if len(plain) != item["uncompressedBytes"]:
        raise ValueError(f"uncompressed byte receipt mismatch: {path}")
    if sha256(plain) != item["uncompressedSha256"]:
        raise ValueError(f"uncompressed digest receipt mismatch: {path}")
    if plain.count(b"\n") != item["rows"]:
        raise ValueError(f"row receipt mismatch: {path}")
    return data


def rows_for_prefix(
    directory: Path, manifest: dict[str, Any], prefix: str
) -> list[dict[str, Any]]:
    rows = []
    artifacts = sorted(
        (item for item in manifest["artifacts"] if item["name"].startswith(prefix)),
        key=lambda item: item["name"],
    )
    if not artifacts:
        raise ValueError(f"manifest has no {prefix} artifacts")
    for item in artifacts:
        data = verify_nested_artifact(directory, item)
        rows.extend(read_jsonl_bytes(data, item["name"]))
    return rows


def unique_by(
    rows: Iterable[dict[str, Any]], key: str, label: str
) -> dict[Any, dict[str, Any]]:
    result = {}
    for row in rows:
        identity = row[key]
        if identity in result:
            raise ValueError(f"duplicate {label}: {identity}")
        result[identity] = row
    return result


def load_source(root: Path) -> dict[str, Any]:
    source_dir = (
        root / "docs/sage-compatibility/generated/sage-10.9/public-symbol-accounting"
    )
    source_path = source_dir / "manifest.json"
    source_data = source_path.read_bytes()
    if sha256(source_data) != SOURCE_MANIFEST_SHA256:
        raise ValueError("public-symbol accounting manifest is not the reviewed source")
    source_manifest = json.loads(source_data)
    if source_manifest["authority"]["pinnedPublicSymbolAuthority"] is not False:
        raise ValueError("source improperly claims pinned public-symbol authority")
    if source_manifest["gates"]["pinnedPublicSymbolAuthority"] is not False:
        raise ValueError("source pinned-public-symbol gate must remain false")
    if not source_manifest["gates"]["oneToOneRuntimeClusterOccurrenceMapping"]:
        raise ValueError("source lacks exact runtime-to-cluster occurrence mapping")
    for item in source_manifest["inputs"]:
        verify_receipt(root, item)
    for item in source_manifest["artifacts"]:
        verify_nested_artifact(source_dir, item)

    accounting = rows_for_prefix(source_dir, source_manifest, "accounting-facts-")
    public_surface = rows_for_prefix(
        source_dir, source_manifest, "public-surface-facts-"
    )
    proposals = rows_for_prefix(
        source_dir, source_manifest, "proposed-gap-assignments-"
    )
    runtime_rows = [
        row
        for row in accounting
        if row["accountingKind"] == "runtime-object-occurrence"
    ]
    gap_rows = [
        row["gapFact"]
        for row in accounting
        if row["accountingKind"] == "typed-gap-fact"
    ]
    if len(runtime_rows) != 43857 or len(gap_rows) != EXPECTED_GAPS:
        raise ValueError("public-symbol accounting populations changed")
    surface_counts = Counter(row["factKind"] for row in public_surface)
    if surface_counts != Counter(
        {
            "runtime-object-occurrence": 43857,
            "public-symbol-gap": EXPECTED_GAPS,
            "namespace-export": 5002,
        }
    ):
        raise ValueError("normalized public-surface partition changed")
    if len(public_surface) != len(accounting) + 5002:
        raise ValueError("normalized public surface is not exhaustive")
    if [row["publicFactIndex"] for row in public_surface] != list(
        range(len(public_surface))
    ):
        raise ValueError("public fact indices are not contiguous and unique")
    if len({row["publicFactId"] for row in public_surface}) != len(public_surface):
        raise ValueError("public fact IDs are not unique")
    for index, accounting_row in enumerate(accounting):
        surface_row = public_surface[index]
        expected_id = (
            accounting_row["clusterOccurrenceId"]
            if accounting_row["accountingKind"] == "runtime-object-occurrence"
            else accounting_row["gapFact"]["gapId"]
        )
        if (
            surface_row["accountingFact"] != accounting_row
            or surface_row["publicFactId"] != expected_id
        ):
            raise ValueError(
                "accounting fact is not embedded exactly in public surface"
            )
    namespace_rows = public_surface[len(accounting) :]
    if any(
        row["factKind"] != "namespace-export"
        or row["semanticOperationStatus"] != "excluded-alias-provenance-fact"
        or row["eligibleForSemanticClustering"] is not False
        for row in namespace_rows
    ):
        raise ValueError(
            "namespace export lacks explicit semantic-clustering exclusion"
        )
    gaps = unique_by(gap_rows, "gapId", "gap ID")
    proposals_by_id = unique_by(proposals, "gapId", "gap proposal")
    if set(gaps) != set(proposals_by_id):
        raise ValueError("gap proposals do not cover every gap exactly once")
    if Counter(row["factType"] for row in gap_rows) != Counter(EXPECTED_GAP_COUNTS):
        raise ValueError("typed gap taxonomy or counts changed")
    if sorted(row["gapIndex"] for row in gap_rows) != list(range(EXPECTED_GAPS)):
        raise ValueError("gap indices are not contiguous and unique")
    for gap in gap_rows:
        if gap["gapId"] != expected_gap_id(gap):
            raise ValueError(f"unstable gap ID: {gap['gapId']}")
        if gap.get("semanticGapIdentityVersion") != SEMANTIC_GAP_IDENTITY_VERSION:
            raise ValueError(f"semantic gap identity version differs: {gap['gapId']}")
        if gap["semanticGapId"] != expected_semantic_gap_id(gap):
            raise ValueError(f"unstable semantic gap ID: {gap['semanticGapId']}")
        proposal = proposals_by_id[gap["gapId"]]
        if proposal["semanticGapId"] != gap["semanticGapId"]:
            raise ValueError(f"proposal semantic gap ID differs: {gap['gapId']}")
        if proposal["gapIndex"] != gap["gapIndex"]:
            raise ValueError(f"proposal gap index differs: {gap['gapId']}")

    runtime_by_index = {}
    cluster_occurrence_ids = set()
    accounting_ids = set()
    for row in accounting:
        if row["accountingId"] in accounting_ids:
            raise ValueError(f"duplicate accounting ID: {row['accountingId']}")
        accounting_ids.add(row["accountingId"])
    for row in runtime_rows:
        occurrence = row["runtimeOccurrence"]
        index = occurrence["occurrenceIndex"]
        if index in runtime_by_index:
            raise ValueError(f"duplicate runtime occurrence index: {index}")
        cluster_id = row["clusterOccurrenceId"]
        if cluster_id in cluster_occurrence_ids:
            raise ValueError(f"duplicate cluster occurrence ID: {cluster_id}")
        if cluster_id != expected_cluster_occurrence_id(occurrence):
            raise ValueError(f"unstable cluster occurrence ID: {cluster_id}")
        runtime_by_index[index] = row
        cluster_occurrence_ids.add(cluster_id)
    if sorted(runtime_by_index) != list(range(43857)):
        raise ValueError("runtime occurrence indices are not exact")

    cluster_receipts = [
        item
        for item in source_manifest["inputs"]
        if item["path"].endswith("clusters/manifest.json")
    ]
    if len(cluster_receipts) != 1:
        raise ValueError("source must bind exactly one cluster manifest")
    cluster_manifest_data = verify_receipt(root, cluster_receipts[0])
    cluster_manifest = json.loads(cluster_manifest_data)
    cluster_dir = root / Path(cluster_receipts[0]["path"]).parent
    assignments = rows_for_prefix(
        cluster_dir, cluster_manifest, "reviewed-assignments-"
    )
    clusters = rows_for_prefix(cluster_dir, cluster_manifest, "reviewed-clusters-")
    assignment_by_occurrence = unique_by(
        assignments, "occurrenceId", "reviewed occurrence assignment"
    )
    cluster_by_id = unique_by(clusters, "id", "reviewed cluster")

    return {
        "sourceDir": source_dir,
        "sourceManifest": source_manifest,
        "sourceManifestReceipt": receipt(root, source_path),
        "clusterManifestReceipt": receipt(root, cluster_dir / "manifest.json"),
        "gaps": gaps,
        "proposals": proposals_by_id,
        "runtimeByIndex": runtime_by_index,
        "assignmentByOccurrence": assignment_by_occurrence,
        "clusterById": cluster_by_id,
    }


def review_row(
    gap: dict[str, Any], proposal: dict[str, Any], source: dict[str, Any]
) -> dict[str, Any]:
    reason = gap["factType"]
    occurrence_index = gap["subject"].get("occurrenceIndex")
    is_runtime_gap = reason.startswith("runtime-")
    if is_runtime_gap:
        if occurrence_index is None or occurrence_index not in source["runtimeByIndex"]:
            raise ValueError(f"runtime gap lacks runtime occurrence: {gap['gapId']}")
        runtime = source["runtimeByIndex"][occurrence_index]
        occurrence_id = runtime["clusterOccurrenceId"]
        assignment = source["assignmentByOccurrence"].get(occurrence_id)
        if assignment is None or assignment["disposition"] != "assigned":
            raise ValueError(
                f"runtime gap lacks reviewed cluster assignment: {gap['gapId']}"
            )
        evidence_cluster_id = assignment["primaryClusterId"]
        cluster = source["clusterById"].get(evidence_cluster_id)
        if cluster is None:
            raise ValueError(
                f"runtime gap references unknown reviewed cluster: {gap['gapId']}"
            )
        if (
            proposal["proposalBasis"]
            != "related-runtime-occurrence-reviewed-assignment"
            or proposal["proposedClusterId"] != evidence_cluster_id
        ):
            raise ValueError(
                f"runtime gap proposal differs from direct reviewed evidence: {gap['gapId']}"
            )
        portfolio_evidence = {
            "status": "preserved-direct-reviewed-occurrence-context",
            "evidenceKind": "same-runtime-occurrence-reviewed-cluster-assignment",
            "clusterOccurrenceId": occurrence_id,
            "evidenceClusterId": evidence_cluster_id,
            "portfolioId": cluster["portfolioId"],
            "clusterReviewedBy": cluster["review"]["reviewedBy"],
            "clusterReviewRevision": cluster["review"]["revision"],
            "occurrenceAssignmentReviewRevision": assignment["reviewRevision"],
            "proposalBasis": proposal["proposalBasis"],
            "clusterAssignedToGap": False,
        }
        decision_reason = "runtime-context-insufficient-to-resolve-evidence-gap"
    else:
        proposed_cluster_id = proposal["proposedClusterId"]
        proposed_cluster = (
            source["clusterById"].get(proposed_cluster_id)
            if proposed_cluster_id is not None
            else None
        )
        if proposed_cluster_id is not None and proposed_cluster is None:
            raise ValueError(f"gap proposal references unknown cluster: {gap['gapId']}")
        portfolio_evidence = {
            "status": (
                "rejected-indirect-proposal"
                if proposed_cluster_id is not None
                else "no-cluster-evidence"
            ),
            "evidenceKind": proposal["proposalBasis"],
            "proposedClusterId": proposed_cluster_id,
            "proposedPortfolioId": (
                proposed_cluster["portfolioId"] if proposed_cluster else None
            ),
            "proposalAccepted": False,
        }
        decision_reason = "insufficient-direct-evidence-for-capability-cluster"

    return {
        "schemaVersion": SCHEMA_VERSION,
        "gapId": gap["gapId"],
        "semanticGapId": gap["semanticGapId"],
        "semanticGapIdentityVersion": SEMANTIC_GAP_IDENTITY_VERSION,
        "gapIndex": gap["gapIndex"],
        "gapReasonCode": reason,
        "gapAuthority": gap["authority"],
        "gapResolutionStatus": "unresolved",
        "clusterAssignmentStatus": "unresolved-evidence-gap",
        "primaryClusterId": None,
        "portfolioEvidence": portfolio_evidence,
        "review": {
            "reviewedBy": REVIEWER_ID,
            "reviewRevision": REVIEW_REVISION,
            "decisionReasonCode": decision_reason,
        },
        "resolvesCompatibilityGap": False,
        "promotesToPublicSymbol": False,
        "promotesToPinnedSourceAuthority": False,
    }


def build(root: Path) -> tuple[dict[str, Any], bytes]:
    source = load_source(root)
    rows = [
        review_row(
            source["gaps"][gap_id],
            source["proposals"][gap_id],
            source,
        )
        for gap_id in sorted(
            source["gaps"],
            key=lambda identity: source["gaps"][identity]["gapIndex"],
        )
    ]
    if (
        len(rows) != EXPECTED_GAPS
        or len({row["gapId"] for row in rows}) != EXPECTED_GAPS
    ):
        raise ValueError("review overlay does not cover every gap exactly once")
    if any(row["gapResolutionStatus"] != "unresolved" for row in rows):
        raise ValueError("review overlay may not resolve public-symbol gaps")
    if any(
        row["promotesToPublicSymbol"] or row["promotesToPinnedSourceAuthority"]
        for row in rows
    ):
        raise ValueError("review overlay may not promote public-symbol authority")
    runtime_context = sum(
        row["portfolioEvidence"]["status"]
        == "preserved-direct-reviewed-occurrence-context"
        for row in rows
    )
    if runtime_context != EXPECTED_RUNTIME_GAPS:
        raise ValueError("direct reviewed runtime-cluster context count changed")
    if any(row["primaryClusterId"] is not None for row in rows):
        raise ValueError("reviewed gaps may not receive a primary cluster")
    raw = b"".join((canonical(row) + "\n").encode() for row in rows)
    compressed = stable_gzip(raw)
    script_path = Path(__file__).resolve()
    artifact = {
        "name": "reviewed-gap-assignments.jsonl.gz",
        "rows": len(rows),
        "compressedBytes": len(compressed),
        "compressedSha256": sha256(compressed),
        "uncompressedBytes": len(raw),
        "uncompressedSha256": sha256(raw),
    }
    reason_counts = Counter(row["gapReasonCode"] for row in rows)
    assignment_counts = Counter(row["clusterAssignmentStatus"] for row in rows)
    semantic_multiplicities = Counter(row["semanticGapId"] for row in rows)
    semantic_multiplicity_histogram = Counter(semantic_multiplicities.values())
    semantic_preimages: dict[str, set[str]] = {}
    for gap in source["gaps"].values():
        semantic_preimages.setdefault(gap["semanticGapId"], set()).add(
            canonical(semantic_gap_identity(gap))
        )
    semantic_hash_collisions = {
        identity: preimages
        for identity, preimages in semantic_preimages.items()
        if len(preimages) != 1
    }
    if semantic_hash_collisions:
        raise ValueError("semantic gap identity hash collision")
    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "artifactKind": "m1-reviewed-public-symbol-gap-assignments",
        "sageCommit": source["sourceManifest"]["sageCommit"],
        "semanticGapIdentity": {
            "version": SEMANTIC_GAP_IDENTITY_VERSION,
            "cardinality": "repeatable-group-identity-not-a-row-primary-key",
            "snapshotRowJoinField": "gapId",
            "groupIdsSha256": sha256(
                "".join(
                    f"{value}\n" for value in sorted(semantic_multiplicities)
                ).encode()
            ),
            "multiplicitiesSha256": sha256(
                canonical(dict(sorted(semantic_multiplicities.items()))).encode()
            ),
        },
        "review": {
            "reviewedBy": REVIEWER_ID,
            "reviewRevision": REVIEW_REVISION,
            "sourceAccountingManifestSha256": SOURCE_MANIFEST_SHA256,
        },
        "authority": {
            "allGapFactsRemainUnresolved": True,
            "pinnedPublicSymbolAuthority": False,
            "normalizedPublicSurface": (
                "64,799 exact facts: runtime observations, unresolved gaps, and "
                "namespace alias/provenance facts"
            ),
            "namespaceExports": "excluded-from-semantic-operation-clustering",
            "clusterAssignments": "all-unresolved-evidence-gaps-with-no-primary-cluster",
            "portfolioEvidence": "context-only-not-a-gap-assignment",
            "staticCandidates": "lexical-candidates-not-public-api-assertions",
        },
        "policy": {
            "directRuntimeOccurrenceEvidence": "preserve-as-unassigned-context-only",
            "moduleMajorityProposal": "reject-as-insufficiently-specific",
            "noRuntimeClusterEvidence": "leave-cluster-unresolved",
            "publicSymbolPromotion": "forbidden",
            "pinnedSourceAuthorityPromotion": "forbidden",
        },
        "counts": {
            "reviewedGapFacts": len(rows),
            "semanticGapGroups": len(semantic_multiplicities),
            "repeatedSemanticGapObservations": len(rows) - len(semantic_multiplicities),
            "semanticGapMultiplicityHistogram": {
                str(multiplicity): groups
                for multiplicity, groups in sorted(
                    semantic_multiplicity_histogram.items()
                )
            },
            "unresolvedCompatibilityGaps": len(rows),
            "byGapReasonCode": dict(sorted(reason_counts.items())),
            "byClusterAssignmentStatus": dict(sorted(assignment_counts.items())),
        },
        "gates": {
            "sourceManifestExact": True,
            "sourceNormalizedPublicSurfaceExact": True,
            "namespaceExportsExcludedFromSemanticClustering": True,
            "allGapFactsReviewedExactlyOnce": True,
            "allGapFactsHaveSemanticGapIds": all(
                row["semanticGapId"].startswith("semantic-gap-") for row in rows
            ),
            "semanticGapIdentityVersionApplied": all(
                row["semanticGapIdentityVersion"] == SEMANTIC_GAP_IDENTITY_VERSION
                for row in rows
            ),
            "semanticGapMultiplicityAccounted": (
                len(semantic_multiplicities) == EXPECTED_SEMANTIC_GAP_GROUPS
                and sum(
                    multiplicity * groups
                    for multiplicity, groups in semantic_multiplicity_histogram.items()
                )
                == EXPECTED_GAPS
            ),
            "noSemanticGapHashCollisions": not semantic_hash_collisions,
            "allGapFactsRemainUnresolved": True,
            "allReasonCodesPreserved": reason_counts == Counter(EXPECTED_GAP_COUNTS),
            "directRuntimePortfolioContextExact": runtime_context
            == EXPECTED_RUNTIME_GAPS,
            "noGapHasPrimaryCluster": all(
                row["primaryClusterId"] is None for row in rows
            ),
            "noPublicSymbolPromotion": True,
            "pinnedPublicSymbolAuthority": False,
        },
        "inputs": {
            "publicSymbolAccountingManifest": source["sourceManifestReceipt"],
            "clusterManifest": source["clusterManifestReceipt"],
        },
        "reviewTool": receipt(root, script_path),
        "compression": {
            "algorithm": "gzip",
            "level": 9,
            "mtime": 0,
            "headerFilename": "",
        },
        "artifacts": [artifact],
    }
    return manifest, compressed


def expected_outputs(root: Path) -> dict[str, bytes]:
    manifest, artifact = build(root)
    return {
        "manifest.json": (
            json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        ).encode(),
        "reviewed-gap-assignments.jsonl.gz": artifact,
    }


def validate_output(root: Path, output: Path) -> None:
    expected = expected_outputs(root)
    actual_names = {path.name for path in output.iterdir() if path.is_file()}
    if actual_names != set(expected):
        raise ValueError("reviewed public-symbol gap artifact set differs")
    for name, data in expected.items():
        if (output / name).read_bytes() != data:
            raise ValueError(f"reviewed public-symbol gap artifact differs: {name}")


def write_output(root: Path, output: Path) -> None:
    expected = expected_outputs(root)
    output.mkdir(parents=True, exist_ok=True)
    for path in output.iterdir():
        if path.is_file():
            path.unlink()
    for name, data in expected.items():
        (output / name).write_bytes(data)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[3]
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "generated/sage-10.9/public-symbol-accounting/gap-review",
    )
    parser.add_argument("--write", action="store_true")
    arguments = parser.parse_args()
    root, output = arguments.root.resolve(), arguments.output.resolve()
    if arguments.write:
        write_output(root, output)
        print(f"wrote reviewed unresolved assignments for {EXPECTED_GAPS} gap facts")
    else:
        validate_output(root, output)
        print(f"reviewed unresolved assignments validated: {EXPECTED_GAPS} gap facts")


if __name__ == "__main__":
    main()
