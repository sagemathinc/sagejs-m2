#!/usr/bin/env python3
"""Fail-closed validation for the frozen M2 dynamic trace artifacts."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


EXPECTED_ARTIFACTS = {
    "workflow-results.jsonl.gz",
    "native-provider-calls.jsonl.gz",
    "process-events.jsonl.gz",
    "raw-native-boundary.tsv.gz",
    "raw-strace.txt.gz",
    "native-symbol-frame.json.gz",
    "native-interposer-manifest.json.gz",
}
PROVIDERS = {"gap", "pari", "singular"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_jsonl(data: bytes) -> list[dict[str, Any]]:
    text = data.decode("utf-8")
    if text and not text.endswith("\n"):
        raise ValueError("JSONL artifact lacks its final newline")
    return [json.loads(line) for line in text.splitlines()]


def check_receipt(path: Path, expected: dict[str, Any]) -> bytes:
    compressed = path.read_bytes()
    if len(compressed) != expected["compressedBytes"]:
        raise ValueError(f"compressed byte mismatch for {path.name}")
    if sha256(compressed) != expected["compressedSha256"]:
        raise ValueError(f"compressed digest mismatch for {path.name}")
    decoded = gzip.decompress(compressed)
    if len(decoded) != expected["uncompressedBytes"]:
        raise ValueError(f"decoded byte mismatch for {path.name}")
    if sha256(decoded) != expected["uncompressedSha256"]:
        raise ValueError(f"decoded digest mismatch for {path.name}")
    return decoded


def validate(repo_root: Path, trace_directory: Path) -> dict[str, Any]:
    manifest_path = trace_directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schemaVersion") != 1:
        raise ValueError("unexpected dynamic trace schema version")
    if manifest.get("artifactKind") != "sagejs-m2-dynamic-sage-oracle-trace":
        raise ValueError("unexpected dynamic trace artifact kind")
    if manifest.get("traceContract") != "sagejs-m2-dynamic-trace-v1":
        raise ValueError("unexpected dynamic trace contract")
    if manifest["target"]["sageVersion"] != "10.9":
        raise ValueError("trace does not target Sage 10.9")
    if manifest["target"]["sageCommit"] != ("686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"):
        raise ValueError("trace does not target the frozen Sage commit")
    if not all(manifest["gates"].values()):
        raise ValueError("one or more dynamic trace gates are false")

    receipts = {row["name"]: row for row in manifest["artifacts"]}
    if set(receipts) != EXPECTED_ARTIFACTS:
        raise ValueError("dynamic trace artifact set is not exact")
    decoded = {
        name: check_receipt(trace_directory / name, receipt)
        for name, receipt in receipts.items()
    }
    for name, receipt in receipts.items():
        if "rows" in receipt:
            if len(load_jsonl(decoded[name])) != receipt["rows"]:
                raise ValueError(f"row count mismatch for {name}")

    for input_name in (
        "workflowManifest",
        "workflowArtifact",
        "runner",
        "worker",
        "interposerBuilder",
    ):
        input_receipt = manifest["inputs"][input_name]
        path = repo_root / input_receipt["path"]
        data = path.read_bytes()
        if (
            len(data) != input_receipt["bytes"]
            or sha256(data) != input_receipt["sha256"]
        ):
            raise ValueError(f"input receipt mismatch for {input_name}")
    interposer_receipt = manifest["inputs"]["interposerManifest"]
    interposer_data = decoded["native-interposer-manifest.json.gz"]
    if (
        len(interposer_data) != interposer_receipt["bytes"]
        or sha256(interposer_data) != interposer_receipt["sha256"]
    ):
        raise ValueError("preserved interposer manifest receipt mismatch")

    workflow_input = load_jsonl(
        gzip.decompress(
            (repo_root / manifest["inputs"]["workflowArtifact"]["path"]).read_bytes()
        )
    )
    workflow_rows = load_jsonl(decoded["workflow-results.jsonl.gz"])
    expected_ids = {row["workflowId"] for row in workflow_input}
    if (
        len(expected_ids) != 50
        or {row["workflowId"] for row in workflow_rows} != expected_ids
    ):
        raise ValueError("trace results do not cover the exact workflow frame")
    if len(workflow_rows) != len({row["workflowId"] for row in workflow_rows}):
        raise ValueError("duplicate dynamic workflow result")
    allowed_status = {"passed", "failed", "hard-timeout"}
    if any(row["status"] not in allowed_status for row in workflow_rows):
        raise ValueError("unknown dynamic workflow status")
    status_counts = Counter(row["status"] for row in workflow_rows)
    if dict(sorted(status_counts.items())) != manifest["counts"]["workflowStatus"]:
        raise ValueError("workflow status count mismatch")
    if (
        sum(row["pythonBoundaryCallCount"] for row in workflow_rows)
        != manifest["counts"]["pythonBoundaryCalls"]
    ):
        raise ValueError("Python boundary call count mismatch")
    statement_status: Counter[str] = Counter()
    output_comparison: Counter[str] = Counter()
    for workflow in workflow_rows:
        for statement in workflow["statementResults"]:
            statement_status[statement["status"]] += 1
            observed = statement["observedOutput"]
            if statement["observedException"] is not None:
                output_comparison["not-compared-exception"] += 1
            elif statement["exactOutputHashMatch"]:
                output_comparison["exact-hash-match"] += 1
            else:
                output_comparison["exact-hash-mismatch"] += 1
            if statement["observedException"] is None and statement[
                "exactOutputHashMatch"
            ] != (observed["sha256"] == statement["expectedOutputSha256"]):
                raise ValueError("statement output comparison is inconsistent")
    if dict(sorted(statement_status.items())) != manifest["counts"]["statementStatus"]:
        raise ValueError("statement status count mismatch")
    if (
        dict(sorted(output_comparison.items()))
        != manifest["counts"]["statementOutputComparison"]
    ):
        raise ValueError("statement output comparison count mismatch")
    expected_exit_codes = {
        "-9": status_counts["hard-timeout"],
        "0": status_counts["passed"],
        "2": status_counts["failed"],
    }
    if manifest["workerExitCodes"] != {
        key: value for key, value in expected_exit_codes.items() if value
    }:
        raise ValueError("worker exit-code/status reconciliation mismatch")

    native_rows = load_jsonl(decoded["native-provider-calls.jsonl.gz"])
    native_keys = {
        (
            row["traceToken"],
            row["symbolId"],
            row["callerObject"],
            row["callerReturnOffset"],
        )
        for row in native_rows
    }
    if len(native_keys) != len(native_rows):
        raise ValueError("duplicate native boundary aggregation key")
    workflow_by_id = {row["workflowId"]: row for row in workflow_rows}
    provider_counts: Counter[str] = Counter()
    initialization_counts: Counter[str] = Counter()
    for row in native_rows:
        if (
            row["workflowId"] not in workflow_by_id
            or row["providerId"] not in PROVIDERS
        ):
            raise ValueError("native row has an unknown workflow/provider")
        if row["count"] < 1 or str(repo_root) in row["callerObject"]:
            raise ValueError("native row has an invalid count or unnormalized caller")
        if row["tracePhase"] == "workflow":
            if not row["traceToken"].startswith("m2c"):
                raise ValueError("workflow native row has a non-workflow token")
            provider_counts[row["providerId"]] += row["count"]
        elif row["tracePhase"] == "initialization":
            if not row["traceToken"].startswith("m2i"):
                raise ValueError("initialization row has a non-initialization token")
            initialization_counts[row["providerId"]] += row["count"]
        else:
            raise ValueError("unknown native trace phase")
    if set(provider_counts) != PROVIDERS:
        raise ValueError("the workflow trace missed an interposed provider family")
    if (
        dict(sorted(provider_counts.items()))
        != manifest["counts"]["nativeFunctionCallsByProvider"]
    ):
        raise ValueError("workflow native provider count mismatch")
    if (
        dict(sorted(initialization_counts.items()))
        != manifest["counts"]["nativeInitializationCallsByProvider"]
    ):
        raise ValueError("initialization native provider count mismatch")
    if len(native_rows) != manifest["counts"]["nativeFunctionRecords"]:
        raise ValueError("native record count mismatch")

    process_rows = load_jsonl(decoded["process-events.jsonl.gz"])
    if {row["workflowId"] for row in process_rows} != expected_ids:
        raise ValueError("process evidence does not cover every workflow")
    if any(str(repo_root) in row["executable"] for row in process_rows):
        raise ValueError("process evidence contains an unnormalized persistent path")
    if len(process_rows) != manifest["counts"]["processExecEvents"]:
        raise ValueError("process event count mismatch")

    symbol_frame = json.loads(decoded["native-symbol-frame.json.gz"])
    if len(symbol_frame) != len({row["symbolId"] for row in symbol_frame}):
        raise ValueError("native symbol frame IDs are not unique")
    symbol_counts = Counter(row["providerId"] for row in symbol_frame)
    if (
        dict(sorted(symbol_counts.items()))
        != manifest["counts"]["nativeBoundarySymbolsByProvider"]
    ):
        raise ValueError("native symbol frame count mismatch")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[3]
    )
    parser.add_argument(
        "--trace-directory",
        type=Path,
        default=Path(__file__).resolve().parent / "generated/traces",
    )
    args = parser.parse_args()
    manifest = validate(args.repo_root.resolve(), args.trace_directory.resolve())
    print(json.dumps(manifest["counts"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
