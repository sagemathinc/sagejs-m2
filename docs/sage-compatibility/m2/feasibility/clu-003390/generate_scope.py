#!/usr/bin/env python3
"""Generate the exact frozen M1/M2 scope receipt for ``clu-003390``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-003390"
OPERATION_ID = "op-ae864bd3c24fb9e95ad6cd22"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def rows(path: Path) -> Iterable[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def only(
    values: Iterable[dict[str, Any]], predicate: Any, label: str
) -> dict[str, Any]:
    selected = [row for row in values if predicate(row)]
    if len(selected) != 1:
        raise RuntimeError(f"expected one {label}, found {len(selected)}")
    return selected[0]


def receipt(path: Path) -> dict[str, Any]:
    payload = path.read_bytes()
    return {
        "path": str(path.relative_to(REPO)),
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def generate() -> dict[str, Any]:
    m2 = REPO / "docs/sage-compatibility/m2"
    corpus = REPO / "docs/sage-compatibility/generated/sage-10.9/clusters"
    selection_path = m2 / "pilot-selection.json"
    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    cluster = only(
        selection["clusters"], lambda row: row["clusterId"] == CLUSTER_ID, "selection"
    )
    if cluster["operationCount"] != 1 or cluster["occurrenceCount"] != 7:
        raise RuntimeError("frozen selection cardinality changed")

    reviewed_path = None
    reviewed = None
    for path in sorted(corpus.glob("reviewed-clusters-*.jsonl.gz")):
        matches = [row for row in rows(path) if row["id"] == CLUSTER_ID]
        if matches:
            if reviewed is not None or len(matches) != 1:
                raise RuntimeError("reviewed cluster is not unique")
            reviewed_path, reviewed = path, matches[0]
    if reviewed is None or reviewed_path is None:
        raise RuntimeError("reviewed cluster missing")

    operation_path = None
    operation = None
    for path in sorted(corpus.glob("canonical-operations-*.jsonl.gz")):
        matches = [row for row in rows(path) if row["id"] == OPERATION_ID]
        if matches:
            if operation is not None or len(matches) != 1:
                raise RuntimeError("canonical operation is not unique")
            operation_path, operation = path, matches[0]
    if operation is None or operation_path is None:
        raise RuntimeError("canonical operation missing")

    workflow_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    workflow = only(
        rows(workflow_path), lambda row: row["clusterId"] == CLUSTER_ID, "workflow"
    )
    assessment_path = m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    assessment = only(
        rows(assessment_path),
        lambda row: row["clusterId"] == CLUSTER_ID,
        "initial assessment",
    )
    clue_path = m2 / "generated/assessments/pilot-clue-dispositions.jsonl.gz"
    clue_by_id = {
        row["clueId"]: row
        for row in rows(clue_path)
        if CLUSTER_ID in row["pilotClusterIds"]
    }

    occurrence_ids = {row["exampleId"] for row in workflow["source"]["statements"]}
    expected_occurrences = set(reviewed["occurrenceIds"])
    if occurrence_ids != expected_occurrences:
        raise RuntimeError("workflow statements do not equal reviewed occurrences")
    if set(operation["occurrenceIds"]) != expected_occurrences:
        raise RuntimeError("canonical operation does not equal reviewed occurrences")
    if reviewed["operationIds"] != [OPERATION_ID]:
        raise RuntimeError("reviewed operation set changed")
    if workflow["selectedOperationIds"] != [OPERATION_ID]:
        raise RuntimeError("workflow operation set changed")
    if set(assessment["staticClueIds"]) != set(clue_by_id):
        raise RuntimeError("historical clue frame is incomplete")

    statements = [
        {
            "id": row["exampleId"],
            "line": row["line"],
            "source": row["source"],
            "preparsedSourceSha256": row["preparsedSourceSha256"],
            "expectedOutputSha256": row["expectedOutputSha256"],
        }
        for row in workflow["source"]["statements"]
    ]
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-exact-cluster-scope",
        "clusterId": CLUSTER_ID,
        "portfolioId": cluster["portfolioId"],
        "selectionStratum": cluster["selectionStratum"],
        "operationCount": 1,
        "occurrenceCount": 7,
        "operation": {
            "id": operation["id"],
            "kind": operation["kind"],
            "module": operation["module"],
            "owner": operation["owner"],
            "doctestName": operation["doctestName"],
        },
        "review": reviewed["review"],
        "source": {
            "path": workflow["source"]["path"],
            "sourceSha256": workflow["source"]["statements"][0]["sourceSha256"],
            "groupStartLine": workflow["source"]["groupStartLine"],
            "statements": statements,
        },
        "workflow": {
            "id": workflow["workflowId"],
            "coverageKind": workflow["coverageKind"],
            "traceStatus": workflow["traceStatus"],
        },
        "historicalProviderClues": {
            "count": len(clue_by_id),
            "providers": sorted({row["providerId"] for row in clue_by_id.values()}),
            "ids": sorted(clue_by_id),
        },
        "m2ExitRequirement": cluster["m2ExitRequirement"],
        "authorityReceipts": [
            receipt(selection_path),
            receipt(reviewed_path),
            receipt(operation_path),
            receipt(workflow_path),
            receipt(assessment_path),
            receipt(clue_path),
        ],
        "gates": {
            "exactOperation": operation["id"] == OPERATION_ID,
            "exactOccurrenceSet": occurrence_ids == expected_occurrences,
            "workflowBound": workflow["clusterId"] == CLUSTER_ID,
            "historicalClueSetClosed": len(clue_by_id) == 39,
            "sourceHashPinned": workflow["source"]["statements"][0]["sourceSha256"]
            == "b3e3df2a75a127df98f322b3bb8d4e5b209ec48316c6566cdb75007f91ebabdd",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = HERE / "scope.json"
    encoded = json.dumps(generate(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not output.exists() or output.read_text(encoding="utf-8") != encoded:
            raise SystemExit("scope.json is stale; run generate_scope.py")
    else:
        output.write_text(encoded, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
