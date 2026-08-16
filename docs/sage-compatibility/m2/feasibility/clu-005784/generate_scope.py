#!/usr/bin/env python3
"""Generate the exact frozen M2 evidence scope for ``clu-005784``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-005784"
OPERATION_ID = "op-b9ead101f8e093a92f2e47c2"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


def receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
    }


def build(root: Path) -> dict[str, Any]:
    m2 = root / "docs/sage-compatibility/m2"
    clusters = root / "docs/sage-compatibility/generated/sage-10.9/clusters"
    paths = {
        "selection": m2 / "pilot-selection.json",
        "workflow": m2 / "generated/workflows/pilot-workflows.jsonl.gz",
        "clues": m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz",
        "dispositions": m2 / "generated/assessments/pilot-clue-dispositions.jsonl.gz",
        "assessment": m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz",
        "callsites": m2 / "generated/assessments/pilot-native-callsites.jsonl.gz",
        "calls": m2 / "generated/traces/native-provider-calls.jsonl.gz",
        "trace": m2 / "generated/traces/workflow-results.jsonl.gz",
        "manifest": clusters / "manifest.json",
    }
    selection = json.loads(paths["selection"].read_text(encoding="utf-8"))
    cluster = one(
        (x for x in selection["clusters"] if x["clusterId"] == CLUSTER_ID),
        "selection",
    )
    workflow = one(
        (x for x in load(paths["workflow"]) if x["clusterId"] == CLUSTER_ID),
        "workflow",
    )
    trace = one(
        (x for x in load(paths["trace"]) if x["clusterId"] == CLUSTER_ID),
        "trace",
    )
    assessment = one(
        (x for x in load(paths["assessment"]) if x["clusterId"] == CLUSTER_ID),
        "initial assessment",
    )
    operation = one(
        (x for x in rows(clusters.glob("canonical-operations-*.jsonl.gz")) if x["id"] == OPERATION_ID),
        "canonical operation",
    )
    occurrence_ids = set(operation["occurrenceIds"])
    occurrences = sorted(
        (x for x in rows(clusters.glob("input-occurrences-*.jsonl.gz")) if x["id"] in occurrence_ids),
        key=lambda x: x["id"],
    )
    assignments = sorted(
        (x for x in rows(clusters.glob("reviewed-assignments-*.jsonl.gz")) if x.get("occurrenceId") in occurrence_ids),
        key=lambda x: x["occurrenceId"],
    )
    clues = sorted(
        (x for x in load(paths["clues"]) if CLUSTER_ID in x["clusterIds"]),
        key=lambda x: x["clueId"],
    )
    clue_ids = {x["clueId"] for x in clues}
    dispositions = sorted(
        (x for x in load(paths["dispositions"]) if x["clueId"] in clue_ids),
        key=lambda x: x["clueId"],
    )
    workflow_id = workflow["workflowId"]
    native_callsites = sorted(
        (
            x
            for x in load(paths["callsites"])
            if x.get("workflowId") == workflow_id and x.get("providerId") == "pari"
        ),
        key=lambda x: (x.get("tracePhase", ""), x.get("nativeFunction", ""), x.get("callsiteId", "")),
    )
    native_calls = sorted(
        (
            x
            for x in load(paths["calls"])
            if x.get("workflowId") == workflow_id and x.get("providerId") == "pari"
        ),
        key=lambda x: (x.get("tracePhase", ""), x.get("nativeFunction", ""), x.get("callerReturnOffset", "")),
    )
    expected_occurrences = {
        "7a0cb27f7564a01f9fef398d36676defee303747835025f3971380c078b07a52",
        "be74256ead7a8fdcfcf86855105b78e812969fa551a77f59153fe78d95f2b93c",
        "c6304f44cab9efa332cb85ab50eb378f8d97b6438cf2fde2b23e22a683fe48a8",
        "c7c5900bde5fb69ca4cf4eabf6fb852194388731b2d4ffb3469a7fffaa87b58f",
    }
    call_total = sum(x["count"] for x in native_calls if x["tracePhase"] == "workflow")
    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-provider-replacement-scope",
        "clusterId": CLUSTER_ID,
        "selection": cluster,
        "operationBinding": {"operation": operation, "occurrences": occurrences, "assignments": assignments},
        "workflow": workflow,
        "initialTraceResult": trace,
        "initialAssessment": assessment,
        "staticHistoricalClues": clues,
        "staticClueDispositions": dispositions,
        "dynamicPariCallsites": native_callsites,
        "dynamicPariCalls": native_calls,
        "inputReceipts": [receipt(root, path) for path in paths.values()],
        "gates": {
            "exactClusterBound": cluster["clusterId"] == CLUSTER_ID,
            "exactOperationBound": operation["id"] == OPERATION_ID and cluster["operationCount"] == 1,
            "allOccurrencesBound": set(operation["occurrenceIds"]) == expected_occurrences == {x["id"] for x in occurrences} and len(assignments) == 4,
            "allAssignmentsBound": all(x["primaryClusterId"] == CLUSTER_ID for x in assignments),
            "allStaticCluesBound": len(clues) == len(dispositions) == cluster["historicalProviderClues"]["pari"] == 41 and clue_ids == {x["clueId"] for x in dispositions},
            "allDynamicPariRowsBound": len(native_callsites) == len(native_calls) == 24,
            "workflowPariCallCountBound": call_total == 66,
            "passedTracePreserved": trace["status"] == "passed",
            "pendingAssessmentPreserved": assessment["finalDisposition"] == "pending",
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
    encoded = (json.dumps(build(args.repo_root.resolve()), indent=2, ensure_ascii=False) + "\n").encode()
    if args.check:
        if not args.output.is_file() or args.output.read_bytes() != encoded:
            raise SystemExit(f"stale scope: {args.output}")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(encoded)
    print(json.dumps({"bytes": len(encoded), "sha256": sha256(encoded)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
