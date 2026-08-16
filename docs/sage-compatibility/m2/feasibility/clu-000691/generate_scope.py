#!/usr/bin/env python3
"""Generate the exact frozen scope for M2 cluster `clu-000691`."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
CORPUS = ROOT / "docs/sage-compatibility/generated/sage-10.9"
M2 = ROOT / "docs/sage-compatibility/m2"
CLUSTER_ID = "clu-000691"


def rows(path: Path) -> Iterable[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(path: Path) -> dict[str, Any]:
    return {
        "path": str(path.relative_to(ROOT)),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }


def exact_schema(value: Any, title: str) -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://sagejs.org/schemas/{CLUSTER_ID}-{title}.json",
        "title": title,
        "const": value,
    }


def one(values: Iterable[dict[str, Any]], predicate: Any, label: str) -> dict[str, Any]:
    selected = [value for value in values if predicate(value)]
    if len(selected) != 1:
        raise RuntimeError(f"expected one {label}, found {len(selected)}")
    return selected[0]


def generate() -> dict[str, Any]:
    cluster_paths = sorted((CORPUS / "clusters").glob("reviewed-clusters-*.jsonl.gz"))
    reviewed = one(
        (row for path in cluster_paths for row in rows(path)),
        lambda row: row["id"] == CLUSTER_ID,
        "reviewed cluster",
    )
    operation_ids = set(reviewed["operationIds"])
    occurrence_ids = set(reviewed["occurrenceIds"])

    operation_paths = sorted(
        (CORPUS / "clusters").glob("canonical-operations-*.jsonl.gz")
    )
    operations = sorted(
        (
            row
            for path in operation_paths
            for row in rows(path)
            if row["id"] in operation_ids
        ),
        key=lambda row: row["id"],
    )
    occurrence_paths = sorted(
        (CORPUS / "clusters").glob("input-occurrences-*.jsonl.gz")
    )
    occurrences = sorted(
        (
            row
            for path in occurrence_paths
            for row in rows(path)
            if row["id"] in occurrence_ids
        ),
        key=lambda row: row["id"],
    )
    if {row["id"] for row in operations} != operation_ids:
        raise RuntimeError("canonical operation scope is incomplete")
    if {row["id"] for row in occurrences} != occurrence_ids:
        raise RuntimeError("authoritative occurrence scope is incomplete")
    if any(row["nativeDisposition"] != "runnable" for row in occurrences):
        raise RuntimeError("selected scope contains a non-runnable occurrence")
    if any(
        row["provenance"]["sourceFileSha256"]
        != "2a83cdb8ce9ee134e1bea1ad78c4dc6ae4b60fbf46f01dfb0654275485a9341d"
        for row in occurrences
    ):
        raise RuntimeError("selected occurrence source file drifted")

    selection_path = M2 / "pilot-selection.json"
    selection_doc = json.loads(selection_path.read_text())
    selection = one(
        selection_doc["clusters"],
        lambda row: row["clusterId"] == CLUSTER_ID,
        "pilot selection",
    )
    if (selection["operationCount"], selection["occurrenceCount"]) != (25, 150):
        raise RuntimeError("pilot selection count drift")

    clue_path = CORPUS / "backend-attribution/backend-clues.jsonl.gz"
    clues = sorted(
        (
            row
            for row in rows(clue_path)
            if row["path"] == "src/sage/misc/randstate.pyx"
        ),
        key=lambda row: row["clueId"],
    )
    provider_counts: dict[str, int] = {}
    for clue in clues:
        provider = clue["provider"]["id"]
        provider_counts[provider] = provider_counts.get(provider, 0) + 1

    workflow_path = M2 / "generated/workflows/pilot-workflows.jsonl.gz"
    trace_path = M2 / "generated/traces/workflow-results.jsonl.gz"
    assessment_path = M2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    workflow = one(
        rows(workflow_path), lambda row: row["clusterId"] == CLUSTER_ID, "workflow"
    )
    trace = one(rows(trace_path), lambda row: row["clusterId"] == CLUSTER_ID, "trace")
    initial_assessment = one(
        rows(assessment_path),
        lambda row: row["clusterId"] == CLUSTER_ID,
        "initial assessment",
    )

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-exact-cluster-scope",
        "clusterId": CLUSTER_ID,
        "counts": {
            "operations": len(operations),
            "occurrences": len(occurrences),
            "runnableOccurrences": sum(
                row["nativeDisposition"] == "runnable" for row in occurrences
            ),
            "staticProviderClues": len(clues),
            "staticProviderCluesByProvider": dict(sorted(provider_counts.items())),
        },
        "selection": selection,
        "reviewedCluster": reviewed,
        "operations": operations,
        "occurrences": occurrences,
        "staticProviderClues": clues,
        "pilotWorkflow": workflow,
        "pilotTrace": trace,
        "initialAssessment": initial_assessment,
        "source": {
            "path": "src/sage/misc/randstate.pyx",
            "bytes": 39542,
            "sha256": "2a83cdb8ce9ee134e1bea1ad78c4dc6ae4b60fbf46f01dfb0654275485a9341d",
        },
        "receipts": [
            receipt(selection_path),
            receipt(workflow_path),
            receipt(trace_path),
            receipt(assessment_path),
            receipt(clue_path),
            *[receipt(path) for path in cluster_paths],
            *[receipt(path) for path in operation_paths],
            *[receipt(path) for path in occurrence_paths],
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    value = generate()
    rendered = json.dumps(value, indent=2, sort_keys=True) + "\n"
    schema = (
        json.dumps(exact_schema(value, "scope-v1"), indent=2, sort_keys=True) + "\n"
    )
    if options.check:
        if (HERE / "scope.json").read_text() != rendered:
            raise SystemExit("scope.json is stale")
        if (HERE / "scope.schema.json").read_text() != schema:
            raise SystemExit("scope.schema.json is stale")
        return
    (HERE / "scope.json").write_text(rendered)
    (HERE / "scope.schema.json").write_text(schema)


if __name__ == "__main__":
    main()
