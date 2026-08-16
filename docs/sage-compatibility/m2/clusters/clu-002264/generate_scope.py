#!/usr/bin/env python3
"""Generate exact authority, static, provider, and trace scope for clu-002264."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-002264"
MODULE = "sage.groups.indexed_free_group"
SOURCE_PATH = "src/sage/groups/indexed_free_group.py"
SOURCE_SHA256 = "95389a0dfd55542b99ae554f1b077d2dadb64266177170b870107e50f372321d"
WORKFLOW_ID = "workflow-e0fb9c6684238b57a10da7d3"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def rows(path: Path) -> Iterable[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def only(values: Iterable[dict[str, Any]], key: str, value: str) -> dict[str, Any]:
    selected = [row for row in values if row.get(key) == value]
    if len(selected) != 1:
        raise ValueError(f"expected one {key}={value}; found {len(selected)}")
    return selected[0]


def expanded_receipt(path: Path) -> dict[str, Any]:
    payload = gzip.decompress(path.read_bytes())
    return {
        "uncompressedBytes": len(payload),
        "uncompressedRows": len(payload.splitlines()),
        "uncompressedSha256": sha256_bytes(payload),
    }


def file_receipt(path: Path, display: str) -> dict[str, Any]:
    return {
        "path": display,
        "bytes": path.stat().st_size,
        "sha256": sha256_bytes(path.read_bytes()),
    }


def generate(repo: Path) -> dict[str, Any]:
    corpus = repo / "docs/sage-compatibility/generated/sage-10.9"
    m2 = repo / "docs/sage-compatibility/m2"
    cluster_root = corpus / "clusters"
    reviewed = None
    reviewed_shard = None
    for path in sorted(cluster_root.glob("reviewed-clusters-*.jsonl.gz")):
        selected = [row for row in rows(path) if row["id"] == CLUSTER_ID]
        if selected:
            if reviewed is not None or len(selected) != 1:
                raise ValueError("reviewed cluster is not unique")
            reviewed, reviewed_shard = selected[0], path
    if reviewed is None or reviewed_shard is None:
        raise ValueError("reviewed cluster missing")
    operation_ids = set(reviewed["operationIds"])
    occurrence_ids = set(reviewed["occurrenceIds"])

    operations: dict[str, dict[str, Any]] = {}
    operation_shards: dict[str, Path] = {}
    for path in sorted(cluster_root.glob("canonical-operations-*.jsonl.gz")):
        for row in rows(path):
            if row["id"] in operation_ids:
                if row["id"] in operations:
                    raise ValueError("duplicate canonical operation")
                operations[row["id"]] = row
                operation_shards[path.name] = path
    if set(operations) != operation_ids:
        raise ValueError("canonical operation set mismatch")
    if {item for row in operations.values() for item in row["occurrenceIds"]} != occurrence_ids:
        raise ValueError("operation occurrence union mismatch")
    if any(row["module"] != MODULE for row in operations.values()):
        raise ValueError("operation module escaped selected boundary")

    occurrences: dict[str, dict[str, Any]] = {}
    occurrence_shards: dict[str, Path] = {}
    for path in sorted(cluster_root.glob("input-occurrences-*.jsonl.gz")):
        for row in rows(path):
            if row["id"] in occurrence_ids:
                if row["id"] in occurrences:
                    raise ValueError("duplicate authoritative occurrence")
                occurrences[row["id"]] = row
                occurrence_shards[path.name] = path
    if set(occurrences) != occurrence_ids:
        raise ValueError("authoritative occurrence set mismatch")
    for occurrence in occurrences.values():
        if occurrence["documentedByModule"] != MODULE:
            raise ValueError("occurrence documentation module mismatch")
        provenance = occurrence["provenance"]
        if provenance["definitionPath"] not in (None, SOURCE_PATH):
            raise ValueError("unexpected definition path")
        if provenance["definitionSha256"] not in (None, SOURCE_SHA256):
            raise ValueError("unexpected definition digest")

    candidate_path = corpus / "public-symbol-candidates.jsonl"
    candidate = only(
        (json.loads(line) for line in candidate_path.read_text().splitlines()),
        "module",
        MODULE,
    )
    if candidate["sourceSha256"] != SOURCE_SHA256 or candidate["path"] != SOURCE_PATH:
        raise ValueError("public-symbol source candidate mismatch")

    selection_path = m2 / "pilot-selection.json"
    selection = only(json.loads(selection_path.read_text())["clusters"], "clusterId", CLUSTER_ID)
    workflow_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    workflow = only(rows(workflow_path), "clusterId", CLUSTER_ID)
    trace_path = m2 / "generated/traces/workflow-results.jsonl.gz"
    trace = only(rows(trace_path), "clusterId", CLUSTER_ID)
    assessment_path = m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    initial = only(rows(assessment_path), "clusterId", CLUSTER_ID)
    if workflow["workflowId"] != WORKFLOW_ID or trace["workflowId"] != WORKFLOW_ID:
        raise ValueError("workflow binding mismatch")

    clue_path = m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz"
    historical_clues = [row for row in rows(clue_path) if CLUSTER_ID in row["clusterIds"]]
    backend_path = corpus / "backend-attribution/backend-clues.jsonl.gz"
    source_clues = [row for row in rows(backend_path) if row.get("path") == SOURCE_PATH]
    if historical_clues or source_clues:
        raise ValueError("unexpected static provider clue")

    provider_path = m2 / "generated/traces/native-provider-calls.jsonl.gz"
    provider_rows = [row for row in rows(provider_path) if row["workflowId"] == WORKFLOW_ID]
    process_path = m2 / "generated/traces/process-events.jsonl.gz"
    process_rows = [row for row in rows(process_path) if row["workflowId"] == WORKFLOW_ID]
    selected_provider_rows = [row for row in provider_rows if row["tracePhase"] != "initialization"]
    initialization_counts: dict[str, int] = {}
    for row in provider_rows:
        if row["tracePhase"] == "initialization":
            provider = row["providerId"]
            initialization_counts[provider] = initialization_counts.get(provider, 0) + row["count"]
    if selected_provider_rows:
        raise ValueError("initial import trace unexpectedly crosses a provider")

    shard_receipts = []
    for path in sorted({reviewed_shard, *operation_shards.values(), *occurrence_shards.values()}):
        shard_receipts.append(
            {
                **file_receipt(path, f"clusters/{path.name}"),
                **expanded_receipt(path),
            }
        )

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-exact-scope-receipt",
        "clusterId": CLUSTER_ID,
        "portfolioId": reviewed["portfolioId"],
        "title": reviewed["title"],
        "counts": {
            "operations": len(operation_ids),
            "occurrences": len(occurrence_ids),
            "historicalProviderClues": len(historical_clues),
            "sourceProviderClues": len(source_clues),
        },
        "reviewedCluster": reviewed,
        "selection": selection,
        "sourceAuthority": candidate,
        "operations": [operations[key] for key in sorted(operations)],
        "occurrences": [occurrences[key] for key in sorted(occurrences)],
        "staticProviderFrame": {
            "historicalClues": [],
            "sourceClues": [],
            "disposition": "exact-empty-frame",
        },
        "initialWorkflowTrace": {
            "workflow": workflow,
            "result": trace,
            "selectedProviderCalls": {},
            "initializationProviderCalls": dict(sorted(initialization_counts.items())),
            "processEvents": process_rows,
            "initialAssessment": initial,
        },
        "authorityReceipts": {
            "selection": file_receipt(selection_path, "docs/sage-compatibility/m2/pilot-selection.json"),
            "publicSymbolCandidates": file_receipt(candidate_path, "docs/sage-compatibility/generated/sage-10.9/public-symbol-candidates.jsonl"),
            "workflow": file_receipt(workflow_path, "docs/sage-compatibility/m2/generated/workflows/pilot-workflows.jsonl.gz"),
            "trace": file_receipt(trace_path, "docs/sage-compatibility/m2/generated/traces/workflow-results.jsonl.gz"),
            "providerTrace": file_receipt(provider_path, "docs/sage-compatibility/m2/generated/traces/native-provider-calls.jsonl.gz"),
            "processTrace": file_receipt(process_path, "docs/sage-compatibility/m2/generated/traces/process-events.jsonl.gz"),
            "historicalClues": file_receipt(clue_path, "docs/sage-compatibility/m2/generated/workflows/pilot-static-historical-clues.jsonl.gz"),
            "backendClues": file_receipt(backend_path, "docs/sage-compatibility/generated/sage-10.9/backend-attribution/backend-clues.jsonl.gz"),
            "clusterShards": shard_receipts,
            "reviewedClusterCanonicalSha256": sha256_bytes(canonical(reviewed)),
            "workflowCanonicalSha256": sha256_bytes(canonical(workflow)),
            "traceCanonicalSha256": sha256_bytes(canonical(trace)),
        },
        "gates": {
            "exactReviewedCluster": True,
            "allOperationsAccounted": len(operation_ids) == 15,
            "allOccurrencesAccounted": len(occurrence_ids) == 19,
            "sourceAuthorityBound": True,
            "staticCluesExhausted": not historical_clues and not source_clues,
            "initialTracePassed": trace["status"] == "passed",
            "initialSelectedProviderFrameEmpty": not selected_provider_rows,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[5])
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("scope.json"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    payload = json.dumps(generate(args.repo_root.resolve()), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != payload:
            raise SystemExit(f"stale scope: {args.output}")
    else:
        args.output.write_text(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
