#!/usr/bin/env python3
"""Generate the exact frozen authority frame for ``clu-002719``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-002719"


def rows(path: Path) -> Iterable[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def one(values: Iterable[dict[str, Any]], key: str, value: str) -> dict[str, Any]:
    found = [row for row in values if row.get(key) == value]
    if len(found) != 1:
        raise RuntimeError(f"expected one {key}={value}; found {len(found)}")
    return found[0]


def receipt(path: Path, root: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def build(root: Path) -> dict[str, Any]:
    clusters = root / "docs/sage-compatibility/generated/sage-10.9/clusters"
    m2 = root / "docs/sage-compatibility/m2"
    authority_shards: set[Path] = set()

    reviewed_rows = []
    for path in sorted(clusters.glob("reviewed-clusters-*.jsonl.gz")):
        found = [row for row in rows(path) if row["id"] == CLUSTER_ID]
        if found:
            authority_shards.add(path)
            reviewed_rows.extend(found)
    reviewed = one(reviewed_rows, "id", CLUSTER_ID)
    operation_ids = set(reviewed["operationIds"])
    occurrence_ids = set(reviewed["occurrenceIds"])

    operations: dict[str, dict[str, Any]] = {}
    occurrences: dict[str, dict[str, Any]] = {}
    assignments: dict[str, dict[str, Any]] = {}
    for pattern, wanted, output, key in (
        ("canonical-operations-*.jsonl.gz", operation_ids, operations, "id"),
        ("input-occurrences-*.jsonl.gz", occurrence_ids, occurrences, "id"),
        ("reviewed-assignments-*.jsonl.gz", occurrence_ids, assignments, "occurrenceId"),
    ):
        for path in sorted(clusters.glob(pattern)):
            found = [row for row in rows(path) if row.get(key) in wanted]
            if found:
                authority_shards.add(path)
            for row in found:
                if row[key] in output:
                    raise RuntimeError(f"duplicate authority row: {row[key]}")
                output[row[key]] = row

    selection_path = m2 / "pilot-selection.json"
    workflow_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    trace_path = m2 / "generated/traces/workflow-results.jsonl.gz"
    assessment_path = m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    clues_path = m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz"
    dispositions_path = m2 / "generated/assessments/pilot-clue-dispositions.jsonl.gz"
    selection = one(json.loads(selection_path.read_text())["clusters"], "clusterId", CLUSTER_ID)
    workflow = one(rows(workflow_path), "clusterId", CLUSTER_ID)
    trace = one(rows(trace_path), "clusterId", CLUSTER_ID)
    initial = one(rows(assessment_path), "clusterId", CLUSTER_ID)
    clues = sorted(
        (row for row in rows(clues_path) if CLUSTER_ID in row["clusterIds"]),
        key=lambda row: row["clueId"],
    )
    clue_ids = {row["clueId"] for row in clues}
    dispositions = sorted(
        (row for row in rows(dispositions_path) if row["clueId"] in clue_ids),
        key=lambda row: row["clueId"],
    )
    providers = Counter(row["providerId"] for row in clues)
    modules = Counter(row["sourceModule"] for row in clues)
    gates = {
        "exactReviewedCluster": len(reviewed_rows) == 1,
        "allOperationsAccounted": len(operation_ids) == len(operations) == 8,
        "allOccurrencesAccounted": len(occurrence_ids) == len(occurrences) == 8,
        "allAssignmentsAccounted": len(assignments) == 8
        and all(row["primaryClusterId"] == CLUSTER_ID for row in assignments.values()),
        "operationOccurrenceRelationExact": {
            item for row in operations.values() for item in row["occurrenceIds"]
        } == occurrence_ids,
        "selectionCountsExact": selection["operationCount"] == 8
        and selection["occurrenceCount"] == 8,
        "workflowOperationFrameExact": set(workflow["selectedOperationIds"]) == operation_ids,
        "allStaticCluesAccounted": len(clues) == len(dispositions) == 65
        and set(initial["staticClueIds"]) == clue_ids,
        "providerClueCountsExact": providers == {"gap": 7, "pari": 58},
        "neighborWorkflowNotMisreported": workflow["coverageKind"] == "historical-clue-neighbor",
        "pilotTracePassed": trace["status"] == "passed",
        "pilotDispositionPending": initial["finalDisposition"] == "pending",
    }
    if not all(gates.values()):
        raise RuntimeError(gates)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-number-field-embeddings-scope",
        "clusterId": CLUSTER_ID,
        "counts": {
            "operations": len(operations),
            "occurrences": len(occurrences),
            "assignments": len(assignments),
            "staticClues": len(clues),
        },
        "reviewedCluster": reviewed,
        "selection": selection,
        "operations": [operations[key] for key in sorted(operations)],
        "occurrences": [occurrences[key] for key in sorted(occurrences)],
        "assignments": [assignments[key] for key in sorted(assignments)],
        "selectedPublicNames": sorted(row["publicName"] for row in operations.values()),
        "staticHistoricalClues": clues,
        "staticClueDispositions": dispositions,
        "clueSummary": {
            "byProvider": dict(sorted(providers.items())),
            "byModule": dict(sorted(modules.items())),
        },
        "pilotWorkflow": workflow,
        "pilotTraceSummary": {
            key: trace[key]
            for key in (
                "workflowId",
                "status",
                "wallNanoseconds",
                "cpuNanoseconds",
                "pythonBoundaryCallCount",
                "maxRssKilobytesAfter",
            )
        },
        "initialAssessment": initial,
        "workflowQualification": "The nine-statement _gen_relative doctest is a neighboring workflow. It exercises none of the eight selected operations and cannot establish their Sage.js compatibility.",
        "authorityReceipts": {
            "selection": receipt(selection_path, root),
            "workflow": receipt(workflow_path, root),
            "trace": receipt(trace_path, root),
            "initialAssessment": receipt(assessment_path, root),
            "clues": receipt(clues_path, root),
            "clueDispositions": receipt(dispositions_path, root),
            "clusterShards": [receipt(path, root) for path in sorted(authority_shards)],
        },
        "gates": gates,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[5])
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("scope.json"))
    args = parser.parse_args()
    encoded = json.dumps(build(args.repo_root.resolve()), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit(f"stale scope: {args.output}")
    else:
        args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
