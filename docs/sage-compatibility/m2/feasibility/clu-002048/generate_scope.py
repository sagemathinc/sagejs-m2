#!/usr/bin/env python3
"""Generate the exact frozen authority for ``clu-002048``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-002048"
MSOLVE_CLUES = {
    "backend-clue:cca319a932b6d210709dfba9",
    "backend-clue:06d4b0173df3cd088005df79",
    "backend-clue:4c6e2f8bf461f574a5c5cf3e",
    "backend-clue:63356f228f38e9cc27112948",
}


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
        "historicalClues": m2
        / "generated/workflows/pilot-static-historical-clues.jsonl.gz",
        "allClues": root
        / "docs/sage-compatibility/generated/sage-10.9/backend-attribution/backend-clues.jsonl.gz",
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
    initial = one(
        (
            row
            for row in load_gz(paths["assessments"])
            if row["clusterId"] == CLUSTER_ID
        ),
        "assessment",
    )
    historical = sorted(
        (
            row
            for row in load_gz(paths["historicalClues"])
            if CLUSTER_ID in row["clusterIds"]
        ),
        key=lambda row: row["clueId"],
    )
    focused = sorted(
        (row for row in load_gz(paths["allClues"]) if row["clueId"] in MSOLVE_CLUES),
        key=lambda row: row["clueId"],
    )
    clue_ids = [row["clueId"] for row in historical + focused]
    if len(clue_ids) != len(set(clue_ids)):
        raise RuntimeError("provider clue sets overlap")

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
    clues = historical + focused

    def provider_id(row: dict[str, Any]) -> str:
        return row.get("providerId", row.get("provider", {}).get("id"))

    def source_module(row: dict[str, Any]) -> str:
        return row.get("sourceModule", row.get("ownership", {}).get("sourceModule"))

    providers = Counter(provider_id(row) for row in clues)
    modules = Counter(source_module(row) for row in clues)
    doctest_names = sorted(row["operation"]["doctestName"] for row in bindings)
    selected_source = workflow["source"]["doctestName"]
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-ideal-protocol-scope",
        "clusterId": CLUSTER_ID,
        "selection": selection,
        "operationBindings": bindings,
        "selectedDoctestNames": doctest_names,
        "pilotWorkflow": workflow,
        "pilotTrace": trace,
        "initialAssessment": initial,
        "providerClues": clues,
        "clueSets": {
            "historicalSingular": [row["clueId"] for row in historical],
            "focusedMsolve": [row["clueId"] for row in focused],
        },
        "clueSummary": {
            "total": len(clues),
            "byProvider": dict(sorted(providers.items())),
            "byModule": dict(sorted(modules.items())),
        },
        "workflowScopeFinding": {
            "coverageKindAsRecorded": workflow["coverageKind"],
            "selectedSurfaceExercised": [selected_source],
            "selectedSurfaceNotExercised": [
                name for name in doctest_names if name != selected_source
            ],
            "reason": "The pilot's five examples exercise exactly the selected __deepcopy__ doctest group, not the other 29 selected doctest groups.",
        },
        "inputReceipts": [receipt(root, path) for path in paths.values()],
        "gates": {
            "exactClusterBound": selection["clusterId"] == CLUSTER_ID,
            "allOperationsBound": len(bindings) == selection["operationCount"] == 30,
            "allOccurrencesBound": len(occurrences)
            == selection["occurrenceCount"]
            == 376,
            "allDoctestBlocks": all(
                row["operation"]["kind"] == "doctest-block" for row in bindings
            ),
            "historicalCluesMatchAssessment": len(historical)
            == len(initial["staticClueIds"])
            == 577
            and {row["clueId"] for row in historical} == set(initial["staticClueIds"]),
            "focusedMsolveExact": {row["clueId"] for row in focused} == MSOLVE_CLUES,
            "allProviderCluesBound": len(clues) == 581
            and dict(sorted(providers.items())) == {"msolve": 4, "singular": 577},
            "pilotCoverageNotInflated": len(
                [name for name in doctest_names if name == selected_source]
            )
            == 1,
            "pilotTracePassed": trace["status"] == "passed",
            "pilotDispositionPending": initial["finalDisposition"] == "pending",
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
