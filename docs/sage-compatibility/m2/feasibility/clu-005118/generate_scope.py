#!/usr/bin/env python3
"""Generate the exact frozen M1/M2 scope for selected PQ-tree cluster clu-005118."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER = "clu-005118"


def load(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def rows(paths: Iterable[Path]):
    for path in sorted(paths):
        yield from load(path)


def one(values, label: str):
    values = list(values)
    if len(values) != 1:
        raise ValueError(f"expected one {label}, found {len(values)}")
    return values[0]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {"path": path.relative_to(root).as_posix(), "bytes": len(data), "sha256": sha256(data)}


def build(root: Path) -> dict[str, Any]:
    m2 = root / "docs/sage-compatibility/m2"
    clusters = root / "docs/sage-compatibility/generated/sage-10.9/clusters"
    paths = {
        "selection": m2 / "pilot-selection.json",
        "workflow": m2 / "generated/workflows/pilot-workflows.jsonl.gz",
        "trace": m2 / "generated/traces/workflow-results.jsonl.gz",
        "assessment": m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz",
        "clues": m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz",
        "calls": m2 / "generated/traces/native-provider-calls.jsonl.gz",
        "callsites": m2 / "generated/assessments/pilot-native-callsites.jsonl.gz",
        "manifest": clusters / "manifest.json",
    }
    selection_json = json.loads(paths["selection"].read_text())
    selection = one((x for x in selection_json["clusters"] if x["clusterId"] == CLUSTER), "selection")
    workflow = one((x for x in load(paths["workflow"]) if x["clusterId"] == CLUSTER), "workflow")
    trace = one((x for x in load(paths["trace"]) if x["clusterId"] == CLUSTER), "trace")
    assessment = one((x for x in load(paths["assessment"]) if x["clusterId"] == CLUSTER), "assessment")
    operation_ids = set(workflow["selectedOperationIds"])
    operations = sorted((x for x in rows(clusters.glob("canonical-operations-*.jsonl.gz")) if x["id"] in operation_ids), key=lambda x: x["id"])
    occurrence_ids = {occ for operation in operations for occ in operation["occurrenceIds"]}
    occurrences = sorted((x for x in rows(clusters.glob("input-occurrences-*.jsonl.gz")) if x["id"] in occurrence_ids), key=lambda x: x["id"])
    assignments = sorted((x for x in rows(clusters.glob("reviewed-assignments-*.jsonl.gz")) if x.get("occurrenceId") in occurrence_ids), key=lambda x: x["occurrenceId"])
    workflow_id = workflow["workflowId"]
    clues = sorted((x for x in load(paths["clues"]) if CLUSTER in x["clusterIds"]), key=lambda x: x["clueId"])
    calls = sorted((x for x in load(paths["calls"]) if x.get("workflowId") == workflow_id), key=lambda x: (x["tracePhase"], x["providerId"], x["nativeFunction"], x["callerReturnOffset"]))
    callsites = sorted((x for x in load(paths["callsites"]) if x.get("workflowId") == workflow_id), key=lambda x: x["callsiteId"])
    bindings = []
    occurrences_by_id = {x["id"]: x for x in occurrences}
    assignments_by_id = {x["occurrenceId"]: x for x in assignments}
    for operation in operations:
        bindings.append({"operation": operation, "occurrences": [occurrences_by_id[x] for x in operation["occurrenceIds"]], "assignments": [assignments_by_id[x] for x in operation["occurrenceIds"]]})
    workflow_calls = [x for x in calls if x["tracePhase"] == "workflow"]
    initialization_calls = [x for x in calls if x["tracePhase"] == "initialization"]
    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-selected-pq-tree-scope",
        "clusterId": CLUSTER,
        "selection": selection,
        "operationBindings": bindings,
        "workflow": workflow,
        "initialTraceResult": trace,
        "initialAssessment": assessment,
        "staticHistoricalClues": clues,
        "nativeProviderCalls": calls,
        "nativeProviderCallsites": callsites,
        "inputReceipts": [receipt(root, path) for path in paths.values()],
        "gates": {
            "exactClusterBound": selection["clusterId"] == CLUSTER,
            "allOperationsBound": len(bindings) == len(operation_ids) == selection["operationCount"] == 15 and {x["operation"]["id"] for x in bindings} == operation_ids,
            "allOccurrencesBound": len(occurrences) == len(assignments) == len(occurrence_ids) == selection["occurrenceCount"] == 15,
            "allAssignmentsBound": all(x["primaryClusterId"] == CLUSTER for x in assignments),
            "allPublicSymbols": all(x["operation"]["kind"] == "public-symbol" and len(x["occurrences"]) == 1 for x in bindings),
            "sourceModuleExact": {x["operation"]["module"] for x in bindings} == {"sage.graphs.pq_trees"},
            "noStaticProviderClues": not clues and selection["historicalProviderClues"] == {} and selection["focusedProviderClues"] == {},
            "zeroWorkflowProviderCalls": not workflow_calls,
            "initializationCallsSeparated": len(calls) == len(callsites) == 13 and sum(x["count"] for x in initialization_calls) == 15,
            "neighborWorkflowPreserved": workflow["coverageKind"] == "selected-module-neighbor",
            "tracePassed": trace["status"] == "passed" and all(x["status"] == "passed" for x in trace["statementResults"]),
            "candidatePending": assessment["finalDisposition"] == "pending" and assessment["recommendedNextDisposition"] == "implementation-candidate",
        },
    }
    if not all(output["gates"].values()):
        raise ValueError(output["gates"])
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[5])
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("scope.json"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = (json.dumps(build(args.repo_root.resolve()), indent=2) + "\n").encode()
    if args.check:
        if not args.output.is_file() or args.output.read_bytes() != data:
            raise SystemExit(f"stale scope: {args.output}")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(data)
    print(json.dumps({"bytes": len(data), "sha256": sha256(data)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
