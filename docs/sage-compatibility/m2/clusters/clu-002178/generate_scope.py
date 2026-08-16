#!/usr/bin/env python3
"""Generate the frozen clu-002178 scope from the pinned M1 corpus."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
CLUSTER = "clu-002178"
SOURCE_SHA256 = "ed0a8d5ae6143cb6ba59c3d56ae4e010d74924c3c1a7a33a52a5db1c349b4b6b"


def receipt(path: Path) -> dict:
    return {"path": str(path.relative_to(REPO)), "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def build() -> dict:
    review_path = REPO / "docs/sage-compatibility/cluster-m1.review.json"
    reviewed = json.loads(review_path.read_text())
    cluster = next(row for row in reviewed["clusters"] if row["id"] == CLUSTER)
    selected = set(cluster["operationIds"])
    operations = []
    shards = []
    for path in sorted((REPO / "docs/sage-compatibility/generated/sage-10.9/clusters").glob("canonical-operations-*.jsonl.gz")):
        matched = False
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if row["id"] in selected:
                    operations.append(row)
                    matched = True
        if matched:
            shards.append(receipt(path))
    operations.sort(key=lambda row: row["id"])
    occurrences = sorted({item for row in operations for item in row["occurrenceIds"]})
    return {
        "schemaVersion": 1,
        "clusterId": CLUSTER,
        "title": cluster["title"],
        "sourceAuthority": {"release": "Sage 10.9", "module": "sage.calculus.riemann",
                            "path": "src/sage/calculus/riemann.pyx", "bytes": 59262,
                            "sourceSha256": SOURCE_SHA256},
        "inputs": {"review": receipt(review_path), "operationShards": shards},
        "counts": {"operations": len(operations), "occurrences": len(occurrences)},
        "operations": operations,
        "occurrenceIds": occurrences,
        "gates": {
            "reviewedClusterExact": selected == {row["id"] for row in operations},
            "allPublicSymbols": all(row["kind"] == "public-symbol" for row in operations),
            "singleModule": {row["module"] for row in operations} == {"sage.calculus.riemann"},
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
