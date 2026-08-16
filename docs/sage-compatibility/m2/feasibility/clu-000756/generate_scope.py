#!/usr/bin/env python3
"""Generate the exact frozen authority for M2 cluster ``clu-000756``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
COMPAT = REPO / "docs/sage-compatibility"
PILOT = COMPAT / "m2/pilot-selection.json"
WORKFLOWS = COMPAT / "m2/generated/workflows/pilot-workflows.jsonl.gz"
CANONICAL = COMPAT / "generated/sage-10.9/clusters"
EXAMPLES = COMPAT / "generated/sage-10.9/native-doctests"
CLUES = COMPAT / "m2/generated/workflows/pilot-static-historical-clues.jsonl.gz"
CLUSTER_ID = "clu-000756"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path: Path) -> Iterable[dict[str, Any]]:
    opener = gzip.open if path.suffix == ".gz" else path.open
    with opener(path, "rt") as stream:
        for line in stream:
            yield json.loads(line)


def receipt(path: Path) -> dict[str, Any]:
    return {
        "path": path.relative_to(REPO).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }


def generate() -> dict[str, Any]:
    selection = json.loads(PILOT.read_text())
    selected = next(row for row in selection["clusters"] if row["clusterId"] == CLUSTER_ID)
    workflow = next(row for row in rows(WORKFLOWS) if row["clusterId"] == CLUSTER_ID)
    operation_ids = set(workflow["selectedOperationIds"])

    operations: dict[str, dict[str, Any]] = {}
    canonical_paths = sorted(CANONICAL.glob("canonical-operations-*.jsonl.gz"))
    for path in canonical_paths:
        for row in rows(path):
            if row["id"] in operation_ids:
                if row["id"] in operations:
                    raise RuntimeError(f"duplicate operation: {row['id']}")
                operations[row["id"]] = row
    if set(operations) != operation_ids:
        raise RuntimeError(f"missing operations: {sorted(operation_ids - set(operations))}")

    occurrence_ids = {
        occurrence_id
        for operation in operations.values()
        for occurrence_id in operation["occurrenceIds"]
    }
    occurrences: dict[str, dict[str, Any]] = {}
    example_paths = sorted(EXAMPLES.glob("native-doctest-examples-*.jsonl.gz"))
    used_example_paths: set[Path] = set()
    for path in example_paths:
        for row in rows(path):
            if row["id"] in occurrence_ids:
                if row["id"] in occurrences:
                    raise RuntimeError(f"duplicate occurrence: {row['id']}")
                occurrences[row["id"]] = row
                used_example_paths.add(path)
    if set(occurrences) != occurrence_ids:
        raise RuntimeError(
            f"missing occurrences: {sorted(occurrence_ids - set(occurrences))}"
        )

    clues = [row for row in rows(CLUES) if CLUSTER_ID in row["clusterIds"]]
    if len({row["clueId"] for row in clues}) != len(clues):
        raise RuntimeError("duplicate static clue")

    sorted_operations = sorted(operations.values(), key=lambda row: row["id"])
    sorted_occurrences = sorted(occurrences.values(), key=lambda row: row["id"])
    sorted_clues = sorted(clues, key=lambda row: row["clueId"])
    clue_counts: dict[str, int] = {}
    for clue in sorted_clues:
        provider = clue["providerId"]
        clue_counts[provider] = clue_counts.get(provider, 0) + 1

    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-frozen-cluster-scope",
        "clusterId": CLUSTER_ID,
        "title": selected["title"],
        "portfolioId": selected["portfolioId"],
        "selectionStratum": selected["selectionStratum"],
        "counts": {
            "operations": len(sorted_operations),
            "occurrences": len(sorted_occurrences),
            "assignments": sum(len(row["occurrenceIds"]) for row in sorted_operations),
            "staticClues": len(sorted_clues),
        },
        "operations": sorted_operations,
        "occurrences": sorted_occurrences,
        "staticHistoricalClues": sorted_clues,
        "clueSummary": {"byProvider": dict(sorted(clue_counts.items()))},
        "pilotWorkflow": workflow,
        "authorityReceipts": {
            "pilotSelection": receipt(PILOT),
            "workflow": receipt(WORKFLOWS),
            "canonicalOperationShards": [receipt(path) for path in canonical_paths],
            "occurrenceShards": [receipt(path) for path in sorted(used_example_paths)],
            "staticClues": receipt(CLUES),
        },
        "gates": {
            "exactSelectionCounts": selected["operationCount"] == 28
            and selected["occurrenceCount"] == 82,
            "operationIdsExact": len(sorted_operations) == len(operation_ids) == 28,
            "occurrenceIdsExact": len(sorted_occurrences) == len(occurrence_ids) == 82,
            "assignmentIdsExact": all(
                occurrence_id in occurrences
                for operation in sorted_operations
                for occurrence_id in operation["occurrenceIds"]
            ),
            "singleFrozenModule": {
                row["module"] for row in sorted_operations
            }
            == {"sage.tests.benchmark"},
            "staticCluesExact": len(sorted_clues) == 10
            and clue_counts == {"gap": 1, "maxima": 1, "pari": 2, "singular": 6},
            "workflowWasImportOnly": workflow["coverageKind"] == "import-only",
        },
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = HERE / "scope.json"
    encoded = json.dumps(generate(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not path.is_file() or path.read_text() != encoded:
            raise SystemExit(f"stale generated file: {path}")
    else:
        path.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
