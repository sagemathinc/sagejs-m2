#!/usr/bin/env python3
"""Bind the raw bounded run receipt to all frozen M2 evidence inputs."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path


DIRECTORY = Path(__file__).resolve().parent
REPO_ROOT = DIRECTORY.parents[4]
MEASUREMENT = DIRECTORY / "measurement.json"
INPUTS = {
    "pilotSelection": "docs/sage-compatibility/m2/pilot-selection.json",
    "workflowCatalog": "docs/sage-compatibility/m2/generated/workflows/pilot-workflows.jsonl.gz",
    "workflowResults": "docs/sage-compatibility/m2/generated/traces/workflow-results.jsonl.gz",
    "staticHistoricalClues": "docs/sage-compatibility/m2/generated/workflows/pilot-static-historical-clues.jsonl.gz",
    "clueDispositions": "docs/sage-compatibility/m2/generated/assessments/pilot-clue-dispositions.jsonl.gz",
    "nativeProviderCalls": "docs/sage-compatibility/m2/generated/traces/native-provider-calls.jsonl.gz",
}


def canonical(value) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def receipt(path: Path) -> dict:
    data = path.read_bytes()
    return {
        "path": path.relative_to(REPO_ROOT).as_posix(),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def rows(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        value = (
            json.load(stream)
            if path.suffix != ".gz"
            else [json.loads(line) for line in stream]
        )
    return value if isinstance(value, list) else [value]


def selected_rows(
    name: str, values: list[dict], cluster_id: str, workflow_id: str
) -> list[dict]:
    if name == "pilotSelection":
        return [row for row in values[0]["clusters"] if row["clusterId"] == cluster_id]
    if name == "workflowCatalog":
        return [row for row in values if row["clusterId"] == cluster_id]
    if name in {"workflowResults", "nativeProviderCalls"}:
        return [row for row in values if row["workflowId"] == workflow_id]
    if name == "staticHistoricalClues":
        return [row for row in values if cluster_id in row["clusterIds"]]
    if name == "clueDispositions":
        return [row for row in values if cluster_id in row["pilotClusterIds"]]
    raise AssertionError(name)


def derive(value: dict) -> dict:
    cluster_id = value["clusterFrame"]["clusterId"]
    workflow_id = value["originalTrace"]["workflowId"]
    evidence = {}
    for name, relative in INPUTS.items():
        path = REPO_ROOT / relative
        selected = selected_rows(name, rows(path), cluster_id, workflow_id)
        row_data = canonical(selected)
        evidence[name] = {
            **receipt(path),
            "selectedRows": len(selected),
            "selectedRowsSha256": hashlib.sha256(row_data).hexdigest(),
        }
    if evidence["pilotSelection"]["selectedRows"] != 1:
        raise RuntimeError("pilot selection must bind exactly one cluster row")
    if (
        evidence["workflowCatalog"]["selectedRows"] != 1
        or evidence["workflowResults"]["selectedRows"] != 1
    ):
        raise RuntimeError("workflow evidence must bind exactly one row")
    for name in ("staticHistoricalClues", "clueDispositions", "nativeProviderCalls"):
        if evidence[name]["selectedRows"] != 0:
            raise RuntimeError(
                f"unexpected selected historical-provider evidence in {name}"
            )
    count_only = []
    prefiltered = []
    for run in value["runs"]:
        completes = [
            event for event in run["events"] if event["kind"] == "probe-complete"
        ]
        if run["mode"] == "count-only":
            if len(completes) != 1 or "providerCalls" not in completes[0]["profile"]:
                raise RuntimeError(
                    "count-only run does not explicitly report providerCalls"
                )
            count_only.append(completes[0]["profile"]["providerCalls"])
        if run["mode"] == "prefiltered":
            if len(completes) != 1:
                raise RuntimeError("prefiltered control is incomplete")
            prefiltered.append(
                sum(row["count"] for row in completes[0]["profile"]["providerRecords"])
            )
    value["evidenceReceipts"] = evidence
    value["providerObservation"] = {
        "countOnlyProviderCallsByRun": count_only,
        "prefilteredProviderCallsByRun": prefiltered,
        "nativeProviderArtifactRowsForWorkflow": evidence["nativeProviderCalls"][
            "selectedRows"
        ],
        "staticClueRowsForCluster": evidence["staticHistoricalClues"]["selectedRows"],
        "dispositionRowsForCluster": evidence["clueDispositions"]["selectedRows"],
        "conclusion": "zero provider calls and zero historical-provider clues in every complete selected observation",
    }
    value["collectorProvenance"] = {
        "collector": receipt(DIRECTORY / "collect_measurement.py"),
        "replayProbe": receipt(DIRECTORY / "probe.py"),
        "derivation": "timing runs are immutable raw observations; this collector deterministically binds frozen inputs and derives zero-provider counts",
    }
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    before = MEASUREMENT.read_bytes()
    expected = canonical(derive(json.loads(before)))
    if args.check:
        if before != expected:
            raise SystemExit("measurement.json is stale; run collect_measurement.py")
    else:
        MEASUREMENT.write_bytes(expected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
