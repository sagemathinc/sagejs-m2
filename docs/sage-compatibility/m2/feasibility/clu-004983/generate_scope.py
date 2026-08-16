#!/usr/bin/env python3
"""Generate the exact frozen authority receipt for `clu-004983`."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-004983"
MODULES = {
    "sage.modular.modform.constructor",
    "sage.modular.modform.cuspidal_submodule",
    "sage.modular.modform.eis_series",
    "sage.modular.modform.eis_series_cython",
    "sage.modular.modform.eisenstein_submodule",
    "sage.modular.modform.element",
    "sage.modular.modform.l_series_gross_zagier_coeffs",
    "sage.modular.modform.space",
    "sage.modular.modform.vm_basis",
}
EXPECTED = {"operations": 29, "occurrences": 29, "assignments": 29}


def rows(path: Path) -> Iterable[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def only(values: Iterable[dict[str, Any]], key: str, value: str) -> dict[str, Any]:
    selected = [row for row in values if row.get(key) == value]
    if len(selected) != 1:
        raise ValueError(f"expected one {key}={value}; found {len(selected)}")
    return selected[0]


def file_receipt(path: Path, repo: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    receipt = {
        "path": path.relative_to(repo).as_posix(),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    if path.suffix == ".gz":
        expanded = gzip.decompress(raw)
        receipt.update(
            {
                "uncompressedBytes": len(expanded),
                "uncompressedRows": len(expanded.splitlines()),
                "uncompressedSha256": hashlib.sha256(expanded).hexdigest(),
            }
        )
    return receipt


def generate(repo: Path) -> dict[str, Any]:
    corpus = repo / "docs/sage-compatibility/generated/sage-10.9"
    clusters = corpus / "clusters"
    m2 = repo / "docs/sage-compatibility/m2"
    reviewed_rows: list[dict[str, Any]] = []
    shards: set[Path] = set()
    for path in sorted(clusters.glob("reviewed-clusters-*.jsonl.gz")):
        found = [row for row in rows(path) if row["id"] == CLUSTER_ID]
        reviewed_rows.extend(found)
        if found:
            shards.add(path)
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
                shards.add(path)
            for row in found:
                if row[key] in output:
                    raise ValueError(f"duplicate authority: {row[key]}")
                output[row[key]] = row
    if (
        set(operations) != operation_ids
        or set(occurrences) != occurrence_ids
        or set(assignments) != occurrence_ids
    ):
        raise ValueError("incomplete canonical frame")
    if {
        occurrence
        for operation in operations.values()
        for occurrence in operation["occurrenceIds"]
    } != occurrence_ids:
        raise ValueError("operation/occurrence relation drift")
    if {row["module"] for row in operations.values()} != MODULES:
        raise ValueError("module boundary drift")

    candidates_path = corpus / "public-symbol-candidates.jsonl"
    candidates = [
        json.loads(line)
        for line in candidates_path.read_text().splitlines()
        if json.loads(line).get("module") in MODULES
    ]
    selection_path = m2 / "pilot-selection.json"
    selection = only(
        json.loads(selection_path.read_text())["clusters"], "clusterId", CLUSTER_ID
    )
    workflow_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    workflow = only(rows(workflow_path), "clusterId", CLUSTER_ID)
    workflow_id = workflow["workflowId"]
    source_paths = {row["path"] for row in candidates} | {workflow["source"]["path"]}
    source_authority = candidates + [
        {
            "module": workflow["source"]["sourceModule"],
            "path": workflow["source"]["path"],
            "sourceSha256": workflow["source"]["statements"][0]["sourceSha256"],
            "parser": "workflow-source-authority",
        }
    ]
    trace_path = m2 / "generated/traces/workflow-results.jsonl.gz"
    trace = only(rows(trace_path), "clusterId", CLUSTER_ID)
    assessment_path = m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    initial = only(rows(assessment_path), "clusterId", CLUSTER_ID)
    historical_path = m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz"
    historical = [
        row for row in rows(historical_path) if CLUSTER_ID in row["clusterIds"]
    ]
    backend_path = corpus / "backend-attribution/backend-clues.jsonl.gz"
    source_clues = [
        row for row in rows(backend_path) if row.get("path") in source_paths
    ]
    provider_path = m2 / "generated/traces/native-provider-calls.jsonl.gz"
    provider_rows = [
        row for row in rows(provider_path) if row["workflowId"] == workflow_id
    ]
    process_path = m2 / "generated/traces/process-events.jsonl.gz"
    process_rows = [
        row for row in rows(process_path) if row["workflowId"] == workflow_id
    ]
    selected_counts: dict[str, int] = {}
    initialization: dict[str, int] = {}
    for row in provider_rows:
        target = (
            initialization if row["tracePhase"] == "initialization" else selected_counts
        )
        target[row["providerId"]] = target.get(row["providerId"], 0) + row["count"]

    gates = {
        "exactReviewedCluster": len(reviewed_rows) == 1,
        "allOperationsAccounted": len(operations) == EXPECTED["operations"],
        "allOccurrencesAccounted": len(occurrences) == EXPECTED["occurrences"],
        "allAssignmentsAccounted": len(assignments) == EXPECTED["assignments"]
        and all(row["primaryClusterId"] == CLUSTER_ID for row in assignments.values()),
        "allNineModulesBound": {row["module"] for row in source_authority} == MODULES,
        "historicalPariCluesBound": len(historical) == 14
        and {row["providerId"] for row in historical} == {"pari"},
        "sourceProviderCluesBound": len(source_clues) == 27
        and sum(row["provider"]["id"] == "pari" for row in source_clues) == 14
        and sum(row["provider"]["id"] == "flint" for row in source_clues) == 12
        and sum(row["provider"]["id"] == "gmp" for row in source_clues) == 1,
        "initialTracePassed": trace["status"] == "passed",
        "selectedProviderCallsBound": selected_counts == {"pari": 2},
        "processFrameExact": len(process_rows) == 6,
    }
    if not all(gates.values()):
        raise ValueError(gates)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-exact-scope-receipt",
        "clusterId": CLUSTER_ID,
        "counts": {
            **EXPECTED,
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
            "sourceClues": source_clues,
            "initialNativeCalls": provider_rows,
        },
        "initialWorkflowTrace": {
            "workflow": workflow,
            "result": trace,
            "initialAssessment": initial,
            "selectedProviderCalls": dict(sorted(selected_counts.items())),
            "initializationProviderCalls": dict(sorted(initialization.items())),
            "processEvents": process_rows,
        },
        "authorityReceipts": {
            "selection": file_receipt(selection_path, repo),
            "publicSymbolCandidates": file_receipt(candidates_path, repo),
            "workflow": file_receipt(workflow_path, repo),
            "trace": file_receipt(trace_path, repo),
            "initialAssessment": file_receipt(assessment_path, repo),
            "providerTrace": file_receipt(provider_path, repo),
            "processTrace": file_receipt(process_path, repo),
            "historicalClues": file_receipt(historical_path, repo),
            "backendClues": file_receipt(backend_path, repo),
            "clusterShards": [file_receipt(path, repo) for path in sorted(shards)],
        },
        "gates": gates,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[5]
    )
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).with_name("scope.json")
    )
    args = parser.parse_args()
    encoded = (
        json.dumps(generate(args.repo_root.resolve()), indent=2, sort_keys=True) + "\n"
    )
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit(f"stale scope: {args.output}")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
