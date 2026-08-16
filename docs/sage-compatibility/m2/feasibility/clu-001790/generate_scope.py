#!/usr/bin/env python3
"""Generate the frozen M2 authority frame for ``clu-001790``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-001790"
WORKFLOW_ID = "workflow-9d6848233d1b8eb18b6c2ac3"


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
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    if path.suffix == ".gz":
        expanded = gzip.decompress(raw)
        result.update(
            {
                "uncompressedBytes": len(expanded),
                "uncompressedRows": len(expanded.splitlines()),
                "uncompressedSha256": hashlib.sha256(expanded).hexdigest(),
            }
        )
    return result


def generate(repo: Path) -> dict[str, Any]:
    corpus = repo / "docs/sage-compatibility/generated/sage-10.9"
    clusters = corpus / "clusters"
    m2 = repo / "docs/sage-compatibility/m2"
    reviewed_rows: list[dict[str, Any]] = []
    authority_shards: set[Path] = set()
    for path in sorted(clusters.glob("reviewed-clusters-*.jsonl.gz")):
        found = [row for row in rows(path) if row["id"] == CLUSTER_ID]
        reviewed_rows.extend(found)
        if found:
            authority_shards.add(path)
    reviewed = only(reviewed_rows, "id", CLUSTER_ID)
    operation_ids = set(reviewed["operationIds"])
    occurrence_ids = set(reviewed["occurrenceIds"])
    operations: dict[str, dict[str, Any]] = {}
    occurrences: dict[str, dict[str, Any]] = {}
    assignments: dict[str, dict[str, Any]] = {}
    for pattern, wanted, output in (
        ("canonical-operations-*.jsonl.gz", operation_ids, operations),
        ("input-occurrences-*.jsonl.gz", occurrence_ids, occurrences),
        ("reviewed-assignments-*.jsonl.gz", occurrence_ids, assignments),
    ):
        key = "occurrenceId" if pattern.startswith("reviewed") else "id"
        for path in sorted(clusters.glob(pattern)):
            found = [row for row in rows(path) if row.get(key) in wanted]
            if found:
                authority_shards.add(path)
            for row in found:
                if row[key] in output:
                    raise ValueError(f"duplicate authority row: {row[key]}")
                output[row[key]] = row
    if set(operations) != operation_ids or set(occurrences) != occurrence_ids:
        raise ValueError("canonical frame is incomplete")
    if set(assignments) != occurrence_ids:
        raise ValueError("assignment frame is incomplete")
    if {item for row in operations.values() for item in row["occurrenceIds"]} != occurrence_ids:
        raise ValueError("operation/occurrence relation is incomplete")
    for operation in operations.values():
        if any(occurrences[item]["doctestName"] != operation["doctestName"] for item in operation["occurrenceIds"]):
            raise ValueError(f"doctest owner mismatch: {operation['id']}")

    candidate_path = corpus / "public-symbol-candidates.jsonl"
    candidates = [json.loads(line) for line in candidate_path.read_text().splitlines()]
    modules = {row["module"] for row in operations.values()}
    source_authority = sorted(
        (row for row in candidates if row.get("module") in modules), key=lambda row: row["module"]
    )
    if {row["module"] for row in source_authority} != modules:
        raise ValueError("source authority frame is incomplete")
    source_paths = {row["path"] for row in source_authority}

    selection_path = m2 / "pilot-selection.json"
    selection = only(json.loads(selection_path.read_text())["clusters"], "clusterId", CLUSTER_ID)
    workflow_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    workflow = only(rows(workflow_path), "clusterId", CLUSTER_ID)
    trace_path = m2 / "generated/traces/workflow-results.jsonl.gz"
    trace = only(rows(trace_path), "clusterId", CLUSTER_ID)
    assessment_path = m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    initial = only(rows(assessment_path), "clusterId", CLUSTER_ID)
    if workflow["workflowId"] != WORKFLOW_ID or trace["workflowId"] != WORKFLOW_ID:
        raise ValueError("workflow authority drift")

    historical_path = m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz"
    historical = [row for row in rows(historical_path) if CLUSTER_ID in row["clusterIds"]]
    clue_ids = {row["clueId"] for row in historical}
    dispositions_path = m2 / "generated/assessments/pilot-clue-dispositions.jsonl.gz"
    dispositions = [row for row in rows(dispositions_path) if row["clueId"] in clue_ids]
    backend_path = corpus / "backend-attribution/backend-clues.jsonl.gz"
    source_clues = [row for row in rows(backend_path) if row.get("path") in source_paths]
    provider_path = m2 / "generated/traces/native-provider-calls.jsonl.gz"
    provider_rows = [row for row in rows(provider_path) if row["workflowId"] == WORKFLOW_ID]
    callsite_path = m2 / "generated/assessments/pilot-native-callsites.jsonl.gz"
    callsites = [row for row in rows(callsite_path) if row["workflowId"] == WORKFLOW_ID]
    process_path = m2 / "generated/traces/process-events.jsonl.gz"
    process_rows = [row for row in rows(process_path) if row["workflowId"] == WORKFLOW_ID]
    selected_provider_rows = [row for row in provider_rows if row["tracePhase"] != "initialization"]
    initialization: dict[str, int] = {}
    for row in provider_rows:
        if row["tracePhase"] == "initialization":
            provider = row["providerId"]
            initialization[provider] = initialization.get(provider, 0) + row["count"]

    gates = {
        "exactReviewedCluster": len(reviewed_rows) == 1,
        "allOperationsAccounted": len(operation_ids) == len(operations) == 17,
        "allOccurrencesAccounted": len(occurrence_ids) == len(occurrences) == 108,
        "allAssignmentsAccounted": len(assignments) == 108
        and all(row["primaryClusterId"] == CLUSTER_ID for row in assignments.values()),
        "allSourceModulesBound": len(modules) == len(source_authority) == 4,
        "historicalClueFrameBound": not historical and not dispositions,
        "sourceClueFrameBound": not source_clues,
        "initialTracePassed": trace["status"] == "passed",
        "initialWorkflowIsImportOnly": workflow["coverageKind"] == "import-only",
        "initialSelectedProviderFrameEmpty": not selected_provider_rows,
        "initialProviderRowsBound": len(provider_rows) == len(callsites) == 13
        and initialization == {"pari": 11, "singular": 4},
        "initialProcessRowsBound": len(process_rows) == 6,
    }
    if not all(gates.values()):
        raise ValueError(gates)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-exact-scope-receipt",
        "clusterId": CLUSTER_ID,
        "counts": {
            "operations": len(operations),
            "occurrences": len(occurrences),
            "assignments": len(assignments),
            "sourceModules": len(source_authority),
            "historicalProviderClues": len(historical),
            "sourceProviderClues": len(source_clues),
        },
        "reviewedCluster": reviewed,
        "selection": selection,
        "sourceAuthority": source_authority,
        "operations": [operations[key] for key in sorted(operations)],
        "occurrences": [occurrences[key] for key in sorted(occurrences)],
        "assignments": [assignments[key] for key in sorted(assignments)],
        "providerAuthority": {
            "historicalClues": historical,
            "historicalDispositions": dispositions,
            "sourceClues": source_clues,
            "initialNativeCallsites": callsites,
            "initialNativeCalls": provider_rows,
        },
        "initialWorkflowTrace": {
            "workflow": workflow,
            "result": trace,
            "initialAssessment": initial,
            "selectedProviderCalls": {},
            "initializationProviderCalls": dict(sorted(initialization.items())),
            "processEvents": process_rows,
            "interpretation": "The passing pilot imports only chow_group; it executes none of the 17 selected doctest blocks.",
        },
        "authorityReceipts": {
            "selection": receipt(selection_path, repo),
            "publicSymbolCandidates": receipt(candidate_path, repo),
            "workflow": receipt(workflow_path, repo),
            "trace": receipt(trace_path, repo),
            "initialAssessment": receipt(assessment_path, repo),
            "providerTrace": receipt(provider_path, repo),
            "nativeCallsites": receipt(callsite_path, repo),
            "processTrace": receipt(process_path, repo),
            "historicalClues": receipt(historical_path, repo),
            "clueDispositions": receipt(dispositions_path, repo),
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
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
