#!/usr/bin/env python3
"""Generate exact reviewed clu-000409 scope from frozen M1 authorities."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
CLUSTERS = ROOT / "docs/sage-compatibility/generated/sage-10.9/clusters"


def build() -> dict:
    with gzip.open(CLUSTERS / "reviewed-clusters-000.jsonl.gz", "rt") as source:
        reviewed = next(json.loads(line) for line in source if '"clu-000409"' in line)
    selected_ids = set(reviewed["operationIds"])
    operations = []
    for path in sorted(CLUSTERS.glob("canonical-operations-*.jsonl.gz")):
        with gzip.open(path, "rt") as source:
            operations.extend(
                row for line in source if (row := json.loads(line))["id"] in selected_ids
            )
    operations.sort(key=lambda row: row["id"])
    selected_occurrences = set(reviewed["occurrenceIds"])
    occurrences = []
    for path in sorted(CLUSTERS.glob("input-occurrences-*.jsonl.gz")):
        with gzip.open(path, "rt") as source:
            occurrences.extend(
                row
                for line in source
                if (row := json.loads(line))["id"] in selected_occurrences
            )
    occurrences.sort(key=lambda row: row["id"])
    modules = {}
    for row in occurrences:
        modules[row["path"]] = row["provenance"]["sourceFileSha256"]
    return {
        "schemaVersion": 1,
        "clusterId": "clu-000409",
        "reviewAuthority": reviewed["review"],
        "counts": {"operations": len(operations), "occurrences": len(occurrences)},
        "sourceAuthority": {
            "release": "Sage 10.9",
            "commit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "files": modules,
        },
        "operations": operations,
        "occurrences": occurrences,
        "gates": {
            "reviewedIdsExact": {row["id"] for row in operations} == selected_ids,
            "reviewedOccurrencesExact": {row["id"] for row in occurrences}
            == selected_occurrences,
            "operationOccurrenceReferencesExact": {
                item for row in operations for item in row["occurrenceIds"]
            }
            == selected_occurrences,
            "allDoctestBlocks": all(row["kind"] == "doctest-block" for row in operations),
            "exactModules": {row["module"] for row in operations}
            == {
                "sage.rings.padics.padic_generic",
                "sage.rings.padics.padic_generic_element",
            },
            "sourceHashesExact": modules
            == {
                "src/sage/rings/padics/padic_generic.py": "c328da14e44e61f011b81d01c517ed6f33051f4d2c2e5641b060c970ca0182ef",
                "src/sage/rings/padics/padic_generic_element.pyx": "113a58634d1c69bdaad604a82122e0ec1791394c20284312835e4472344c83af",
            },
            "exactCounts": len(operations) == 30 and len(occurrences) == 336,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    target = HERE / "scope.json"
    if args.check:
        if not target.exists() or target.read_text() != text:
            raise SystemExit("scope.json is stale")
    else:
        target.write_text(text)


if __name__ == "__main__":
    main()
