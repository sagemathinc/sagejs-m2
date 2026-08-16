#!/usr/bin/env python3
"""Bind the exact frozen M2 authority for ``clu-002494``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-002494"


def load_gz(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def rows(paths: Iterable[Path]) -> Iterable[dict[str, Any]]:
    for path in sorted(paths):
        yield from load_gz(path)


def one(values: Iterable[dict[str, Any]], label: str) -> dict[str, Any]:
    found = list(values)
    if len(found) != 1:
        raise RuntimeError(f"expected one {label}, found {len(found)}")
    return found[0]


def receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def build(root: Path) -> dict[str, Any]:
    m2 = root / "docs/sage-compatibility/m2"
    generated = root / "docs/sage-compatibility/generated/sage-10.9/clusters"
    paths = {
        "selection": m2 / "pilot-selection.json",
        "workflows": m2 / "generated/workflows/pilot-workflows.jsonl.gz",
        "traces": m2 / "generated/traces/workflow-results.jsonl.gz",
        "assessments": m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz",
        "clues": m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz",
        "manifest": generated / "manifest.json",
    }
    selection = one(
        (
            row
            for row in json.loads(paths["selection"].read_text())["clusters"]
            if row["clusterId"] == CLUSTER_ID
        ),
        "selection",
    )
    workflow = one(
        (row for row in load_gz(paths["workflows"]) if row["clusterId"] == CLUSTER_ID),
        "workflow",
    )
    trace = one(
        (row for row in load_gz(paths["traces"]) if row["clusterId"] == CLUSTER_ID),
        "trace",
    )
    assessment = one(
        (
            row
            for row in load_gz(paths["assessments"])
            if row["clusterId"] == CLUSTER_ID
        ),
        "assessment",
    )
    clues = sorted(
        (row for row in load_gz(paths["clues"]) if CLUSTER_ID in row["clusterIds"]),
        key=lambda row: row["clueId"],
    )
    operation_ids = set(workflow["selectedOperationIds"])
    operations = sorted(
        (
            row
            for row in rows(generated.glob("canonical-operations-*.jsonl.gz"))
            if row["id"] in operation_ids
        ),
        key=lambda row: row["id"],
    )
    occurrence_ids = {
        occurrence
        for operation in operations
        for occurrence in operation["occurrenceIds"]
    }
    occurrences = {
        row["id"]: row
        for row in rows(generated.glob("input-occurrences-*.jsonl.gz"))
        if row["id"] in occurrence_ids
    }
    if {row["id"] for row in operations} != operation_ids or set(
        occurrences
    ) != occurrence_ids:
        raise RuntimeError("frozen operation or occurrence authority is incomplete")
    bindings = [
        {
            "operation": operation,
            "occurrences": [occurrences[item] for item in operation["occurrenceIds"]],
        }
        for operation in operations
    ]
    provider_counts = Counter(row["providerId"] for row in clues)
    module_counts = Counter(row["sourceModule"] for row in clues)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-permutation-group-maps-actions-scope",
        "clusterId": CLUSTER_ID,
        "selection": selection,
        "operationBindings": bindings,
        "selectedDoctestNames": sorted(
            row["operation"]["doctestName"] for row in bindings
        ),
        "pilotWorkflow": workflow,
        "pilotTrace": trace,
        "initialAssessment": assessment,
        "staticHistoricalClues": clues,
        "clueSummary": {
            "total": len(clues),
            "byProvider": dict(sorted(provider_counts.items())),
            "byModule": dict(sorted(module_counts.items())),
        },
        "workflowScopeFinding": {
            "coverageKind": workflow["coverageKind"],
            "selectedSurfaceExercised": True,
            "selectedOperation": workflow["source"]["doctestName"],
            "selectedOperationId": "op-429e4868fa803e23151c5c77",
            "selectedOperationCount": 1,
            "totalOperationCount": len(operations),
            "reason": "The pilot exactly executes the selected permutation-element conversion doctest, but it is only one of fifteen selected operation blocks.",
        },
        "inputReceipts": [receipt(root, path) for path in paths.values()],
        "gates": {
            "exactClusterBound": selection["clusterId"] == CLUSTER_ID,
            "allOperationsBound": len(bindings) == selection["operationCount"] == 15,
            "allOccurrencesBound": len(occurrences)
            == selection["occurrenceCount"]
            == 78,
            "allNativeDoctestBlocks": all(
                row["operation"]["kind"] == "doctest-block" for row in bindings
            ),
            "allCluesBound": len(clues) == 107,
            "clueProvidersExact": dict(sorted(provider_counts.items()))
            == {"gap": 107},
            "pilotExactButPartial": workflow["coverageKind"]
            == "exact-selected-operation"
            and workflow["source"]["doctestName"]
            == "sage.groups.perm_gps.permgroup_element.PermutationGroupElement._set_permutation_group_element",
            "pilotTracePassed": trace["status"] == "passed",
            "pilotDispositionPending": assessment["finalDisposition"] == "pending",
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
    encoded = (json.dumps(build(args.repo_root.resolve()), indent=2) + "\n").encode()
    if args.check:
        if not args.output.exists() or args.output.read_bytes() != encoded:
            raise SystemExit(f"stale scope: {args.output}")
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
