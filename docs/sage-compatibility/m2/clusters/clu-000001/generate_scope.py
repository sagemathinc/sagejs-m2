#!/usr/bin/env python3
"""Generate the reviewed clu-000001 scope from canonical M1 artifacts."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
GENERATED = ROOT / "docs/sage-compatibility/generated/sage-10.9/clusters"


def build() -> dict:
    reviewed_path = GENERATED / "reviewed-clusters-000.jsonl.gz"
    with gzip.open(reviewed_path, "rt") as source:
        reviewed = next(json.loads(line) for line in source if '"clu-000001"' in line)
    selected = set(reviewed["operationIds"])
    rows = []
    for path in sorted(GENERATED.glob("canonical-operations-*.jsonl.gz")):
        with gzip.open(path, "rt") as source:
            rows.extend(row for line in source if (row := json.loads(line))["id"] in selected)
    rows.sort(key=lambda row: row["id"])
    occurrences = {item for row in rows for item in row["occurrenceIds"]}
    return {
        "schemaVersion": 1,
        "clusterId": "clu-000001",
        "reviewAuthority": {
            "reviewedBy": reviewed["review"]["reviewedBy"],
            "revision": reviewed["review"]["revision"],
        },
        "counts": {"operations": len(rows), "occurrences": len(occurrences)},
        "sourceAuthority": {
            "release": "Sage 10.9",
            "modules": {
                "sage.groups.perm_gps.permgroup": {
                    "bytes": 198378,
                    "sha256": "9a7ab311730d153a78f099a4b000c0a7db4240e80e3801ac048ccd46622b7333",
                },
                "sage.groups.perm_gps.permgroup_named": {
                    "bytes": 120057,
                    "sha256": "2ed0acc0a319095cc83595cbcd3759f3352fe0e6fe0780cc50d32444f5fe68e5",
                },
            },
        },
        "operations": rows,
        "gates": {
            "reviewedIdsExact": {row["id"] for row in rows} == selected,
            "reviewedOccurrencesExact": occurrences == set(reviewed["occurrenceIds"]),
            "allDoctestBlocks": all(row["kind"] == "doctest-block" for row in rows),
            "exactModules": {row["module"] for row in rows}
            == {
                "sage.groups.perm_gps.permgroup",
                "sage.groups.perm_gps.permgroup_named",
            },
            "exactCounts": len(rows) == 29 and len(occurrences) == 207,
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
