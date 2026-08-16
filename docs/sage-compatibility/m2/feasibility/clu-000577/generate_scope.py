#!/usr/bin/env python3
"""Derive the exact frozen scope and closed schema for cluster ``clu-000577``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
CLUSTER_ID = "clu-000577"
OPERATION_ID = "op-fdb480a04a13a7808c84248d"
REPRESENTATIVE_OPERATION_IDENTITY = {
    "id": OPERATION_ID,
    "module": "sage.databases.cremona",
    "name": "sage.databases.cremona.MiniCremonaDatabase.data_from_coefficients",
}
OCCURRENCE_IDS = [
    "312bf195a7f40f30d5ac05fe060fe68c863a3c59d790baa40de4329d28e7acab",
    "d3392c0f0a9d4d2605cd2d6271baeb0ebf4424de088fa643e9d5cd8948b52cfa",
    "5f231eaa706da1f53a360920096bf110e0674594b07ba62152038596ac4cc916",
    "a2e75bbed567a7455b39b5e2e920143025b97cbfe062144700fc51db68ef90cc",
    "1095a0db6e79e2450a092dcebddd73e25c375ac26b26af5892917b34b9553834",
    "90e11f0fe5cb4e509f0385a9311d58d2eaf1851ff2f1dbc2cb0da1caecf4dd42",
    "cd85bb2cd6f4bca1a94c73c94c8055388482dafa83376d05b304f8cb60218b3c",
]


def load(path: str) -> Any:
    return json.loads((ROOT / path).read_text())


def rows(path: str) -> list[dict[str, Any]]:
    with gzip.open(ROOT / path, "rt") as stream:
        return [json.loads(line) for line in stream]


def receipt(path: str) -> dict[str, Any]:
    value = ROOT / path
    return {
        "path": path,
        "bytes": value.stat().st_size,
        "sha256": hashlib.sha256(value.read_bytes()).hexdigest(),
    }


def assert_pilot_authority(selection: dict[str, Any]) -> None:
    """Fail closed if the frozen pilot representative operation drifts."""

    representatives = selection.get("representativeOperations")
    if not isinstance(representatives, list) or len(representatives) != 1:
        raise RuntimeError("pilot representative operation cardinality drifted")
    identity = {
        key: representatives[0].get(key) for key in REPRESENTATIVE_OPERATION_IDENTITY
    }
    if identity != REPRESENTATIVE_OPERATION_IDENTITY:
        raise RuntimeError("pilot representative operation identity drifted")


def schema_for(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": "object",
            "required": list(value),
            "properties": {key: schema_for(item) for key, item in value.items()},
            "additionalProperties": False,
        }
    if isinstance(value, list):
        return {
            "type": "array",
            "prefixItems": [schema_for(item) for item in value],
            "items": False,
            "minItems": len(value),
            "maxItems": len(value),
        }
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    return {"type": "string"}


def build() -> dict[str, Any]:
    selection_path = "docs/sage-compatibility/m2/pilot-selection.json"
    operations_path = (
        "docs/sage-compatibility/generated/sage-10.9/clusters/"
        "canonical-operations-010.jsonl.gz"
    )
    occurrences_glob = (
        "docs/sage-compatibility/generated/sage-10.9/native-doctests/"
        "native-doctest-examples-*.jsonl.gz"
    )
    reviewed_path = (
        "docs/sage-compatibility/generated/sage-10.9/clusters/"
        "reviewed-clusters-000.jsonl.gz"
    )
    workflow_path = (
        "docs/sage-compatibility/m2/generated/workflows/pilot-workflows.jsonl.gz"
    )
    trace_path = "docs/sage-compatibility/m2/generated/traces/workflow-results.jsonl.gz"
    clues_path = (
        "docs/sage-compatibility/m2/generated/assessments/"
        "pilot-clue-dispositions.jsonl.gz"
    )

    selection = next(
        row
        for row in load(selection_path)["clusters"]
        if row["clusterId"] == CLUSTER_ID
    )
    operation = next(row for row in rows(operations_path) if row["id"] == OPERATION_ID)
    reviewed = next(row for row in rows(reviewed_path) if row["id"] == CLUSTER_ID)
    workflow = next(
        row for row in rows(workflow_path) if row["clusterId"] == CLUSTER_ID
    )
    trace = next(row for row in rows(trace_path) if row["clusterId"] == CLUSTER_ID)
    clues = sorted(
        [row for row in rows(clues_path) if CLUSTER_ID in row["clusterIds"]],
        key=lambda row: row["clueId"],
    )
    occurrence_by_id: dict[str, Any] = {}
    occurrence_paths = sorted(ROOT.glob(occurrences_glob))
    for path in occurrence_paths:
        with gzip.open(path, "rt") as stream:
            for line in stream:
                row = json.loads(line)
                if row.get("id") in OCCURRENCE_IDS:
                    occurrence_by_id[row["id"]] = row
    occurrences = [occurrence_by_id[item] for item in OCCURRENCE_IDS]

    if operation["occurrenceIds"] != sorted(OCCURRENCE_IDS):
        raise RuntimeError("canonical operation occurrence set drifted")
    if reviewed["operationIds"] != [OPERATION_ID]:
        raise RuntimeError("reviewed cluster operation set drifted")
    if selection["operationCount"] != 1 or selection["occurrenceCount"] != 7:
        raise RuntimeError("pilot selection counts drifted")
    assert_pilot_authority(selection)
    if len(clues) != 4:
        raise RuntimeError("expected exactly four historical PARI clue dispositions")

    return {
        "artifactKind": "sagejs-m2-cremona-selected-scope",
        "schemaVersion": 1,
        "clusterId": CLUSTER_ID,
        "portfolioId": selection["portfolioId"],
        "title": selection["title"],
        "selection": {
            "stratum": selection["selectionStratum"],
            "operationIds": [OPERATION_ID],
            "occurrenceIds": OCCURRENCE_IDS,
            "counts": {"operations": 1, "occurrences": 7},
            "exitRequirement": selection["m2ExitRequirement"],
        },
        "operation": operation,
        "occurrences": occurrences,
        "reviewedCluster": reviewed,
        "pilotWorkflow": workflow,
        "pilotTrace": trace,
        "workflowScopeFinding": {
            "selectedDoctestGroupStartLine": 894,
            "workflowDoctestGroupStartLine": workflow["source"]["groupStartLine"],
            "workflowExercisesSelectedOperation": False,
            "reason": (
                "The pilot workflow exercises MiniCremonaDatabase construction and "
                "allcurves at the neighboring class doctest group, not the selected "
                "data_from_coefficients doctest block."
            ),
        },
        "historicalClueDispositions": clues,
        "clueConclusion": {
            "selectedRows": 4,
            "providerIds": ["pari"],
            "allUnobservedInCompletedWorkflow": all(
                row["dynamicDisposition"] == "unobserved-in-completed-workflow"
                for row in clues
            ),
            "exactSelectedCallsitesObserved": sum(
                bool(row["exactStaticClueCallsiteObserved"]) for row in clues
            ),
            "interpretation": (
                "All four PARI clues are module-neighbor clues at lines 562-624; "
                "the selected method at line 892 performs data lookup and contains "
                "no PARI import or call."
            ),
        },
        "inputReceipts": [
            receipt(selection_path),
            receipt(operations_path),
            receipt(reviewed_path),
            receipt(workflow_path),
            receipt(trace_path),
            receipt(clues_path),
            *[
                receipt(str(path.relative_to(ROOT)))
                for path in occurrence_paths
                if path.name
                in {
                    "native-doctest-examples-007.jsonl.gz",
                }
            ],
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    value = build()
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://sagejs.org/schemas/m2-cremona-selected-scope-v1.json",
        **schema_for(value),
    }
    outputs = {"scope.json": value, "scope.schema.json": schema}
    for name, document in outputs.items():
        rendered = json.dumps(document, indent=2, sort_keys=True) + "\n"
        path = HERE / name
        if options.check:
            if not path.exists() or path.read_text() != rendered:
                raise SystemExit(f"stale generated artifact: {name}")
        else:
            path.write_text(rendered)


if __name__ == "__main__":
    main()
