#!/usr/bin/env python3
"""Regenerate the reviewed clu-001011 boundary from frozen authorities."""
import argparse, glob, gzip, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]

def records(pattern):
    for path in glob.glob(str(ROOT / pattern)):
        with gzip.open(path, "rt") as stream:
            for line in stream:
                yield json.loads(line)

def build():
    reviewed = next(x for x in records("docs/sage-compatibility/generated/sage-10.9/clusters/reviewed-clusters-*.jsonl.gz") if x["id"] == "clu-001011")
    ids = set(reviewed["operationIds"])
    operations = sorted((x for x in records("docs/sage-compatibility/generated/sage-10.9/clusters/canonical-operations-*.jsonl.gz") if x["id"] in ids), key=lambda x: x["id"])
    occurrence_ids = {item for operation in operations for item in operation["occurrenceIds"]}
    occurrences = sorted((x for x in records("docs/sage-compatibility/generated/sage-10.9/clusters/input-occurrences-*.jsonl.gz") if x["id"] in occurrence_ids), key=lambda x: x["id"])
    pilot = json.loads((ROOT / "docs/sage-compatibility/m2/pilot-selection.json").read_text())
    selected = next(x for x in pilot["clusters"] if x["clusterId"] == "clu-001011")
    return {"schemaVersion": 1, "clusterId": "clu-001011", "reviewAuthority": reviewed["review"], "counts": {"operations": len(operations), "occurrences": len(occurrences)}, "staticProviderClues": {"historical": selected["historicalProviderClues"], "focused": selected["focusedProviderClues"]}, "operations": operations, "occurrences": occurrences, "gates": {"reviewedIdsExact": {x["id"] for x in operations} == ids, "reviewedOccurrencesExact": {x["id"] for x in occurrences} == set(reviewed["occurrenceIds"]), "exactCounts": len(operations) == 19 and len(occurrences) == 187, "allRunnable": all(x["nativeDisposition"] == "runnable" for x in occurrences)}}

def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--check", action="store_true"); args = parser.parse_args()
    text = json.dumps(build(), indent=2, sort_keys=True) + "\n"; target = HERE / "scope.json"
    if args.check and (not target.exists() or target.read_text() != text): raise SystemExit("stale scope")
    if not args.check: target.write_text(text)

if __name__ == "__main__": main()
