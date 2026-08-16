#!/usr/bin/env python3
"""Generate the exact frozen M2 scope for ``clu-004868``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-004868"


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def only(rows: Iterable[dict[str, Any]], predicate: Any, label: str) -> dict[str, Any]:
    selected = [row for row in rows if predicate(row)]
    if len(selected) != 1:
        raise RuntimeError(f"expected one {label}, found {len(selected)}")
    return selected[0]


def generate(repo_root: Path) -> dict[str, Any]:
    m2 = repo_root / "docs/sage-compatibility/m2"
    corpus = repo_root / "docs/sage-compatibility/generated/sage-10.9"
    selection_path = m2 / "pilot-selection.json"
    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    selected = only(
        selection["clusters"],
        lambda row: row["clusterId"] == CLUSTER_ID,
        "pilot selection",
    )

    reviewed = None
    reviewed_shard = None
    for path in sorted((corpus / "clusters").glob("reviewed-clusters-*.jsonl.gz")):
        rows = [row for row in jsonl(path) if row["id"] == CLUSTER_ID]
        if rows:
            if reviewed is not None or len(rows) != 1:
                raise RuntimeError("reviewed cluster is not unique")
            reviewed = rows[0]
            reviewed_shard = path
    if reviewed is None or reviewed_shard is None:
        raise RuntimeError("reviewed cluster is missing")

    operation_ids = set(reviewed["operationIds"])
    occurrence_ids = set(reviewed["occurrenceIds"])
    operations: dict[str, dict[str, Any]] = {}
    operation_shards: set[Path] = set()
    for path in sorted((corpus / "clusters").glob("canonical-operations-*.jsonl.gz")):
        for row in jsonl(path):
            if row["id"] not in operation_ids:
                continue
            if row["id"] in operations:
                raise RuntimeError(f"duplicate operation {row['id']}")
            operations[row["id"]] = row
            operation_shards.add(path)

    occurrences: dict[str, dict[str, Any]] = {}
    occurrence_shards: set[Path] = set()
    for path in sorted((corpus / "clusters").glob("input-occurrences-*.jsonl.gz")):
        for row in jsonl(path):
            if row["id"] not in occurrence_ids:
                continue
            if row["id"] in occurrences:
                raise RuntimeError(f"duplicate occurrence {row['id']}")
            occurrences[row["id"]] = row
            occurrence_shards.add(path)

    if set(operations) != operation_ids:
        raise RuntimeError("canonical operation frame is incomplete")
    if set(occurrences) != occurrence_ids:
        raise RuntimeError("authoritative occurrence frame is incomplete")
    if len(operation_ids) != 14 or len(occurrence_ids) != 14:
        raise RuntimeError("frozen 14-operation/14-occurrence count changed")
    if {row["module"] for row in operations.values()} != {
        "sage.rings.puiseux_series_ring"
    }:
        raise RuntimeError("unexpected module in operation frame")
    if {row["owner"] for row in operations.values()} != {"PuiseuxSeriesRing"}:
        raise RuntimeError("unexpected owner in operation frame")
    for operation in operations.values():
        if len(operation["occurrenceIds"]) != 1:
            raise RuntimeError(
                f"operation does not have one occurrence: {operation['id']}"
            )
        occurrence = occurrences[operation["occurrenceIds"][0]]
        if occurrence["name"] != operation["publicName"]:
            raise RuntimeError(f"operation/occurrence name mismatch: {operation['id']}")

    workflow_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    trace_path = m2 / "generated/traces/workflow-results.jsonl.gz"
    assessment_path = m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    workflow = only(
        jsonl(workflow_path), lambda row: row["clusterId"] == CLUSTER_ID, "workflow"
    )
    trace = only(jsonl(trace_path), lambda row: row["clusterId"] == CLUSTER_ID, "trace")
    initial = only(
        jsonl(assessment_path),
        lambda row: row["clusterId"] == CLUSTER_ID,
        "initial assessment",
    )
    if set(workflow["selectedOperationIds"]) != operation_ids:
        raise RuntimeError("workflow operation frame differs from reviewed cluster")
    if trace["workflowId"] != workflow["workflowId"]:
        raise RuntimeError("trace/workflow identity mismatch")
    if initial["workflowId"] != workflow["workflowId"]:
        raise RuntimeError("assessment/workflow identity mismatch")
    if workflow["historicalProvidersInCluster"] or workflow["nearbyStaticClueIds"]:
        raise RuntimeError("provider clue frame is no longer empty")

    source_hashes = {
        row["provenance"]["definitionSha256"]
        for row in occurrences.values()
        if row["provenance"]["definitionSha256"] is not None
    }
    if source_hashes != {
        "b559fddf66081ca88baf51730c1911758c4178bc179be9a7210bcf7981aedcee"
    }:
        raise RuntimeError("pinned source hash changed")

    # Receipts are repository paths, not host filesystem spellings.  Keep the
    # generated authority byte-identical on POSIX and Windows runners.
    relative = lambda path: path.relative_to(repo_root).as_posix()
    inputs = [
        selection_path,
        reviewed_shard,
        *sorted(operation_shards),
        *sorted(occurrence_shards),
        workflow_path,
        trace_path,
        assessment_path,
    ]
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-scope",
        "clusterId": CLUSTER_ID,
        "portfolioId": reviewed["portfolioId"],
        "title": reviewed["title"],
        "counts": {
            "operations": len(operation_ids),
            "occurrences": len(occurrence_ids),
            "historicalProviderClues": 0,
            "focusedProviderClues": 0,
        },
        "selection": selected,
        "reviewedCluster": reviewed,
        "operations": [operations[key] for key in sorted(operations)],
        "occurrences": [occurrences[key] for key in sorted(occurrences)],
        "sourceFiles": [
            {
                "path": "src/sage/rings/puiseux_series_ring.py",
                "sha256": next(iter(source_hashes)),
            },
            {
                "path": "src/sage/rings/puiseux_series_ring_element.pyx",
                "sha256": "8be2de5aa239f5f72a56045ef31abd9429da9c7cadf6d43170f6756c7bbde12b",
                "role": "transitive-element-representation-prerequisite",
            },
        ],
        "providerClueResolutions": [],
        "representativeWorkflow": {
            "workflowId": workflow["workflowId"],
            "coverageKind": workflow["coverageKind"],
            "selectedOperationIds": workflow["selectedOperationIds"],
            "source": workflow["source"],
            "traceStatus": trace["status"],
            "statementResults": len(trace["statementResults"]),
            "exactHashMatches": sum(
                row["exactOutputHashMatch"] is True for row in trace["statementResults"]
            ),
            "pythonBoundaryCalls": trace["pythonBoundaryCallCount"],
            "nativeCallsByProvider": initial["nativeCallsByProvider"],
            "initialRecommendation": initial["recommendedNextDisposition"],
        },
        "inputReceipts": [
            {
                "path": relative(path),
                "bytes": path.stat().st_size,
                "sha256": digest(path),
            }
            for path in sorted(set(inputs))
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = Path(__file__).resolve().parent / "scope.json"
    data = canonical(generate(args.repo_root.resolve())) + b"\n"
    if args.check:
        if not output.exists() or output.read_bytes() != data:
            raise SystemExit("scope.json is stale")
        return
    output.write_bytes(data)


if __name__ == "__main__":
    main()
