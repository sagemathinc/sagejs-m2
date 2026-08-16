#!/usr/bin/env python3
"""Generate the exact frozen authority receipt for ``clu-001160``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-001160"
MODULE = "sage.categories.coalgebras"
SOURCE_PATH = "src/sage/categories/coalgebras.py"
SOURCE_SHA256 = "b4aac7a8d2ca148b82a2844416552a87570770743de782c40a07b608ce71248d"
WORKFLOW_ID = "workflow-3dc2906d2446cfc73a07d7dd"


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def rows(path: Path) -> Iterable[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def only(values: Iterable[dict[str, Any]], key: str, value: str) -> dict[str, Any]:
    selected = [row for row in values if row.get(key) == value]
    if len(selected) != 1:
        raise ValueError(f"expected one {key}={value}; found {len(selected)}")
    return selected[0]


def receipt(path: Path, repo: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    result = {
        "path": path.relative_to(repo).as_posix(),
        "bytes": len(raw),
        "sha256": sha256(raw),
    }
    if path.suffix == ".gz":
        expanded = gzip.decompress(raw)
        result.update(
            {
                "uncompressedBytes": len(expanded),
                "uncompressedRows": len(expanded.splitlines()),
                "uncompressedSha256": sha256(expanded),
            }
        )
    return result


def generate(repo: Path) -> dict[str, Any]:
    corpus = repo / "docs/sage-compatibility/generated/sage-10.9"
    cluster_root = corpus / "clusters"
    m2 = repo / "docs/sage-compatibility/m2"

    reviewed_rows = []
    reviewed_shards = []
    for path in sorted(cluster_root.glob("reviewed-clusters-*.jsonl.gz")):
        found = [row for row in rows(path) if row["id"] == CLUSTER_ID]
        if found:
            reviewed_rows.extend(found)
            reviewed_shards.append(path)
    reviewed = only(reviewed_rows, "id", CLUSTER_ID)
    operation_ids = set(reviewed["operationIds"])
    occurrence_ids = set(reviewed["occurrenceIds"])

    operations: dict[str, dict[str, Any]] = {}
    occurrences: dict[str, dict[str, Any]] = {}
    authority_shards = set(reviewed_shards)
    for path in sorted(cluster_root.glob("canonical-operations-*.jsonl.gz")):
        for row in rows(path):
            if row["id"] in operation_ids:
                if row["id"] in operations:
                    raise ValueError("duplicate operation authority")
                operations[row["id"]] = row
                authority_shards.add(path)
    for path in sorted(cluster_root.glob("input-occurrences-*.jsonl.gz")):
        for row in rows(path):
            if row["id"] in occurrence_ids:
                if row["id"] in occurrences:
                    raise ValueError("duplicate occurrence authority")
                occurrences[row["id"]] = row
                authority_shards.add(path)
    if set(operations) != operation_ids or set(occurrences) != occurrence_ids:
        raise ValueError("canonical frame is incomplete")
    if {item for row in operations.values() for item in row["occurrenceIds"]} != occurrence_ids:
        raise ValueError("operation/occurrence relation is incomplete")
    if any(row["module"] != MODULE for row in operations.values()):
        raise ValueError("operation escaped reviewed module")

    candidate_path = corpus / "public-symbol-candidates.jsonl"
    candidate = only(
        (json.loads(line) for line in candidate_path.read_text().splitlines()),
        "module",
        MODULE,
    )
    if candidate["path"] != SOURCE_PATH or candidate["sourceSha256"] != SOURCE_SHA256:
        raise ValueError("source authority drift")

    selection_path = m2 / "pilot-selection.json"
    selection = only(json.loads(selection_path.read_text())["clusters"], "clusterId", CLUSTER_ID)
    workflow_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    workflow = only(rows(workflow_path), "clusterId", CLUSTER_ID)
    trace_path = m2 / "generated/traces/workflow-results.jsonl.gz"
    trace = only(rows(trace_path), "clusterId", CLUSTER_ID)
    initial_path = m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    initial = only(rows(initial_path), "clusterId", CLUSTER_ID)
    if workflow["workflowId"] != WORKFLOW_ID or trace["workflowId"] != WORKFLOW_ID:
        raise ValueError("workflow authority drift")

    clue_path = m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz"
    historical_clues = [row for row in rows(clue_path) if CLUSTER_ID in row["clusterIds"]]
    backend_path = corpus / "backend-attribution/backend-clues.jsonl.gz"
    source_clues = [row for row in rows(backend_path) if row.get("path") == SOURCE_PATH]
    provider_path = m2 / "generated/traces/native-provider-calls.jsonl.gz"
    provider_rows = [row for row in rows(provider_path) if row["workflowId"] == WORKFLOW_ID]
    selected_provider_rows = [row for row in provider_rows if row["tracePhase"] != "initialization"]
    initialization: dict[str, int] = {}
    for row in provider_rows:
        if row["tracePhase"] == "initialization":
            provider = row["providerId"]
            initialization[provider] = initialization.get(provider, 0) + row["count"]
    process_path = m2 / "generated/traces/process-events.jsonl.gz"
    process_rows = [row for row in rows(process_path) if row["workflowId"] == WORKFLOW_ID]

    gates = {
        "exactReviewedCluster": len(reviewed_rows) == 1,
        "allOperationsAccounted": len(operation_ids) == len(operations) == 15,
        "allOccurrencesAccounted": len(occurrence_ids) == len(occurrences) == 27,
        "sourceAuthorityBound": True,
        "staticProviderFrameExhausted": not historical_clues and not source_clues,
        "initialTracePassed": trace["status"] == "passed",
        "initialSelectedProviderFrameEmpty": not selected_provider_rows,
    }
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-exact-scope-receipt",
        "clusterId": CLUSTER_ID,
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
            "historicalClues": historical_clues,
            "sourceClues": source_clues,
            "disposition": "exact-empty-frame" if not historical_clues and not source_clues else "nonempty",
        },
        "initialWorkflowTrace": {
            "workflow": workflow,
            "result": trace,
            "initialAssessment": initial,
            "selectedProviderCalls": {},
            "initializationProviderCalls": dict(sorted(initialization.items())),
            "processEvents": process_rows,
        },
        "authorityReceipts": {
            "selection": receipt(selection_path, repo),
            "publicSymbolCandidates": receipt(candidate_path, repo),
            "workflow": receipt(workflow_path, repo),
            "trace": receipt(trace_path, repo),
            "providerTrace": receipt(provider_path, repo),
            "processTrace": receipt(process_path, repo),
            "historicalClues": receipt(clue_path, repo),
            "backendClues": receipt(backend_path, repo),
            "clusterShards": [receipt(path, repo) for path in sorted(authority_shards)],
        },
        "gates": gates,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[5])
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("scope.json"))
    args = parser.parse_args()
    encoded = json.dumps(generate(args.repo_root.resolve()), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit(f"stale scope: {args.output}")
    else:
        args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
