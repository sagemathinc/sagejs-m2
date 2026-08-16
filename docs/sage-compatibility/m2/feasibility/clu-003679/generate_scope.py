#!/usr/bin/env python3
"""Generate the exact frozen scope for M2 cluster ``clu-003679``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-003679"
HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]
CORPUS = REPOSITORY / "docs/sage-compatibility/generated/sage-10.9"
M2 = REPOSITORY / "docs/sage-compatibility/m2"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(paths: Iterable[Path]) -> Iterable[tuple[Path, dict[str, Any]]]:
    for path in sorted(paths):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                yield path, json.loads(line)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def only(rows: Iterable[dict[str, Any]], label: str) -> dict[str, Any]:
    selected = list(rows)
    if len(selected) != 1:
        raise RuntimeError(f"expected one {label}, found {len(selected)}")
    return selected[0]


def build_scope() -> dict[str, Any]:
    cluster_paths = list((CORPUS / "clusters").glob("reviewed-clusters-*.jsonl.gz"))
    reviewed = only(
        (row for _, row in read_jsonl(cluster_paths) if row["id"] == CLUSTER_ID),
        "reviewed cluster",
    )
    operation_ids = set(reviewed["operationIds"])
    occurrence_ids = set(reviewed["occurrenceIds"])

    canonical_operations = {
        row["id"]: row
        for _, row in read_jsonl(
            (CORPUS / "clusters").glob("canonical-operations-*.jsonl.gz")
        )
        if row["id"] in operation_ids
    }
    if set(canonical_operations) != operation_ids:
        raise RuntimeError("canonical operation frame is incomplete")

    occurrences: dict[str, dict[str, Any]] = {}
    selected_shards: set[Path] = set()
    for path, row in read_jsonl(
        (CORPUS / "clusters").glob("input-occurrences-*.jsonl.gz")
    ):
        if row["id"] not in occurrence_ids:
            continue
        if row["id"] in occurrences:
            raise RuntimeError(f"duplicate occurrence {row['id']}")
        occurrences[row["id"]] = row
        selected_shards.add(path)
    if set(occurrences) != occurrence_ids:
        raise RuntimeError("authoritative occurrence frame is incomplete")

    operations = []
    for operation_id in sorted(operation_ids):
        operation = canonical_operations[operation_id]
        selected = [occurrences[item] for item in operation["occurrenceIds"]]
        if any(row["doctestName"] != operation["owner"] for row in selected):
            raise RuntimeError(f"owner mismatch for {operation_id}")
        operations.append(
            {
                "id": operation_id,
                "kind": operation["kind"],
                "module": operation["module"],
                "owner": operation["owner"],
                "occurrences": [
                    {
                        "id": row["id"],
                        "path": row["path"],
                        "line": row["line"],
                        "groupStartLine": row["groupStartLine"],
                        "endLine": row["endLine"],
                        "kind": row["kind"],
                        "nativeDisposition": row["nativeDisposition"],
                        "sourceSha256": row["sourceSha256"],
                        "sourceFileSha256": row["provenance"]["sourceFileSha256"],
                    }
                    for row in selected
                ],
            }
        )

    source_hashes = {
        row["provenance"]["sourceFileSha256"] for row in occurrences.values()
    }
    source_paths = {row["path"] for row in occurrences.values()}
    if source_hashes != {
        "31827088a588a05d4c67e2667d53172fc25c4ea6b241c7476f2d2badf787e564"
    } or source_paths != {"src/sage/quadratic_forms/ternary.pyx"}:
        raise RuntimeError("unexpected pinned Sage source frame")

    selection_path = M2 / "pilot-selection.json"
    selection = only(
        (
            row
            for row in read_json(selection_path)["clusters"]
            if row["clusterId"] == CLUSTER_ID
        ),
        "pilot selection",
    )
    workflow_path = M2 / "generated/workflows/pilot-workflows.jsonl.gz"
    workflow = only(
        (row for _, row in read_jsonl([workflow_path]) if row["clusterId"] == CLUSTER_ID),
        "pilot workflow",
    )
    trace_path = M2 / "generated/traces/workflow-results.jsonl.gz"
    trace = only(
        (row for _, row in read_jsonl([trace_path]) if row["clusterId"] == CLUSTER_ID),
        "pilot trace",
    )
    assessment_path = M2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    initial_assessment = only(
        (
            row
            for _, row in read_jsonl([assessment_path])
            if row["clusterId"] == CLUSTER_ID
        ),
        "initial assessment",
    )

    manifest_path = CORPUS / "clusters/manifest.json"
    manifest = read_json(manifest_path)
    manifest_rows = {row["name"]: row for row in manifest["artifacts"]}
    shard_receipts = []
    for path in sorted(selected_shards):
        row = manifest_rows[path.name]
        if sha256(path) != row["compressedSha256"]:
            raise RuntimeError(f"compressed shard hash mismatch: {path.name}")
        shard_receipts.append(
            {
                "path": path.relative_to(CORPUS).as_posix(),
                "rows": row["rows"],
                "compressedBytes": row["compressedBytes"],
                "compressedSha256": row["compressedSha256"],
                "uncompressedBytes": row["uncompressedBytes"],
                "uncompressedSha256": row["uncompressedSha256"],
            }
        )

    operation_count = len(operations)
    occurrence_count = sum(len(row["occurrences"]) for row in operations)
    gates = {
        "reviewedClusterBound": operation_ids == set(reviewed["operationIds"]),
        "allOperationsAccounted": operation_count == selection["operationCount"] == 15,
        "allOccurrencesAccounted": occurrence_count == selection["occurrenceCount"] == 111,
        "singlePinnedSourceBound": len(source_paths) == len(source_hashes) == 1,
        "everyHistoricalClueResolved": not selection["historicalProviderClues"],
        "everyFocusedClueResolved": not selection["focusedProviderClues"],
        "pilotWorkflowPassed": trace["status"] == "passed",
    }
    if not all(gates.values()):
        raise RuntimeError(f"scope gate failed: {gates}")

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-scope",
        "clusterId": CLUSTER_ID,
        "portfolioId": reviewed["portfolioId"],
        "title": selection["title"],
        "selection": selection,
        "m1Review": reviewed["review"],
        "counts": {
            "operations": operation_count,
            "occurrences": occurrence_count,
            "historicalProviderClues": 0,
            "focusedProviderClues": 0,
        },
        "sourceFiles": [
            {"path": next(iter(source_paths)), "sha256": next(iter(source_hashes))}
        ],
        "operations": operations,
        "authoritativeInputOccurrenceShards": shard_receipts,
        "staticProviderClueResolution": {
            "historical": [],
            "focused": [],
            "conclusion": "The exact static corpus attributes no provider clue to the selected Cython source; this is not dynamic proof of provider-free execution.",
        },
        "representativeWorkflow": {
            "workflowId": workflow["workflowId"],
            "coverageKind": workflow["coverageKind"],
            "selectedOperationIds": workflow["selectedOperationIds"],
            "source": workflow["source"],
            "traceStatus": trace["status"],
            "statementComparisons": initial_assessment["statementComparisons"],
            "nativeCallsByProvider": initial_assessment["nativeCallsByProvider"],
            "wallNanoseconds": trace["wallNanoseconds"],
            "maxRssKilobytesAfter": trace["maxRssKilobytesAfter"],
            "initialRecommendation": initial_assessment["recommendedNextDisposition"],
        },
        "receipts": {
            "selectionFileSha256": sha256(selection_path),
            "reviewedClusterCanonicalSha256": canonical_sha256(reviewed),
            "workflowCanonicalSha256": canonical_sha256(workflow),
            "traceCanonicalSha256": canonical_sha256(trace),
            "initialAssessmentCanonicalSha256": canonical_sha256(initial_assessment),
            "clusterManifestSha256": sha256(manifest_path),
        },
        "gates": gates,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=HERE / "scope.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = json.dumps(build_scope(), indent=2) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text(encoding="utf-8") != rendered:
            raise SystemExit(f"stale scope receipt: {args.output}")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
