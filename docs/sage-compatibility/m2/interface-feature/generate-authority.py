#!/usr/bin/env python3
"""Generate the exact canonical authority binding for M2 cluster ``clu-003998``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
GENERATED = REPO / "docs/sage-compatibility/generated/sage-10.9"
M2_GENERATED = REPO / "docs/sage-compatibility/m2/generated"
CLUSTER_ID = "clu-003998"
SOURCE_PATH = "src/sage/features/interfaces.py"
SOURCE_MODULE = "sage.features.interfaces"


def read_rows(paths: Iterable[Path]) -> Iterable[dict[str, Any]]:
    for path in sorted(paths):
        opener = gzip.open if path.suffix == ".gz" else Path.open
        with opener(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    yield json.loads(line)


def only(rows: Iterable[dict[str, Any]], label: str) -> dict[str, Any]:
    selected = list(rows)
    if len(selected) != 1:
        raise RuntimeError(f"expected one {label}, found {len(selected)}")
    return selected[0]


def receipt(path: Path) -> dict[str, Any]:
    content = path.read_bytes()
    return {
        "path": path.relative_to(REPO).as_posix(),
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def generate() -> dict[str, Any]:
    workflow_path = M2_GENERATED / "workflows/pilot-workflows.jsonl.gz"
    workflow = only(
        (
            row
            for row in read_rows([workflow_path])
            if row.get("clusterId") == CLUSTER_ID
        ),
        "workflow",
    )
    operation_ids = sorted(workflow["selectedOperationIds"])
    operations = {
        row["id"]: row
        for row in read_rows(
            (GENERATED / "clusters").glob("canonical-operations-*.jsonl.gz")
        )
        if row["id"] in operation_ids
    }
    if sorted(operations) != operation_ids:
        raise RuntimeError("canonical operation selection is incomplete")

    occurrence_ids = sorted(
        occurrence_id
        for operation in operations.values()
        for occurrence_id in operation["occurrenceIds"]
    )
    occurrences = {
        row["id"]: row
        for row in read_rows(
            (GENERATED / "clusters").glob("input-occurrences-*.jsonl.gz")
        )
        if row["id"] in occurrence_ids
    }
    if sorted(occurrences) != occurrence_ids:
        raise RuntimeError("canonical occurrence selection is incomplete")

    reviewed = {
        row["occurrenceId"]
        for row in read_rows(
            (GENERATED / "clusters").glob("reviewed-assignments-*.jsonl.gz")
        )
        if row.get("primaryClusterId") == CLUSTER_ID
        and row.get("disposition") == "assigned"
    }
    if reviewed != set(occurrence_ids):
        raise RuntimeError("reviewed assignments do not match selected operations")

    source_rows = read_rows([GENERATED / "public-symbol-candidates.jsonl"])
    source = only(
        (row for row in source_rows if row.get("path") == SOURCE_PATH),
        "source candidate",
    )
    clues = [
        row
        for row in read_rows([GENERATED / "backend-attribution/backend-clues.jsonl.gz"])
        if row.get("path") == SOURCE_PATH
    ]
    if clues or workflow["historicalProvidersInCluster"]:
        raise RuntimeError("unexpected native/provider attribution")

    trace = only(
        (
            row
            for row in read_rows([M2_GENERATED / "traces/workflow-results.jsonl.gz"])
            if row.get("clusterId") == CLUSTER_ID
        ),
        "workflow trace",
    )

    bindings = []
    for operation_id in operation_ids:
        operation = operations[operation_id]
        bound = []
        for occurrence_id in sorted(operation["occurrenceIds"]):
            occurrence = occurrences[occurrence_id]
            if occurrence["path"] != SOURCE_PATH:
                raise RuntimeError("selected operation escaped source module")
            bound.append(
                {
                    "id": occurrence["id"],
                    "kind": occurrence["kind"],
                    "line": occurrence["line"],
                    "endLine": occurrence["endLine"],
                    "nativeDisposition": occurrence["nativeDisposition"],
                    "sourceSha256": occurrence["sourceSha256"],
                }
            )
        bindings.append(
            {
                "operation": {
                    "id": operation["id"],
                    "kind": operation["kind"],
                    "doctestName": operation["doctestName"],
                    "owner": operation["owner"],
                    "module": operation["module"],
                },
                "occurrences": bound,
            }
        )

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-interface-feature-authority",
        "clusterId": CLUSTER_ID,
        "portfolioId": workflow["portfolioId"],
        "selectionStratum": workflow["selectionStratum"],
        "source": {
            "path": SOURCE_PATH,
            "module": SOURCE_MODULE,
            "sageVersion": "10.9",
            "sageSourceCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sha256": source["sourceSha256"],
        },
        "operationBindings": bindings,
        "coverage": {
            "operationCount": len(bindings),
            "occurrenceCount": len(occurrence_ids),
            "reviewedAssignmentCount": len(reviewed),
            "allOccurrencesRunnable": all(
                occurrence["nativeDisposition"] == "runnable"
                for binding in bindings
                for occurrence in binding["occurrences"]
            ),
        },
        "staticProviderClues": {
            "count": 0,
            "ids": [],
            "historicalProvidersInCluster": [],
            "nearbyStaticClueIds": workflow["nearbyStaticClueIds"],
            "disposition": "none-present",
        },
        "workflow": {
            "id": workflow["workflowId"],
            "coverageKind": workflow["coverageKind"],
            "traceToken": trace["traceToken"],
            "status": trace["status"],
            "statementExampleIds": [
                item["exampleId"] for item in workflow["source"]["statements"]
            ],
            "statementStatuses": [item["status"] for item in trace["statementResults"]],
            "pythonBoundaryCallCount": trace["pythonBoundaryCallCount"],
            "providerModulesImported": trace["providerModulesImportedDuringWorkflow"],
            "wallNanoseconds": trace["wallNanoseconds"],
            "cpuNanoseconds": trace["cpuNanoseconds"],
            "maxRssKilobytes": trace["maxRssKilobytesAfter"],
        },
        "authorityReceipts": {
            "pilotSelection": receipt(
                REPO / "docs/sage-compatibility/m2/pilot-selection.json"
            ),
            "workflowSource": receipt(workflow_path),
            "reviewRevision": "c7ebc850/23e12e2a",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=HERE / "authority.json")
    args = parser.parse_args()
    encoded = json.dumps(generate(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit("authority.json is stale")
    else:
        args.output.write_text(encoded, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
