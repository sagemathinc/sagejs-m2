#!/usr/bin/env python3
"""Generate the exact authoritative M2 scope for ``clu-001307``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any


CLUSTER_ID = "clu-001307"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
DEFAULT_OUTPUT = HERE / "scope.json"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def file_receipt(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": relative(path),
        "bytes": len(data),
        "sha256": sha256(data),
    }


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl_gzip(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as source:
        return [json.loads(line) for line in source]


def exact_row(
    path: Path,
    key: str,
    value: str,
) -> dict[str, Any]:
    rows = [row for row in read_jsonl_gzip(path) if row.get(key) == value]
    if len(rows) != 1:
        raise ValueError(f"expected one {key}={value} row in {relative(path)}")
    return rows[0]


def gzip_receipt(path: Path, manifest_entry: dict[str, Any]) -> dict[str, Any]:
    compressed = path.read_bytes()
    decoded = gzip.decompress(compressed)
    receipt = {
        "path": relative(path),
        "bytes": len(compressed),
        "sha256": sha256(compressed),
        "rows": len(decoded.splitlines()),
        "uncompressedBytes": len(decoded),
        "uncompressedSha256": sha256(decoded),
    }
    expected = {
        "bytes": manifest_entry["compressedBytes"],
        "sha256": manifest_entry["compressedSha256"],
        "rows": manifest_entry["rows"],
        "uncompressedBytes": manifest_entry["uncompressedBytes"],
        "uncompressedSha256": manifest_entry["uncompressedSha256"],
    }
    if {key: receipt[key] for key in expected} != expected:
        raise ValueError(f"canonical shard receipt mismatch: {relative(path)}")
    return receipt


def build_scope() -> dict[str, Any]:
    pilot_path = ROOT / "docs/sage-compatibility/m2/pilot-selection.json"
    workflow_path = (
        ROOT
        / "docs/sage-compatibility/m2/generated/workflows/pilot-workflows.jsonl.gz"
    )
    trace_path = (
        ROOT
        / "docs/sage-compatibility/m2/generated/traces/workflow-results.jsonl.gz"
    )
    assessment_path = (
        ROOT
        / "docs/sage-compatibility/m2/generated/assessments/pilot-cluster-assessments.jsonl.gz"
    )
    cluster_directory = (
        ROOT / "docs/sage-compatibility/generated/sage-10.9/clusters"
    )
    manifest_path = cluster_directory / "manifest.json"

    pilot = read_json(pilot_path)
    selection_rows = [
        row for row in pilot["clusters"] if row["clusterId"] == CLUSTER_ID
    ]
    if len(selection_rows) != 1:
        raise ValueError("pilot selection must contain exactly one cluster row")
    selection = selection_rows[0]
    workflow = exact_row(workflow_path, "clusterId", CLUSTER_ID)
    trace = exact_row(trace_path, "clusterId", CLUSTER_ID)
    assessment = exact_row(assessment_path, "clusterId", CLUSTER_ID)

    if workflow["workflowId"] != trace["workflowId"]:
        raise ValueError("workflow/trace identity mismatch")
    if workflow["workflowId"] != assessment["workflowId"]:
        raise ValueError("workflow/assessment identity mismatch")
    if trace["status"] != "passed" or assessment["workflowStatus"] != "passed":
        raise ValueError("selected Sage workflow is not passing")

    selected_ids = sorted(workflow["selectedOperationIds"])
    if len(selected_ids) != 4 or len(set(selected_ids)) != 4:
        raise ValueError("workflow does not expose exactly four operations")

    manifest = read_json(manifest_path)
    artifact_entries = {
        item["name"]: item
        for item in manifest["artifacts"]
        if item["name"].startswith("canonical-operations-")
    }
    operations: dict[str, dict[str, Any]] = {}
    shard_receipts = []
    for name, entry in sorted(artifact_entries.items()):
        path = cluster_directory / name
        matching = [
            row for row in read_jsonl_gzip(path) if row["id"] in selected_ids
        ]
        if not matching:
            continue
        shard_receipts.append(gzip_receipt(path, entry))
        for operation in matching:
            if operation["id"] in operations:
                raise ValueError(f"duplicate operation {operation['id']}")
            operations[operation["id"]] = operation
    if set(operations) != set(selected_ids):
        raise ValueError("canonical shards do not cover the selected operations")

    operation_scope = []
    occurrence_ids = []
    for operation_id in selected_ids:
        operation = operations[operation_id]
        current_occurrences = operation["occurrenceIds"]
        occurrence_ids.extend(current_occurrences)
        operation_scope.append(
            {
                "operationId": operation_id,
                "occurrenceIds": current_occurrences,
                "kind": operation["kind"],
                "module": operation["module"],
                "owner": operation["owner"],
                "publicName": operation["publicName"],
                "objectType": operation["objectType"],
            }
        )
    occurrence_ids.sort()
    if len(occurrence_ids) != 4 or len(set(occurrence_ids)) != 4:
        raise ValueError("canonical operations do not expose four unique occurrences")
    if selection["operationCount"] != 4 or selection["occurrenceCount"] != 4:
        raise ValueError("pilot selection count mismatch")

    facts = {
        "cluster": {
            "clusterId": CLUSTER_ID,
            "portfolioId": selection["portfolioId"],
            "title": selection["title"],
            "module": selection["modules"][0],
            "operationCount": 4,
            "occurrenceCount": 4,
            "workflowId": workflow["workflowId"],
        },
        "operationIds": selected_ids,
        "occurrenceIds": occurrence_ids,
        "operations": operation_scope,
    }
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-cluster-authority-scope",
        "target": pilot["target"],
        **facts,
        "authorityInputs": {
            "pilotSelection": file_receipt(pilot_path),
            "clusterManifest": file_receipt(manifest_path),
            "canonicalOperationShards": shard_receipts,
            "workflowFrame": file_receipt(workflow_path),
            "traceFrame": file_receipt(trace_path),
            "assessmentFrame": file_receipt(assessment_path),
        },
        "scopeSha256": sha256(canonical_json(facts)),
        "gates": {
            "exactOperationCount": True,
            "exactOccurrenceCount": True,
            "workflowOperationIdsMatchCanonical": True,
            "workflowTracePassed": True,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    payload = json.dumps(build_scope(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.exists() or args.output.read_text(encoding="utf-8") != payload:
            raise SystemExit("scope differs from authoritative generated result")
        return
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(payload, encoding="utf-8")


if __name__ == "__main__":
    main()
