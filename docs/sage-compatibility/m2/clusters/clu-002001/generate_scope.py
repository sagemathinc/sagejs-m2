#!/usr/bin/env python3
"""Generate the frozen clu-002001 operation scope from pinned M1 artifacts."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
GENERATED = ROOT / "docs/sage-compatibility/generated/sage-10.9/clusters"
REVIEW = ROOT / "docs/sage-compatibility/cluster-m1.review.json"
CLUSTER = "clu-002001"
SOURCE_SHA256 = "bca0d7112e303f5cd34a1433693f5c4ff8e22eae263192ef0b205c437ae80692"


def build() -> dict:
    reviewed = json.loads(REVIEW.read_text())
    cluster = next(row for row in reviewed["clusters"] if row["id"] == CLUSTER)
    selected = set(cluster["operationIds"])
    operations = []
    for path in sorted(GENERATED.glob("canonical-operations-*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if row["id"] in selected:
                    operations.append(row)
    operations.sort(key=lambda row: row["id"])
    occurrences = sorted(
        {item for row in operations for item in row["occurrenceIds"]}
    )
    return {
        "schemaVersion": 1,
        "clusterId": CLUSTER,
        "title": cluster["title"],
        "sourceAuthority": {
            "release": "Sage 10.9",
            "module": "sage.coding.information_set_decoder",
            "path": "src/sage/coding/information_set_decoder.py",
            "sourceSha256": SOURCE_SHA256,
            "bytes": 43021,
        },
        "counts": {"operations": len(operations), "occurrences": len(occurrences)},
        "operations": operations,
        "occurrenceIds": occurrences,
        "gates": {
            "reviewedClusterExact": set(cluster["operationIds"]) == {row["id"] for row in operations},
            "allPublicSymbols": all(row["kind"] == "public-symbol" for row in operations),
            "singleModule": {row["module"] for row in operations} == {"sage.coding.information_set_decoder"},
            "oneOccurrenceEach": all(len(row["occurrenceIds"]) == 1 for row in operations),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    target = HERE / "scope.json"
    if args.check:
        if not target.exists() or target.read_text() != rendered:
            raise SystemExit("scope.json is stale")
    else:
        target.write_text(rendered)


if __name__ == "__main__":
    main()
