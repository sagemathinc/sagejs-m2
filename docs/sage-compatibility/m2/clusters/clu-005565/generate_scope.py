#!/usr/bin/env python3
"""Generate the exact frozen authority and trace scope for ``clu-005565``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-005565"
MODULE = "sage.homology.graded_resolution"
SOURCE_PATH = "src/sage/homology/graded_resolution.py"
SOURCE_SHA256 = "d9db6d799fda6f87a13b52d3b4f6450d602869d5addfc075698ea394db99e7ce"
WORKFLOW_ID = "workflow-a320edd2d2518571de8c70a2"
HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]
CORPUS = REPOSITORY / "docs/sage-compatibility/generated/sage-10.9"
M2 = REPOSITORY / "docs/sage-compatibility/m2"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_rows(paths: Iterable[Path]) -> Iterable[tuple[Path, dict[str, Any]]]:
    for path in sorted(paths):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                yield path, json.loads(line)


def only(rows: Iterable[dict[str, Any]], label: str) -> dict[str, Any]:
    selected = list(rows)
    if len(selected) != 1:
        raise RuntimeError(f"expected one {label}, found {len(selected)}")
    return selected[0]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha256(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def selected_rows_receipt(path: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    encoded = b"".join(
        json.dumps(row, sort_keys=True, separators=(",", ":")).encode() + b"\n"
        for row in rows
    )
    return {
        "path": path.relative_to(REPOSITORY).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
        "selectedRows": len(rows),
        "selectedRowsSha256": hashlib.sha256(encoded).hexdigest(),
    }


def build_scope() -> dict[str, Any]:
    cluster_root = CORPUS / "clusters"
    reviewed = only(
        (
            row
            for _, row in read_rows(cluster_root.glob("reviewed-clusters-*.jsonl.gz"))
            if row["id"] == CLUSTER_ID
        ),
        "reviewed cluster",
    )
    operation_ids = set(reviewed["operationIds"])
    occurrence_ids = set(reviewed["occurrenceIds"])

    operations: dict[str, dict[str, Any]] = {}
    operation_shards: set[Path] = set()
    for path, row in read_rows(cluster_root.glob("canonical-operations-*.jsonl.gz")):
        if row["id"] in operation_ids:
            if row["id"] in operations:
                raise RuntimeError(f"duplicate canonical operation {row['id']}")
            operations[row["id"]] = row
            operation_shards.add(path)
    if set(operations) != operation_ids:
        raise RuntimeError("canonical operation frame is incomplete")

    occurrences: dict[str, dict[str, Any]] = {}
    occurrence_shards: set[Path] = set()
    for path, row in read_rows(cluster_root.glob("input-occurrences-*.jsonl.gz")):
        if row["id"] in occurrence_ids:
            if row["id"] in occurrences:
                raise RuntimeError(f"duplicate occurrence {row['id']}")
            occurrences[row["id"]] = row
            occurrence_shards.add(path)
    if set(occurrences) != occurrence_ids:
        raise RuntimeError("authoritative occurrence frame is incomplete")
    occurrence_union = {
        occurrence_id
        for operation in operations.values()
        for occurrence_id in operation["occurrenceIds"]
    }
    if occurrence_union != occurrence_ids:
        raise RuntimeError("operation-to-occurrence union mismatch")

    source_candidates_path = CORPUS / "public-symbol-candidates.jsonl"
    source_candidate = only(
        (
            json.loads(line)
            for line in source_candidates_path.read_text(encoding="utf-8").splitlines()
            if json.loads(line).get("module") == MODULE
        ),
        "public-symbol source candidate",
    )
    if source_candidate["path"] != SOURCE_PATH or source_candidate["sourceSha256"] != SOURCE_SHA256:
        raise RuntimeError("pinned source candidate drift")

    for operation in operations.values():
        if operation["module"] != MODULE:
            raise RuntimeError("operation escaped the selected module")
    for occurrence in occurrences.values():
        if occurrence["documentedByModule"] != MODULE:
            raise RuntimeError("occurrence documentation module drift")
        provenance = occurrence["provenance"]
        if provenance["definitionPath"] not in (None, SOURCE_PATH):
            raise RuntimeError("unexpected definition path")
        if provenance["definitionSha256"] not in (None, SOURCE_SHA256):
            raise RuntimeError("unexpected definition digest")

    selection_path = M2 / "pilot-selection.json"
    selection = only(
        (row for row in read_json(selection_path)["clusters"] if row["clusterId"] == CLUSTER_ID),
        "pilot selection",
    )
    workflow_path = M2 / "generated/workflows/pilot-workflows.jsonl.gz"
    workflow = only(
        (row for _, row in read_rows([workflow_path]) if row["clusterId"] == CLUSTER_ID),
        "pilot workflow",
    )
    trace_path = M2 / "generated/traces/workflow-results.jsonl.gz"
    trace = only(
        (row for _, row in read_rows([trace_path]) if row["clusterId"] == CLUSTER_ID),
        "pilot workflow trace",
    )
    assessment_path = M2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    initial_assessment = only(
        (row for _, row in read_rows([assessment_path]) if row["clusterId"] == CLUSTER_ID),
        "initial assessment",
    )
    clue_path = M2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz"
    clues = [row for _, row in read_rows([clue_path]) if CLUSTER_ID in row["clusterIds"]]
    disposition_path = M2 / "generated/assessments/pilot-clue-dispositions.jsonl.gz"
    clue_dispositions = [
        row for _, row in read_rows([disposition_path]) if CLUSTER_ID in row["clusterIds"]
    ]
    provider_path = M2 / "generated/traces/native-provider-calls.jsonl.gz"
    provider_rows = [
        row for _, row in read_rows([provider_path]) if row["workflowId"] == WORKFLOW_ID
    ]
    process_path = M2 / "generated/traces/process-events.jsonl.gz"
    process_rows = [
        row for _, row in read_rows([process_path]) if row["workflowId"] == WORKFLOW_ID
    ]
    selected_provider_rows = [
        row for row in provider_rows if row["tracePhase"] != "initialization"
    ]
    initialization_provider_counts: dict[str, int] = {}
    for row in provider_rows:
        if row["tracePhase"] == "initialization":
            provider = row["providerId"]
            initialization_provider_counts[provider] = (
                initialization_provider_counts.get(provider, 0) + row["count"]
            )

    if workflow["workflowId"] != WORKFLOW_ID or trace["workflowId"] != WORKFLOW_ID:
        raise RuntimeError("workflow identity drift")
    if {row["clueId"] for row in clues} != {row["clueId"] for row in clue_dispositions}:
        raise RuntimeError("static clue disposition frame mismatch")
    if {row["providerId"] for row in clues} != {"singular"}:
        raise RuntimeError("unexpected historical provider frame")

    manifest = read_json(cluster_root / "manifest.json")
    manifest_rows = {row["name"]: row for row in manifest["artifacts"]}
    selected_shards = sorted(operation_shards | occurrence_shards)
    shard_receipts = []
    for path in selected_shards:
        row = manifest_rows[path.name]
        if sha256(path) != row["compressedSha256"]:
            raise RuntimeError(f"cluster shard digest mismatch: {path.name}")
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
    occurrence_count = len(occurrences)
    gates = {
        "reviewedClusterBound": set(reviewed["operationIds"]) == operation_ids,
        "allOperationsAccounted": operation_count == selection["operationCount"] == 4,
        "allOccurrencesAccounted": occurrence_count == selection["occurrenceCount"] == 4,
        "operationOccurrenceUnionExact": occurrence_union == occurrence_ids,
        "singlePinnedSourceBound": source_candidate["sourceSha256"] == SOURCE_SHA256,
        "allHistoricalCluesAccounted": len(clues) == selection["historicalProviderClues"]["singular"] == 13,
        "initialClueDispositionsAccounted": len(clue_dispositions) == len(clues),
        "pilotWorkflowPassed": trace["status"] == "passed",
        "initialWorkflowIsExplicitlyImportOnly": workflow["coverageKind"] == "import-only",
        "initialSelectedProviderCallsEmpty": not selected_provider_rows,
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
        "reviewedCluster": reviewed,
        "counts": {
            "operations": operation_count,
            "occurrences": occurrence_count,
            "historicalProviderClues": len(clues),
            "focusedProviderClues": sum(selection["focusedProviderClues"].values()),
        },
        "sourceAuthority": source_candidate,
        "operations": [operations[key] for key in sorted(operations)],
        "occurrences": [occurrences[key] for key in sorted(occurrences)],
        "historicalProviderClues": sorted(clues, key=lambda row: row["clueId"]),
        "initialClueDispositions": sorted(clue_dispositions, key=lambda row: row["clueId"]),
        "initialWorkflowTrace": {
            "workflow": workflow,
            "result": trace,
            "initialAssessment": initial_assessment,
            "selectedProviderCalls": selected_provider_rows,
            "initializationProviderCalls": dict(sorted(initialization_provider_counts.items())),
            "processEvents": process_rows,
            "qualification": "The frozen workflow imports the module only. Its zero selected-provider frame does not cover constructor, shifts, or betti semantics.",
        },
        "authorityReceipts": {
            "selection": selected_rows_receipt(selection_path, [selection]),
            "publicSymbolCandidates": selected_rows_receipt(source_candidates_path, [source_candidate]),
            "workflow": selected_rows_receipt(workflow_path, [workflow]),
            "trace": selected_rows_receipt(trace_path, [trace]),
            "initialAssessment": selected_rows_receipt(assessment_path, [initial_assessment]),
            "staticHistoricalClues": selected_rows_receipt(clue_path, clues),
            "initialClueDispositions": selected_rows_receipt(disposition_path, clue_dispositions),
            "nativeProviderCalls": selected_rows_receipt(provider_path, provider_rows),
            "processEvents": selected_rows_receipt(process_path, process_rows),
            "clusterManifestSha256": sha256(cluster_root / "manifest.json"),
            "clusterShards": shard_receipts,
            "reviewedClusterCanonicalSha256": canonical_sha256(reviewed),
            "workflowCanonicalSha256": canonical_sha256(workflow),
            "traceCanonicalSha256": canonical_sha256(trace),
        },
        "gates": gates,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=HERE / "scope.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = json.dumps(build_scope(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text(encoding="utf-8") != rendered:
            raise SystemExit(f"stale scope receipt: {args.output}")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
