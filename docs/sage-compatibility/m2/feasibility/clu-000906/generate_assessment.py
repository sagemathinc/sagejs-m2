#!/usr/bin/env python3
"""Generate and validate the closed lazy-species feasibility assessment."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
INPUTS = ["scope.json", "sage-10.9-oracle.json", "benchmark-sage-10.9.json", "provider-measurement.json", "prerequisite-audit.json"]
REVIEWED_FILES = ["assessment.source.json", "audit_prerequisites.py", "benchmark-sage-10.9.json", "benchmark_sage_10_9.py", "capture_sage_10_9.py", "generate_assessment.py", "generate_scope.py", "measure_providers.py", "prerequisite-audit.json", "provider-measurement.json", "sage-10.9-oracle.json", "scope.json", "test_feasibility.py"]
LIMITATIONS = {"maxima-unmeasured", "focused-provider-representatives-not-exhaustive", "implementation-platform-receipts-pending"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def critical(packages: list[dict[str, Any]], bound: str) -> int:
    by_id = {row["id"]: row for row in packages}
    memo: dict[str, int] = {}
    visiting: set[str] = set()
    def visit(identifier: str) -> int:
        if identifier in memo:
            return memo[identifier]
        if identifier in visiting or identifier not in by_id:
            raise RuntimeError("package DAG is cyclic or open")
        visiting.add(identifier)
        row = by_id[identifier]
        value = row["personDays"][bound] + max((visit(dep) for dep in row["dependsOn"]), default=0)
        visiting.remove(identifier)
        memo[identifier] = value
        return value
    return max(visit(identifier) for identifier in by_id)


def scalar_schema(value: Any) -> dict[str, Any]:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"const": value}
    if isinstance(value, (str, int, float)):
        return {"const": value}
    if isinstance(value, list):
        return {"type": "array", "minItems": len(value), "maxItems": len(value), "prefixItems": [scalar_schema(item) for item in value], "items": False}
    if isinstance(value, dict):
        return {"type": "object", "additionalProperties": False, "required": list(value), "properties": {key: scalar_schema(item) for key, item in value.items()}}
    raise TypeError(type(value))


def generate() -> tuple[dict[str, Any], dict[str, Any]]:
    source = json.loads((HERE / "assessment.source.json").read_text())
    scope = json.loads((HERE / "scope.json").read_text())
    oracle = json.loads((HERE / "sage-10.9-oracle.json").read_text())
    benchmark = json.loads((HERE / "benchmark-sage-10.9.json").read_text())
    provider = json.loads((HERE / "provider-measurement.json").read_text())
    prerequisites = json.loads((HERE / "prerequisite-audit.json").read_text())
    review = json.loads((HERE / "review-receipt.json").read_text())
    operation_ids = {row["id"] for row in scope["operations"]}
    assigned = [item for row in source["packages"] for item in row["operationIds"]]
    if len(assigned) != len(set(assigned)) or set(assigned) != operation_ids:
        raise RuntimeError("package operation partition is not exact")
    occurrence_ids = {item for row in source["packages"] for op in row["operationIds"] for item in next(x for x in scope["operations"] if x["id"] == op)["occurrenceIds"]}
    if len(occurrence_ids) != 24:
        raise RuntimeError("package occurrence coverage is not exact")
    totals = {bound: sum(row["personDays"][bound] for row in source["packages"]) for bound in ("minimum", "maximum")}
    paths = {bound: critical(source["packages"], bound) for bound in ("minimum", "maximum")}
    if totals != source["estimate"]["totalPersonDays"] or paths != source["estimate"]["criticalPathPersonDays"]:
        raise RuntimeError("estimate arithmetic drifted")
    if len(oracle["cases"]) != 24 or len(oracle["invariants"]) != 9 or not all(oracle["invariants"].values()) or not all(row["directInvocation"] and row["signature"] for row in oracle["cases"]) or len(benchmark["ladders"]) != 16:
        raise RuntimeError("Sage evidence incomplete")
    if prerequisites["summary"]["missing"] != 12 or prerequisites["summary"]["completeSelectedSurfaceImplementableInClaim"]:
        raise RuntimeError("prerequisite decision drifted")
    if provider["status"] != "passed" or provider["collector"]["uncoveredProviders"] != ["maxima"] or provider["traceToken"] != "code-000906" or provider["traceToken"] not in provider["observedTraceTokens"] or "gap" not in provider["selectedProviderCalls"]:
        raise RuntimeError("provider qualification drifted")
    if review["currentDecision"] == "accepted":
        if review["reviewedCommit"] is None or review["findings"]:
            raise RuntimeError("accepted review is incomplete")
        accepted = {row["id"] for row in review["acceptedLimitations"] if row["status"] == "accepted-qualified-limitation"}
        if accepted != LIMITATIONS:
            raise RuntimeError("accepted limitation set drifted")
        if set(review["reviewedFileSha256"]) != set(REVIEWED_FILES):
            raise RuntimeError("reviewed file set drifted")
        for name, digest in review["reviewedFileSha256"].items():
            if sha256(HERE / name) != digest:
                raise RuntimeError(f"reviewed file drifted: {name}")
    elif review["currentDecision"] != "pending":
        raise RuntimeError("review must be pending or accepted")
    assessment = {**source, "scope": {"operations": 24, "occurrences": 24, "assignments": 24, "operationIds": sorted(operation_ids), "occurrenceCoverage": len(occurrence_ids)}, "evidence": {name: {"sha256": sha256(HERE / name)} for name in INPUTS}, "review": review, "gates": {"exactScope": True, "packagePartitionClosed": True, "packageDagClosedAcyclic": True, "estimateArithmetic": True, "oracleComplete": True, "benchmarkBounded": True, "providerQualified": True, "prerequisiteAuditClosed": True, "fourPlatformPlanPresent": set(source["platformPlan"]) == {"linux-x64", "linux-arm64", "windows-x64-native", "macos-arm64"}, "independentReviewAccepted": review["currentDecision"] == "accepted"}}
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "https://sagejs.org/schemas/m2/clu-000906-assessment.schema.json", **scalar_schema(assessment)}
    return assessment, schema


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment, schema = generate()
    outputs = {HERE / "assessment.json": json.dumps(assessment, indent=2, sort_keys=True) + "\n", HERE / "assessment.schema.json": json.dumps(schema, indent=2, sort_keys=True) + "\n"}
    for path, encoded in outputs.items():
        if args.check:
            if not path.is_file() or path.read_text() != encoded:
                raise SystemExit(f"stale generated artifact: {path}")
        else:
            path.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
