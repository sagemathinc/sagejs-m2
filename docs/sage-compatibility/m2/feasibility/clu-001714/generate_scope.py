#!/usr/bin/env python3
"""Bind the exact frozen M2 authority for ``clu-001714``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-001714"
EXPECTED_NAMES = [
    "sage.geometry.hyperplane_arrangement.arrangement.HyperplaneArrangements",
    "sage.geometry.hyperplane_arrangement.arrangement.HyperplaneArrangements.Element",
    "sage.geometry.hyperplane_arrangement.arrangement.HyperplaneArrangements.ambient_space",
    "sage.geometry.hyperplane_arrangement.arrangement.HyperplaneArrangements.base_ring",
    "sage.geometry.hyperplane_arrangement.arrangement.HyperplaneArrangements.change_ring",
    "sage.geometry.hyperplane_arrangement.arrangement.HyperplaneArrangements.gen",
    "sage.geometry.hyperplane_arrangement.arrangement.HyperplaneArrangements.gens",
    "sage.geometry.hyperplane_arrangement.arrangement.HyperplaneArrangements.ngens",
    "sage.geometry.hyperplane_arrangement.check_freeness.less_generators",
    "sage.geometry.hyperplane_arrangement.library.HyperplaneArrangementLibrary.Ish",
    "sage.geometry.hyperplane_arrangement.library.HyperplaneArrangementLibrary.IshB",
    "sage.geometry.hyperplane_arrangement.library.HyperplaneArrangementLibrary.Shi",
    "sage.geometry.hyperplane_arrangement.library.HyperplaneArrangementLibrary.bigraphical",
    "sage.geometry.hyperplane_arrangement.library.HyperplaneArrangementLibrary.braid",
    "sage.geometry.hyperplane_arrangement.library.HyperplaneArrangementLibrary.graphical",
    "sage.geometry.hyperplane_arrangement.library.make_parent",
    "sage.geometry.hyperplane_arrangement.ordered_arrangement.OrderedHyperplaneArrangementElement",
    "sage.geometry.hyperplane_arrangement.ordered_arrangement.OrderedHyperplaneArrangementElement.affine_fundamental_group",
    "sage.geometry.hyperplane_arrangement.ordered_arrangement.OrderedHyperplaneArrangementElement.affine_meridians",
    "sage.geometry.hyperplane_arrangement.ordered_arrangement.OrderedHyperplaneArrangementElement.hyperplane_section",
    "sage.geometry.hyperplane_arrangement.ordered_arrangement.OrderedHyperplaneArrangementElement.projective_fundamental_group",
    "sage.geometry.hyperplane_arrangement.ordered_arrangement.OrderedHyperplaneArrangementElement.projective_meridians",
    "sage.geometry.hyperplane_arrangement.ordered_arrangement.OrderedHyperplaneArrangements",
    "sage.geometry.hyperplane_arrangement.ordered_arrangement.OrderedHyperplaneArrangements.Element",
    "sage.geometry.hyperplane_arrangement.plot.legend_3d",
    "sage.geometry.hyperplane_arrangement.plot.plot",
    "sage.geometry.hyperplane_arrangement.plot.plot_hyperplane",
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(repo_root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(repo_root).as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
    }


def load_rows(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def rows_from_glob(paths: Iterable[Path]) -> Iterable[dict[str, Any]]:
    for path in sorted(paths):
        yield from load_rows(path)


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
        (row for row in load_rows(workflows_path) if row["clusterId"] == CLUSTER_ID),
        "pilot workflow",
    )
    trace = unique(
        (row for row in load_rows(traces_path) if row["clusterId"] == CLUSTER_ID),
        "pilot trace",
    )
    initial_assessment = unique(
        (row for row in load_rows(assessments_path) if row["clusterId"] == CLUSTER_ID),
        "pilot assessment",
    )
    static_clues = sorted(
        (row for row in load_rows(clues_path) if CLUSTER_ID in row["clusterIds"]),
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
    occurrence_ids = {
        item for operation in operations for item in operation["occurrenceIds"]
    }
    occurrences = {
        row["id"]: row
        for row in rows_from_glob(clusters.glob("input-occurrences-*.jsonl.gz"))
        if row["id"] in occurrence_ids
    }
    if {row["id"] for row in operations} != operation_ids or set(
        occurrences
    ) != occurrence_ids:
        raise RuntimeError("canonical operation or occurrence authority is incomplete")
    bindings = [
        {
            "operation": operation,
            "occurrences": [occurrences[item] for item in operation["occurrenceIds"]],
        }
        for operation in operations
    ]
    names = sorted(row["operation"]["publicName"] for row in bindings)
    boundary_names = {
        f"{row['callee']['module']}.{row['callee']['function']}"
        for row in trace["pythonBoundaryCalls"]
    }
    exercised = sorted(set(names) & boundary_names)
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
        "artifactKind": "sagejs-m2-hyperplane-arrangement-scope",
        "clusterId": CLUSTER_ID,
        "selection": selection,
        "operationBindings": bindings,
        "selectedPublicNames": names,
        "pilotWorkflow": workflow,
        "pilotTrace": trace,
        "initialAssessment": initial_assessment,
        "staticHistoricalClues": static_clues,
        "clueSummary": {
            "total": len(static_clues),
            "byProvider": {
                provider: sum(row["providerId"] == provider for row in static_clues)
                for provider in sorted({row["providerId"] for row in static_clues})
            },
        },
        "workflowScopeFinding": {
            "coverageKind": workflow["coverageKind"],
            "selectedSurfaceExercised": True,
            "selectedPublicNamesExercised": exercised,
            "selectedPublicNamesNotExercised": sorted(set(names) - set(exercised)),
            "reason": "The frozen neighbor workflow reaches the parent class plus four basic parent methods, but none of the 22 remaining constructors, ordered-arrangement, freeness, or plotting symbols.",
        },
        "inputReceipts": [receipt(repo_root, path) for path in inputs],
        "gates": {
            "exactClusterBound": selection["clusterId"] == CLUSTER_ID,
            "allOperationsBound": len(bindings) == selection["operationCount"] == 27,
            "allOccurrencesBound": sum(len(row["occurrences"]) for row in bindings)
            == selection["occurrenceCount"]
            == 27,
            "selectedNamesExact": names == sorted(EXPECTED_NAMES),
            "allOperationsArePublicSymbols": all(
                row["operation"]["kind"] == "public-symbol" for row in bindings
            ),
            "allHistoricalCluesBound": len(static_clues) == 3
            and all(row["providerId"] == "singular" for row in static_clues),
            "partialWorkflowCoverageExact": len(exercised) == 5
            and len(set(names) - set(exercised)) == 22,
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
