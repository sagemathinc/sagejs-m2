#!/usr/bin/env python3
"""Bind the exact frozen M2 evidence for ``clu-000075``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-000075"
SCHEMA_VERSION = 1


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(repo_root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(repo_root).as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
    }


def load_jsonl_gzip(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def rows_from_glob(paths: Iterable[Path]) -> Iterable[dict[str, Any]]:
    for path in sorted(paths):
        yield from load_jsonl_gzip(path)


def unique(rows: Iterable[dict[str, Any]], description: str) -> dict[str, Any]:
    values = list(rows)
    if len(values) != 1:
        raise ValueError(f"expected one {description}, found {len(values)}")
    return values[0]


def build(repo_root: Path) -> dict[str, Any]:
    m2 = repo_root / "docs/sage-compatibility/m2"
    clusters = repo_root / "docs/sage-compatibility/generated/sage-10.9/clusters"
    selection_path = m2 / "pilot-selection.json"
    workflow_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    clues_path = m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz"
    assessments_path = (
        m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    )
    trace_path = m2 / "generated/traces/workflow-results.jsonl.gz"

    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    cluster = unique(
        (row for row in selection["clusters"] if row["clusterId"] == CLUSTER_ID),
        "selected cluster",
    )
    workflow = unique(
        (row for row in load_jsonl_gzip(workflow_path) if row["clusterId"] == CLUSTER_ID),
        "workflow",
    )
    initial_assessment = unique(
        (
            row
            for row in load_jsonl_gzip(assessments_path)
            if row["clusterId"] == CLUSTER_ID
        ),
        "initial assessment",
    )
    trace_result = unique(
        (row for row in load_jsonl_gzip(trace_path) if row["clusterId"] == CLUSTER_ID),
        "trace result",
    )
    clues = sorted(
        (
            row
            for row in load_jsonl_gzip(clues_path)
            if CLUSTER_ID in row["clusterIds"]
        ),
        key=lambda row: row["clueId"],
    )

    operation_ids = set(workflow["selectedOperationIds"])
    operations = sorted(
        (
            row
            for row in rows_from_glob(clusters.glob("canonical-operations-*.jsonl.gz"))
            if row["id"] in operation_ids
        ),
        key=lambda row: row["id"],
    )
    if {row["id"] for row in operations} != operation_ids:
        raise ValueError("canonical operation binding is incomplete")
    occurrence_ids = {
        occurrence_id
        for operation in operations
        for occurrence_id in operation["occurrenceIds"]
    }
    occurrences = {
        row["id"]: row
        for row in rows_from_glob(clusters.glob("input-occurrences-*.jsonl.gz"))
        if row["id"] in occurrence_ids
    }
    if set(occurrences) != occurrence_ids:
        raise ValueError("operation occurrence binding is incomplete")

    bindings = []
    for operation in operations:
        bindings.append(
            {
                "operation": operation,
                "occurrences": [occurrences[item] for item in operation["occurrenceIds"]],
            }
        )

    inputs = [
        selection_path,
        workflow_path,
        clues_path,
        assessments_path,
        trace_path,
        clusters / "manifest.json",
    ]
    return {
        "schemaVersion": SCHEMA_VERSION,
        "artifactKind": "sagejs-m2-bounded-feasibility-scope",
        "clusterId": CLUSTER_ID,
        "selection": cluster,
        "operationBindings": bindings,
        "workflow": workflow,
        "staticHistoricalClues": clues,
        "initialAssessment": initial_assessment,
        "initialTraceResult": trace_result,
        "inputReceipts": [receipt(repo_root, path) for path in inputs],
        "gates": {
            "exactClusterBound": cluster["clusterId"] == CLUSTER_ID,
            "allOperationsBound": len(bindings) == cluster["operationCount"] == 20,
            "allOccurrencesBound": (
                sum(len(row["occurrences"]) for row in bindings)
                == cluster["occurrenceCount"]
                == 20
            ),
            "allStaticCluesBound": (
                len(clues) == sum(cluster["historicalProviderClues"].values()) == 9
            ),
            "hardTimeoutPreserved": trace_result["status"] == "hard-timeout",
            "dispositionRemainsPending": initial_assessment["finalDisposition"]
            == "pending",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[5]
    )
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).with_name("scope.json")
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = build(args.repo_root.resolve())
    encoded = (json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode()
    if args.check:
        if not args.output.is_file() or args.output.read_bytes() != encoded:
            raise SystemExit(f"stale bounded-feasibility scope: {args.output}")
        print(canonical_json({"status": "ok", "sha256": sha256(encoded)}))
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(encoded)
    print(canonical_json({"path": str(args.output), "sha256": sha256(encoded)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
