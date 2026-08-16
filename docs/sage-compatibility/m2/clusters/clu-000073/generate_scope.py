#!/usr/bin/env python3
"""Generate the exact reviewed scope for Conway cluster ``clu-000073``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
GENERATED = REPO / "docs/sage-compatibility/generated/sage-10.9"
M2_GENERATED = REPO / "docs/sage-compatibility/m2/generated"
CLUSTER_ID = "clu-000073"
SOURCE_PATH = "src/sage/databases/conway.py"
SOURCE_MODULE = "sage.databases.conway"
SAGE_SOURCE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"


def read_jsonl_gz(paths: Iterable[Path]) -> Iterable[dict[str, Any]]:
    for path in sorted(paths):
        opener = gzip.open if path.suffix == ".gz" else Path.open
        with opener(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    yield json.loads(line)


def only(rows: Iterable[dict[str, Any]], description: str) -> dict[str, Any]:
    selected = list(rows)
    if len(selected) != 1:
        raise RuntimeError(f"expected one {description}, found {len(selected)}")
    return selected[0]


def file_receipt(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": str(path.relative_to(REPO)),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def generate() -> dict[str, Any]:
    workflows = read_jsonl_gz(
        [M2_GENERATED / "workflows/pilot-workflows.jsonl.gz"]
    )
    workflow = only(
        (row for row in workflows if row.get("clusterId") == CLUSTER_ID),
        "selected workflow",
    )
    selected_ids = sorted(workflow["selectedOperationIds"])

    operations = {
        row["id"]: row
        for row in read_jsonl_gz(
            (GENERATED / "clusters").glob("canonical-operations-*.jsonl.gz")
        )
        if row["id"] in selected_ids
    }
    if sorted(operations) != selected_ids:
        raise RuntimeError("selected operation set is incomplete")

    selected_occurrence_ids = sorted(
        occurrence_id
        for operation in operations.values()
        for occurrence_id in operation["occurrenceIds"]
    )
    occurrences = {
        row["id"]: row
        for row in read_jsonl_gz(
            (GENERATED / "clusters").glob("input-occurrences-*.jsonl.gz")
        )
        if row["id"] in selected_occurrence_ids
    }
    if sorted(occurrences) != selected_occurrence_ids:
        raise RuntimeError("selected occurrence set is incomplete")

    reviewed_assignments = {
        row["occurrenceId"]
        for row in read_jsonl_gz(
            (GENERATED / "clusters").glob("reviewed-assignments-*.jsonl.gz")
        )
        if row.get("primaryClusterId") == CLUSTER_ID
        and row.get("disposition") == "assigned"
    }
    if reviewed_assignments != set(selected_occurrence_ids):
        raise RuntimeError("reviewed cluster assignments do not match operations")

    source_candidates = read_jsonl_gz(
        [GENERATED / "public-symbol-candidates.jsonl"]
    )
    source = only(
        (row for row in source_candidates if row.get("path") == SOURCE_PATH),
        "source record",
    )

    static_clues = [
        row
        for row in read_jsonl_gz(
            [GENERATED / "backend-attribution/backend-clues.jsonl.gz"]
        )
        if row.get("path") == SOURCE_PATH
    ]
    if static_clues or workflow["historicalProvidersInCluster"]:
        raise RuntimeError("unexpected provider clue in Conway source")

    traces = read_jsonl_gz(
        [M2_GENERATED / "traces/workflow-results.jsonl.gz"]
    )
    trace = only(
        (row for row in traces if row.get("clusterId") == CLUSTER_ID),
        "workflow trace",
    )

    bindings = []
    for operation_id in selected_ids:
        operation = operations[operation_id]
        bound_occurrences = []
        for occurrence_id in sorted(operation["occurrenceIds"]):
            occurrence = occurrences[occurrence_id]
            if occurrence["path"] != SOURCE_PATH:
                raise RuntimeError("operation escaped the selected source")
            bound_occurrences.append(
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
                "occurrences": bound_occurrences,
            }
        )

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-conway-scope",
        "clusterId": CLUSTER_ID,
        "portfolioId": workflow["portfolioId"],
        "selectionStratum": workflow["selectionStratum"],
        "source": {
            "path": SOURCE_PATH,
            "module": SOURCE_MODULE,
            "sageVersion": "10.9",
            "sageSourceCommit": SAGE_SOURCE_COMMIT,
            "sha256": source["sourceSha256"],
        },
        "operationBindings": bindings,
        "coverage": {
            "operationCount": len(bindings),
            "occurrenceCount": len(selected_occurrence_ids),
            "reviewedAssignmentCount": len(reviewed_assignments),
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
            "sourceDoctestName": workflow["source"]["doctestName"],
            "sourceGroupStartLine": workflow["source"]["groupStartLine"],
            "statementExampleIds": [
                row["exampleId"] for row in workflow["source"]["statements"]
            ],
            "statementStatuses": [row["status"] for row in trace["statementResults"]],
            "pythonBoundaryCallCount": trace["pythonBoundaryCallCount"],
            "providerModulesImported": trace["providerModulesImportedDuringWorkflow"],
            "wallNanoseconds": trace["wallNanoseconds"],
            "cpuNanoseconds": trace["cpuNanoseconds"],
            "maxRssKilobytes": trace["maxRssKilobytesAfter"],
        },
        "authorityReceipts": {
            "pilotSelection": file_receipt(
                REPO / "docs/sage-compatibility/m2/pilot-selection.json"
            ),
            "canonicalOperationDirectory": str(
                (GENERATED / "clusters").relative_to(REPO)
            ),
            "reviewRevision": "c7ebc850/23e12e2a",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=HERE / "scope.json")
    args = parser.parse_args()
    encoded = json.dumps(generate(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit("scope.json is stale")
    else:
        args.output.write_text(encoded, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
