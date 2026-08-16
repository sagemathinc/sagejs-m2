"""Materialize the frozen authoritative scope for M2 cluster `clu-000291`."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path


CLUSTER_ID = "clu-000291"
ROOT = Path(__file__).resolve().parents[5]
GENERATED = ROOT / "docs/sage-compatibility/generated/sage-10.9"
PATTERNS = (
    "audit-frames/cluster-assignment-reconciliation-*.jsonl.gz",
    "clusters/canonical-operations-*.jsonl.gz",
    "clusters/input-occurrences-*.jsonl.gz",
)


def rows(paths: list[Path]):
    for path in paths:
        with gzip.open(path, "rt") as source:
            for line in source:
                yield json.loads(line)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture():
    groups = [[*sorted(GENERATED.glob(pattern))] for pattern in PATTERNS]
    assignments = sorted(
        (row for row in rows(groups[0]) if row.get("primaryClusterId") == CLUSTER_ID),
        key=lambda row: row["id"],
    )
    occurrence_ids = {row["id"] for row in assignments}
    operations = sorted(
        (
            row
            for row in rows(groups[1])
            if occurrence_ids.intersection(row["occurrenceIds"])
        ),
        key=lambda row: row["id"],
    )
    occurrences = sorted(
        (row for row in rows(groups[2]) if row["id"] in occurrence_ids),
        key=lambda row: row["id"],
    )
    assert len(assignments) == len(occurrences) == 15
    assert len(operations) == 15
    assert {
        occurrence_id
        for operation in operations
        for occurrence_id in operation["occurrenceIds"]
    } == occurrence_ids
    occurrence_by_id = {row["id"]: row for row in occurrences}
    selected_scope = {"operations": operations, "occurrences": occurrences}
    encoded_scope = json.dumps(
        selected_scope, sort_keys=True, separators=(",", ":")
    ).encode()
    resource_files = []
    for paths in groups:
        for path in paths:
            resource_files.append(
                {
                    "path": str(path.relative_to(ROOT)),
                    "bytes": path.stat().st_size,
                    "sha256": digest(path),
                }
            )
    review_bindings = []
    for relative in (
        "docs/sage-compatibility/m2/pilot-selection.json",
        "docs/sage-compatibility/cluster-m1.review.json",
    ):
        path = ROOT / relative
        review_bindings.append(
            {"path": relative, "bytes": path.stat().st_size, "sha256": digest(path)}
        )
    return {
        "schemaVersion": 1,
        "clusterId": CLUSTER_ID,
        "operationCount": len(operations),
        "occurrenceCount": len(occurrences),
        "scopeSha256": hashlib.sha256(encoded_scope).hexdigest(),
        "operationOccurrences": [
            {
                "id": operation["id"],
                "module": operation["module"],
                "objectType": operation["objectType"],
                "owner": operation["owner"],
                "publicName": operation["publicName"],
                "occurrences": [
                    {
                        "id": occurrence_id,
                        "signature": occurrence_by_id[occurrence_id]["signature"],
                        "documentedByModule": occurrence_by_id[occurrence_id][
                            "documentedByModule"
                        ],
                        "provenance": occurrence_by_id[occurrence_id]["provenance"],
                    }
                    for occurrence_id in sorted(operation["occurrenceIds"])
                ],
            }
            for operation in operations
        ],
        "resourceFiles": resource_files,
        "reviewBindings": review_bindings,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", type=Path)
    arguments = parser.parse_args()
    encoded = json.dumps(capture(), indent=2, sort_keys=True) + "\n"
    if arguments.check is not None:
        assert arguments.check.read_text() == encoded
    else:
        print(encoded, end="")


if __name__ == "__main__":
    main()
