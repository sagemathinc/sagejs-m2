#!/usr/bin/env python3
"""Bind the exact frozen M2 authority for ``clu-000777``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-000777"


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
        raise RuntimeError(f"expected one {description}, found {len(values)}")
    return values[0]


def build(repo_root: Path) -> dict[str, Any]:
    m2 = repo_root / "docs/sage-compatibility/m2"
    clusters = repo_root / "docs/sage-compatibility/generated/sage-10.9/clusters"
    selection_path = m2 / "pilot-selection.json"
    workflows_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    traces_path = m2 / "generated/traces/workflow-results.jsonl.gz"
    assessments_path = m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    clues_path = m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz"

    selection_document = json.loads(selection_path.read_text(encoding="utf-8"))
    selection = unique(
        (
            row
            for row in selection_document["clusters"]
            if row["clusterId"] == CLUSTER_ID
        ),
        "pilot selection",
    )
    workflow = unique(
        (
            row
            for row in load_jsonl_gzip(workflows_path)
            if row["clusterId"] == CLUSTER_ID
        ),
        "pilot workflow",
    )
    trace = unique(
        (row for row in load_jsonl_gzip(traces_path) if row["clusterId"] == CLUSTER_ID),
        "pilot trace",
    )
    initial_assessment = unique(
        (
            row
            for row in load_jsonl_gzip(assessments_path)
            if row["clusterId"] == CLUSTER_ID
        ),
        "pilot assessment",
    )
    static_clues = sorted(
        (row for row in load_jsonl_gzip(clues_path) if CLUSTER_ID in row["clusterIds"]),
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
        raise RuntimeError("canonical operation authority is incomplete")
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
        raise RuntimeError("input occurrence authority is incomplete")

    bindings = [
        {
            "operation": operation,
            "occurrences": [occurrences[item] for item in operation["occurrenceIds"]],
        }
        for operation in operations
    ]
    operation_names = [row["operation"]["publicName"] for row in bindings]
    selected_method_names = sorted(name.rsplit(".", 1)[-1] for name in operation_names)
    expected_names = sorted(
        [
            "Matrix_polynomial_dense",
            "coefficient_matrix",
            "constant_matrix",
            "degree",
            "degree_matrix",
            "is_minimal_kernel_basis",
            "is_popov",
            "is_weak_popov",
            "leading_matrix",
            "leading_positions",
            "minimal_interpolant_basis",
            "minimal_relation_basis",
            "reduced_form",
            "row_degrees",
            "weak_popov_form",
        ]
    )
    inputs = [
        selection_path,
        workflows_path,
        traces_path,
        assessments_path,
        clues_path,
        clusters / "manifest.json",
    ]
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-matrix-polynomial-dense-scope",
        "clusterId": CLUSTER_ID,
        "selection": selection,
        "operationBindings": bindings,
        "selectedMethodNames": selected_method_names,
        "pilotWorkflow": workflow,
        "pilotTrace": trace,
        "initialAssessment": initial_assessment,
        "staticHistoricalClues": static_clues,
        "workflowScopeFinding": {
            "coverageKind": workflow["coverageKind"],
            "selectedSurfaceExercised": False,
            "neighborOperation": "Matrix_polynomial_dense.is_constant",
            "reason": (
                "The frozen pilot workflow executes the neighboring is_constant "
                "doctest and none of the fifteen selected public symbols."
            ),
        },
        "inputReceipts": [receipt(repo_root, path) for path in inputs],
        "gates": {
            "exactClusterBound": selection["clusterId"] == CLUSTER_ID,
            "allOperationsBound": len(bindings) == selection["operationCount"] == 15,
            "allOccurrencesBound": (
                sum(len(row["occurrences"]) for row in bindings)
                == selection["occurrenceCount"]
                == 15
            ),
            "selectedNamesExact": selected_method_names == expected_names,
            "allOperationsArePublicSymbols": all(
                row["operation"]["kind"] == "public-symbol" for row in bindings
            ),
            "noHistoricalProviderClues": (
                not static_clues and not selection["historicalProviderClues"]
            ),
            "neighborWorkflowNotMisreported": (
                workflow["coverageKind"] == "selected-module-neighbor"
                and workflow["source"]["doctestName"].endswith(".is_constant")
            ),
            "pilotTracePassed": trace["status"] == "passed",
            "pilotDispositionPending": initial_assessment["finalDisposition"]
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
            raise SystemExit(f"stale scope: {args.output}")
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
