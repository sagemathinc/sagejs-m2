#!/usr/bin/env python3
"""Generate the exact frozen M2 authority for ``clu-003774``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

CLUSTER_ID = "clu-003774"
MODULE = "sage.combinat.super_tableau"
SOURCE_PATH = "src/sage/combinat/super_tableau.py"
SOURCE_SHA256 = "c6753b14b708c81ac9fbedd8204829b136446b9ed78c4a9795405181cf1afddf"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
CORPUS = REPO / "docs/sage-compatibility/generated/sage-10.9"
M2 = REPO / "docs/sage-compatibility/m2"


def load(path: Path):
    return json.loads(path.read_text())


def rows(paths):
    for path in sorted(paths):
        with gzip.open(path, "rt") as stream:
            for line in stream:
                yield path, json.loads(line)


def one(values, label):
    values = list(values)
    if len(values) != 1:
        raise RuntimeError(f"expected one {label}, found {len(values)}")
    return values[0]


def digest(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def receipt(path: Path, selected):
    encoded = b"".join(json.dumps(x, sort_keys=True, separators=(",", ":")).encode() + b"\n" for x in selected)
    return {
        "path": path.relative_to(REPO).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": digest(path),
        "selectedRows": len(selected),
        "selectedRowsSha256": hashlib.sha256(encoded).hexdigest(),
    }


def build():
    cluster_root = CORPUS / "clusters"
    reviewed = one((x for _, x in rows(cluster_root.glob("reviewed-clusters-*.jsonl.gz")) if x["id"] == CLUSTER_ID), "cluster")
    op_ids, occ_ids = set(reviewed["operationIds"]), set(reviewed["occurrenceIds"])
    operations, op_paths = {}, set()
    for path, item in rows(cluster_root.glob("canonical-operations-*.jsonl.gz")):
        if item["id"] in op_ids:
            operations[item["id"]] = item
            op_paths.add(path)
    occurrences, occ_paths = {}, set()
    for path, item in rows(cluster_root.glob("input-occurrences-*.jsonl.gz")):
        if item["id"] in occ_ids:
            occurrences[item["id"]] = item
            occ_paths.add(path)
    if set(operations) != op_ids or set(occurrences) != occ_ids:
        raise RuntimeError("incomplete authority frame")
    union = {oid for op in operations.values() for oid in op["occurrenceIds"]}
    if union != occ_ids:
        raise RuntimeError("operation/occurrence union drift")

    candidates_path = CORPUS / "public-symbol-candidates.jsonl"
    candidate = one((json.loads(line) for line in candidates_path.read_text().splitlines() if json.loads(line).get("module") == MODULE), "source")
    if candidate["path"] != SOURCE_PATH or candidate["sourceSha256"] != SOURCE_SHA256:
        raise RuntimeError("source authority drift")
    if any(x["module"] != MODULE for x in operations.values()):
        raise RuntimeError("operation escaped module")
    if any(x["documentedByModule"] != MODULE for x in occurrences.values()):
        raise RuntimeError("occurrence escaped module")

    selection_path = M2 / "pilot-selection.json"
    selection = one((x for x in load(selection_path)["clusters"] if x["clusterId"] == CLUSTER_ID), "selection")
    workflow_path = M2 / "generated/workflows/pilot-workflows.jsonl.gz"
    workflow = one((x for _, x in rows([workflow_path]) if x["clusterId"] == CLUSTER_ID), "workflow")
    trace_path = M2 / "generated/traces/workflow-results.jsonl.gz"
    trace = one((x for _, x in rows([trace_path]) if x["clusterId"] == CLUSTER_ID), "trace")
    assessment_path = M2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    initial = one((x for _, x in rows([assessment_path]) if x["clusterId"] == CLUSTER_ID), "assessment")
    provider_path = M2 / "generated/traces/native-provider-calls.jsonl.gz"
    provider = [x for _, x in rows([provider_path]) if x["workflowId"] == workflow["workflowId"]]
    process_path = M2 / "generated/traces/process-events.jsonl.gz"
    processes = [x for _, x in rows([process_path]) if x["workflowId"] == workflow["workflowId"]]
    clue_path = M2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz"
    clues = [x for _, x in rows([clue_path]) if CLUSTER_ID in x["clusterIds"]]

    manifest = load(cluster_root / "manifest.json")
    manifest_rows = {x["name"]: x for x in manifest["artifacts"]}
    shards = []
    for path in sorted(op_paths | occ_paths):
        expected = manifest_rows[path.name]
        if digest(path) != expected["compressedSha256"]:
            raise RuntimeError("cluster shard drift")
        shards.append({"path": path.relative_to(CORPUS).as_posix(), **{k: expected[k] for k in ("rows", "compressedBytes", "compressedSha256", "uncompressedBytes", "uncompressedSha256")}})

    gates = {
        "allOperationsAccounted": len(operations) == selection["operationCount"] == 15,
        "allOccurrencesAccounted": len(occurrences) == selection["occurrenceCount"] == 15,
        "operationOccurrenceUnionExact": union == occ_ids,
        "singlePinnedSourceBound": candidate["sourceSha256"] == SOURCE_SHA256,
        "noHistoricalProviderClues": not clues and selection["historicalProviderClues"] == {},
        "pilotWorkflowPassed": trace["status"] == "passed",
        "pilotWorkflowExercisesSelectedNeighbor": workflow["coverageKind"] == "selected-module-neighbor",
        "pilotSelectedProviderCallsEmpty": not [x for x in provider if x.get("tracePhase") != "initialization"],
    }
    if not all(gates.values()):
        raise RuntimeError(f"scope gates failed: {gates}")
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-scope",
        "clusterId": CLUSTER_ID,
        "selection": selection,
        "reviewedCluster": reviewed,
        "sourceAuthority": candidate,
        "operations": [operations[k] for k in sorted(operations)],
        "occurrences": [occurrences[k] for k in sorted(occurrences)],
        "initialWorkflowTrace": {"workflow": workflow, "result": trace, "initialAssessment": initial, "providerCalls": provider, "processEvents": processes, "qualification": "The frozen neighbor workflow exercises one semistandard constructor and parent protocol; it does not cover the complete 15-operation surface."},
        "authorityReceipts": {
            "selection": receipt(selection_path, [selection]),
            "sourceCandidates": receipt(candidates_path, [candidate]),
            "workflow": receipt(workflow_path, [workflow]),
            "trace": receipt(trace_path, [trace]),
            "initialAssessment": receipt(assessment_path, [initial]),
            "providerCalls": receipt(provider_path, provider),
            "processEvents": receipt(process_path, processes),
            "clusterManifestSha256": digest(cluster_root / "manifest.json"),
            "clusterShards": shards,
            "reviewedClusterCanonicalSha256": canonical(reviewed),
        },
        "gates": gates,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=HERE / "scope.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != rendered:
            raise SystemExit(f"stale scope: {args.output}")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered)


if __name__ == "__main__":
    main()
