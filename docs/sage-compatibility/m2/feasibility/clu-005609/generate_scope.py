#!/usr/bin/env python3
"""Generate the exact M1/M2 scope receipt for ``clu-005609``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-005609"
FOCUSED_RESOLUTIONS = {
    "backend-clue:64ef88e0bdc1a05d7f7f2b7d": (
        "representation-declaration-outside-selected-operation"
    ),
    "backend-clue:dd1ba05c6ef362cd47b2db2c": (
        "representation-declaration-outside-selected-operation"
    ),
    "backend-clue:9913b2140be904b2fd1b9bf9": (
        "module-import-outside-selected-operation"
    ),
    "backend-clue:634f5e683e9308d13f3b24f1": (
        "different-owner-unreachable-from-selected-operation"
    ),
}


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def uncompressed_receipt(path: Path) -> dict[str, int | str]:
    digest = hashlib.sha256()
    byte_count = 0
    row_count = 0
    with gzip.open(path, "rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            byte_count += len(chunk)
            row_count += chunk.count(b"\n")
    return {
        "bytes": byte_count,
        "rows": row_count,
        "sha256": digest.hexdigest(),
    }


def only(rows: Iterable[dict[str, Any]], predicate: Any, label: str) -> dict[str, Any]:
    selected = [row for row in rows if predicate(row)]
    if len(selected) != 1:
        raise RuntimeError(f"expected one {label}, found {len(selected)}")
    return selected[0]


def generate(repo_root: Path) -> dict[str, Any]:
    cluster_dir = Path(__file__).resolve().parent
    m2 = repo_root / "docs/sage-compatibility/m2"
    corpus = repo_root / "docs/sage-compatibility/generated/sage-10.9"
    frame_path = cluster_dir / "operation-frame.json"
    frame = json.loads(frame_path.read_text(encoding="utf-8"))
    selection_path = m2 / "pilot-selection.json"
    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    selected_cluster = only(
        selection["clusters"], lambda row: row["clusterId"] == CLUSTER_ID, "selection"
    )

    canonical_operations: dict[str, dict[str, Any]] = {}
    for path in sorted((corpus / "clusters").glob("canonical-operations-*.jsonl.gz")):
        for row in jsonl(path):
            if row["id"] in {operation["id"] for operation in frame["operations"]}:
                canonical_operations[row["id"]] = row
    reviewed_cluster = None
    for path in sorted((corpus / "clusters").glob("reviewed-clusters-*.jsonl.gz")):
        for row in jsonl(path):
            if row["id"] == CLUSTER_ID:
                if reviewed_cluster is not None:
                    raise RuntimeError("duplicate reviewed cluster")
                reviewed_cluster = row
    if reviewed_cluster is None:
        raise RuntimeError("missing reviewed cluster")

    frame_occurrences = {
        occurrence["id"]: {
            "owner": operation["owner"],
            "path": operation["source"],
            "line": occurrence["line"],
        }
        for operation in frame["operations"]
        for occurrence in operation["occurrences"]
    }
    cluster_manifest_path = corpus / "clusters/manifest.json"
    cluster_manifest = json.loads(cluster_manifest_path.read_text(encoding="utf-8"))
    manifest_artifacts = {row["name"]: row for row in cluster_manifest["artifacts"]}
    authoritative_occurrences: dict[str, dict[str, Any]] = {}
    authoritative_shards: dict[str, dict[str, Any]] = {}
    for path in sorted((corpus / "clusters").glob("input-occurrences-*.jsonl.gz")):
        selected_in_shard = False
        for row in jsonl(path):
            if row["id"] not in frame_occurrences:
                continue
            if row["id"] in authoritative_occurrences:
                raise RuntimeError(f"duplicate authoritative occurrence {row['id']}")
            expected = frame_occurrences[row["id"]]
            observed = {
                "owner": row["doctestName"],
                "path": row["path"],
                "line": row["line"],
            }
            if observed != expected:
                raise RuntimeError(
                    f"authoritative occurrence mismatch for {row['id']}: "
                    f"{observed!r} != {expected!r}"
                )
            source_file_sha256 = row["provenance"]["sourceFileSha256"]
            if len(row["sourceSha256"]) != 64 or any(
                character not in "0123456789abcdef" for character in row["sourceSha256"]
            ):
                raise RuntimeError(f"invalid logical source SHA for {row['id']}")
            expected_file_sha256 = (
                "113a58634d1c69bdaad604a82122e0ec1791394c20284312835e4472344c83af"
                if row["path"].endswith("padic_generic_element.pyx")
                else "972e4864bcee513a9dd7708830e0b25b2fe9fb474a4d3f82922c2c003fd0ff4b"
            )
            if source_file_sha256 != expected_file_sha256:
                raise RuntimeError(f"source file SHA mismatch for {row['id']}")
            authoritative_occurrences[row["id"]] = {
                "id": row["id"],
                **observed,
                "sourceSha256": row["sourceSha256"],
                "sourceFileSha256": source_file_sha256,
                "inputShard": path.name,
            }
            selected_in_shard = True
        if selected_in_shard:
            manifest_row = manifest_artifacts.get(path.name)
            if manifest_row is None:
                raise RuntimeError(f"input-occurrence shard absent from manifest: {path.name}")
            compressed_sha256 = sha256(path.read_bytes())
            if compressed_sha256 != manifest_row["compressedSha256"]:
                raise RuntimeError(f"input-occurrence shard digest mismatch: {path.name}")
            expanded = uncompressed_receipt(path)
            if expanded != {
                "bytes": manifest_row["uncompressedBytes"],
                "rows": manifest_row["rows"],
                "sha256": manifest_row["uncompressedSha256"],
            }:
                raise RuntimeError(
                    f"input-occurrence shard uncompressed receipt mismatch: {path.name}"
                )
            authoritative_shards[path.name] = {
                "path": f"clusters/{path.name}",
                "compressedBytes": manifest_row["compressedBytes"],
                "compressedSha256": compressed_sha256,
                "uncompressedBytes": manifest_row["uncompressedBytes"],
                "uncompressedSha256": manifest_row["uncompressedSha256"],
                "rows": manifest_row["rows"],
            }

    frame_ids = {operation["id"] for operation in frame["operations"]}
    occurrence_ids = {
        occurrence["id"]
        for operation in frame["operations"]
        for occurrence in operation["occurrences"]
    }
    if set(authoritative_occurrences) != occurrence_ids:
        missing = sorted(occurrence_ids - set(authoritative_occurrences))
        extra = sorted(set(authoritative_occurrences) - occurrence_ids)
        raise RuntimeError(
            f"authoritative occurrence frame incomplete: missing={missing}, extra={extra}"
        )
    if frame_ids != set(reviewed_cluster["operationIds"]):
        raise RuntimeError("operation frame does not match reviewed cluster")
    if occurrence_ids != set(reviewed_cluster["occurrenceIds"]):
        raise RuntimeError("occurrence frame does not match reviewed cluster")
    if set(canonical_operations) != frame_ids:
        raise RuntimeError("canonical operation frame is incomplete")
    for operation in frame["operations"]:
        canonical_row = canonical_operations[operation["id"]]
        if canonical_row["owner"] != operation["owner"]:
            raise RuntimeError(f"owner mismatch for {operation['id']}")
        if set(canonical_row["occurrenceIds"]) != {
            row["id"] for row in operation["occurrences"]
        }:
            raise RuntimeError(f"occurrence mismatch for {operation['id']}")

    workflow_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    workflow = only(
        jsonl(workflow_path), lambda row: row["clusterId"] == CLUSTER_ID, "workflow"
    )
    trace_path = m2 / "generated/traces/workflow-results.jsonl.gz"
    trace = only(
        jsonl(trace_path), lambda row: row["clusterId"] == CLUSTER_ID, "trace"
    )
    assessment_path = m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    initial_assessment = only(
        jsonl(assessment_path),
        lambda row: row["clusterId"] == CLUSTER_ID,
        "initial assessment",
    )

    backend_clues_path = corpus / "backend-attribution/backend-clues.jsonl.gz"
    focused_clues = []
    for row in jsonl(backend_clues_path):
        resolution = FOCUSED_RESOLUTIONS.get(row["clueId"])
        if resolution is None:
            continue
        focused_clues.append(
            {
                "clueId": row["clueId"],
                "providerId": row["provider"]["id"],
                "binding": row["binding"],
                "path": row["path"],
                "line": row["line"],
                "lexicalOwner": row["ownership"]["lexicalScope"]["qualifiedName"],
                "resolution": resolution,
                "authority": "static-lexical-clue-not-dynamic-call-proof",
            }
        )
    focused_clues.sort(key=lambda row: row["clueId"])
    if {row["clueId"] for row in focused_clues} != set(FOCUSED_RESOLUTIONS):
        raise RuntimeError("focused provider clue frame is incomplete")

    source_files = []
    for path in sorted({operation["source"] for operation in frame["operations"]}):
        expected_hash = (
            "113a58634d1c69bdaad604a82122e0ec1791394c20284312835e4472344c83af"
            if path.endswith("padic_generic_element.pyx")
            else "972e4864bcee513a9dd7708830e0b25b2fe9fb474a4d3f82922c2c003fd0ff4b"
        )
        source_files.append({"path": path, "sha256": expected_hash})

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-scope",
        "clusterId": CLUSTER_ID,
        "portfolioId": frame["portfolioId"],
        "title": frame["title"],
        "counts": {
            "operations": len(frame_ids),
            "occurrences": len(occurrence_ids),
            "historicalProviderClues": 0,
            "focusedProviderClues": len(focused_clues),
        },
        "selection": selected_cluster,
        "operations": frame["operations"],
        "authoritativeOccurrenceBindings": [
            authoritative_occurrences[occurrence_id]
            for occurrence_id in sorted(authoritative_occurrences)
        ],
        "authoritativeInputOccurrenceShards": [
            shard for _, shard in sorted(authoritative_shards.items())
        ],
        "sourceFiles": source_files,
        "focusedProviderClueResolutions": focused_clues,
        "historicalProviderClueResolutions": [],
        "representativeWorkflow": {
            "workflowId": workflow["workflowId"],
            "coverageKind": workflow["coverageKind"],
            "selectedOperationIds": workflow["selectedOperationIds"],
            "source": workflow["source"],
            "initialTraceStatus": trace["status"],
            "hardTimeoutSeconds": trace["hardTimeoutSeconds"],
            "completedStatements": len(trace["statementResults"]),
            "initialRecommendation": initial_assessment[
                "recommendedNextDisposition"
            ],
        },
        "receipts": {
            "operationFrameSha256": sha256(frame_path.read_bytes()),
            "selectionFileSha256": sha256(selection_path.read_bytes()),
            "reviewedClusterCanonicalSha256": sha256(canonical(reviewed_cluster)),
            "workflowCanonicalSha256": sha256(canonical(workflow)),
            "traceCanonicalSha256": sha256(canonical(trace)),
            "initialAssessmentCanonicalSha256": sha256(canonical(initial_assessment)),
            "backendCluesFileSha256": sha256(backend_clues_path.read_bytes()),
            "focusedProviderCluesCanonicalSha256": sha256(canonical(focused_clues)),
            "clusterManifestSha256": sha256(cluster_manifest_path.read_bytes()),
        },
        "gates": {
            "exactClusterBound": True,
            "allOperationsAccounted": len(frame_ids) == 5,
            "allOccurrencesAccounted": len(occurrence_ids) == 23,
            "everyHistoricalClueResolved": True,
            "everyFocusedClueResolved": len(focused_clues) == 4,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[5]
    )
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("scope.json"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = json.dumps(generate(args.repo_root.resolve()), indent=2) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text(encoding="utf-8") != result:
            raise SystemExit(f"stale scope receipt: {args.output}")
    else:
        args.output.write_text(result, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
