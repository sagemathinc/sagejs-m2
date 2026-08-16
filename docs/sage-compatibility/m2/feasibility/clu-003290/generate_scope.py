#!/usr/bin/env python3
"""Regenerate the exact M1/M2 scope receipt for this feasibility cluster."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    directory = Path(__file__).resolve().parent
    cluster_id = directory.name
    repo_root = directory.parents[4]
    cluster_root = repo_root / "docs/sage-compatibility/generated/sage-10.9/clusters"
    reviewed = []
    for path in sorted(cluster_root.glob("reviewed-clusters-*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            reviewed.extend(json.loads(line) for line in stream if cluster_id in line)
    if len(reviewed) != 1 or reviewed[0]["id"] != cluster_id:
        raise RuntimeError(f"expected one reviewed cluster {cluster_id}")
    cluster = reviewed[0]
    wanted = set(cluster["operationIds"])
    operations = []
    operation_artifacts = []
    for path in sorted(cluster_root.glob("canonical-operations-*.jsonl.gz")):
        found = []
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if row["id"] in wanted:
                    found.append(row)
        if found:
            operations.extend(found)
            operation_artifacts.append(
                {
                    "path": path.relative_to(repo_root).as_posix(),
                    "sha256": sha256(path),
                }
            )
    if {row["id"] for row in operations} != wanted:
        raise RuntimeError("canonical operation frame is incomplete")
    workflow_path = (
        repo_root
        / "docs/sage-compatibility/m2/generated/workflows/pilot-workflows.jsonl.gz"
    )
    with gzip.open(workflow_path, "rt", encoding="utf-8") as stream:
        workflows = [json.loads(line) for line in stream if cluster_id in line]
    if len(workflows) != 1 or workflows[0]["clusterId"] != cluster_id:
        raise RuntimeError("frozen workflow frame is incomplete")
    selection_path = repo_root / "docs/sage-compatibility/m2/pilot-selection.json"
    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    selected = [row for row in selection["clusters"] if row["clusterId"] == cluster_id]
    if len(selected) != 1:
        raise RuntimeError("pilot selection frame is incomplete")
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-scope",
        "assessmentContract": "sagejs-m2-bounded-feasibility-v1",
        "clusterId": cluster_id,
        "portfolioId": cluster["portfolioId"],
        "title": cluster["title"],
        "operationIds": cluster["operationIds"],
        "occurrenceIds": cluster["occurrenceIds"],
        "operations": sorted(
            (
                {
                    "id": row["id"],
                    "module": row["module"],
                    "objectType": row["objectType"],
                    "owner": row["owner"],
                    "publicName": row["publicName"],
                    "occurrenceIds": row["occurrenceIds"],
                }
                for row in operations
            ),
            key=lambda row: row["id"],
        ),
        "m1Review": cluster["review"],
        "selection": selected[0],
        "workflow": workflows[0],
        "sourceReceipts": {
            "canonicalOperationArtifacts": operation_artifacts,
            "pilotSelection": {
                "path": selection_path.relative_to(repo_root).as_posix(),
                "sha256": sha256(selection_path),
            },
            "pilotWorkflows": {
                "path": workflow_path.relative_to(repo_root).as_posix(),
                "sha256": sha256(workflow_path),
            },
        },
    }
    encoded = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    output = directory / "scope.json"
    if args.check:
        if not output.is_file() or output.read_text(encoding="utf-8") != encoded:
            print(f"stale scope receipt: {output}", file=sys.stderr)
            return 1
    else:
        output.write_text(encoded, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
