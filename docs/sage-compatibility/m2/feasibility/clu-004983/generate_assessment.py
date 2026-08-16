#!/usr/bin/env python3
"""Generate and validate the closed modular-forms feasibility assessment."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]
INPUTS = [
    "scope.json",
    "sage-10.9-oracle.json",
    "benchmark-sage-10.9.json",
    "provider-measurement.json",
    "prerequisite-audit.json",
]
REVIEWED_FILES = [
    "README.md",
    "assessment.source.json",
    "audit_prerequisites.py",
    "benchmark-sage-10.9.json",
    "benchmark_sage_10_9.py",
    "build_provider_interposer.py",
    "capture_sage_10_9.py",
    "generate_assessment.py",
    "generate_scope.py",
    "measure_providers.py",
    "prerequisite-audit.json",
    "provider-measurement.json",
    "sage-10.9-oracle.json",
    "scope.json",
    "test_feasibility.py",
]
LIMITATIONS = {
    "maxima-unmeasured",
    "focused-provider-representatives-not-exhaustive",
    "implementation-platform-receipts-pending",
}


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
        value = row["personDays"][bound] + max(
            (visit(dependency) for dependency in row["dependsOn"]), default=0
        )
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
        schema = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
            "items": False,
        }
        if value:
            schema["prefixItems"] = [scalar_schema(item) for item in value]
        return schema
    if isinstance(value, dict):
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(value),
            "properties": {key: scalar_schema(item) for key, item in value.items()},
        }
    raise TypeError(type(value))


def generate() -> tuple[dict[str, Any], dict[str, Any]]:
    source = json.loads((HERE / "assessment.source.json").read_text())
    scope = json.loads((HERE / "scope.json").read_text())
    oracle = json.loads((HERE / "sage-10.9-oracle.json").read_text())
    benchmark = json.loads((HERE / "benchmark-sage-10.9.json").read_text())
    provider = json.loads((HERE / "provider-measurement.json").read_text())
    prerequisites = json.loads((HERE / "prerequisite-audit.json").read_text())
    review = json.loads((HERE / "review-receipt.json").read_text())

    if scope["counts"] != {
        "operations": 29,
        "occurrences": 29,
        "assignments": 29,
        "historicalProviderClues": 14,
        "sourceProviderClues": 27,
    } or not all(scope["gates"].values()):
        raise RuntimeError("exact scope drifted")
    historical_ids = {
        row["clueId"] for row in scope["providerAuthority"]["historicalClues"]
    }
    source_pari_ids = {
        row["clueId"]
        for row in scope["providerAuthority"]["sourceClues"]
        if row["provider"]["id"] == "pari"
    }
    source_other = [
        row
        for row in scope["providerAuthority"]["sourceClues"]
        if row["provider"]["id"] != "pari"
    ]
    if (
        historical_ids != source_pari_ids
        or len(historical_ids) != 14
        or len(source_other) != 13
        or scope["initialWorkflowTrace"]["selectedProviderCalls"] != {"pari": 2}
    ):
        raise RuntimeError("provider clue or initial trace frame drifted")

    operation_ids = {row["id"] for row in scope["operations"]}
    assigned = [item for row in source["packages"] for item in row["operationIds"]]
    if (
        len(source["packages"]) != 6
        or len(assigned) != len(set(assigned))
        or set(assigned) != operation_ids
    ):
        raise RuntimeError("package operation partition is not exact")
    occurrence_ids = {
        occurrence
        for package in source["packages"]
        for operation in package["operationIds"]
        for occurrence in next(
            row for row in scope["operations"] if row["id"] == operation
        )["occurrenceIds"]
    }
    if len(occurrence_ids) != 29:
        raise RuntimeError("package occurrence coverage is not exact")
    totals = {
        bound: sum(row["personDays"][bound] for row in source["packages"])
        for bound in ("minimum", "maximum")
    }
    paths = {
        bound: critical(source["packages"], bound) for bound in ("minimum", "maximum")
    }
    if (
        totals != source["estimate"]["totalPersonDays"]
        or paths != source["estimate"]["criticalPathPersonDays"]
    ):
        raise RuntimeError("estimate arithmetic drifted")

    if (
        len(oracle["cases"]) != 29
        or {row["operationId"] for row in oracle["cases"]} != operation_ids
        or len(oracle["invariants"]) != 9
        or not all(oracle["invariants"].values())
        or not all(
            row["directInvocation"]
            and row["signature"]
            and row["observed"]["status"] == "returned"
            for row in oracle["cases"]
        )
    ):
        raise RuntimeError("Sage oracle evidence is incomplete")
    if (
        len(benchmark["ladders"]) != 16
        or benchmark["policy"]["maximumPrecision"] != 2048
        or benchmark["policy"]["maximumThetaBound"] != 5000
        or benchmark["policy"]["maximumLevel"] != 20
        or max(row["peakRssKilobytes"] for row in benchmark["ladders"]) != 231768
    ):
        raise RuntimeError("bounded resource evidence drifted")
    if (
        prerequisites["summary"]["available"] != 8
        or prerequisites["summary"]["missing"] != 10
        or prerequisites["summary"]["completeSelectedSurfaceImplementableInClaim"]
    ):
        raise RuntimeError("prerequisite decision drifted")
    if (
        provider["status"] != "passed"
        or provider["collector"]["coveredProviders"]
        != ["flint", "gap", "gmp", "pari", "singular"]
        or provider["collector"]["uncoveredProviders"] != ["maxima"]
        or provider["traceToken"] != "modform-004983"
        or provider["observedTraceTokens"] != ["initialization", "modform-004983"]
        or provider["selectedProviderCalls"]
        != {"flint": 17725, "gmp": 68350, "pari": 3751, "singular": 3}
        or provider["initializationProviderCalls"]
        != {"flint": 1633, "gmp": 20419, "pari": 11, "singular": 4}
    ):
        raise RuntimeError("provider qualification drifted")
    provider_inputs = {
        "runnerSha256": HERE / "measure_providers.py",
        "probeSha256": HERE / "capture_sage_10_9.py",
        "scopeSha256": HERE / "scope.json",
        "extendedInterposerBuilderSha256": HERE / "build_provider_interposer.py",
        "sharedInterposerBuilderSha256": REPOSITORY
        / "docs/sage-compatibility/m2/build-provider-interposer.py",
    }
    for key, path in provider_inputs.items():
        if provider["inputs"].get(key) != sha256(path):
            raise RuntimeError(f"provider input receipt drifted: {key}")
    if (
        provider["oracleSha256"] != sha256(HERE / "sage-10.9-oracle.json")
        or provider["oracleCaseDigest"] != oracle["caseDigest"]
    ):
        raise RuntimeError("provider oracle receipt drifted")

    if review["currentDecision"] == "accepted":
        if (
            review["reviewedCommit"] is None
            or review["reviewer"] is None
            or review["findings"]
        ):
            raise RuntimeError("accepted review is incomplete")
        accepted = {
            row["id"]
            for row in review["acceptedLimitations"]
            if row["status"] == "accepted-qualified-limitation"
        }
        if accepted != LIMITATIONS:
            raise RuntimeError("accepted limitation set drifted")
        if set(review["reviewedFileSha256"]) != set(REVIEWED_FILES):
            raise RuntimeError("reviewed file set drifted")
        for name, digest in review["reviewedFileSha256"].items():
            if sha256(HERE / name) != digest:
                raise RuntimeError(f"reviewed file drifted: {name}")
    elif review["currentDecision"] != "pending":
        raise RuntimeError("review must be pending or accepted")

    assessment = {
        **source,
        "scope": {
            "operations": 29,
            "occurrences": 29,
            "assignments": 29,
            "operationIds": sorted(operation_ids),
            "occurrenceCoverage": len(occurrence_ids),
        },
        "evidence": {name: {"sha256": sha256(HERE / name)} for name in INPUTS},
        "review": review,
        "gates": {
            "exactScope": True,
            "providerClueFramesQualified": True,
            "packagePartitionClosed": True,
            "packageDagClosedAcyclic": True,
            "estimateArithmetic": True,
            "oracleComplete": True,
            "benchmarkBounded": True,
            "providerQualified": True,
            "prerequisiteAuditClosed": True,
            "fourPlatformPlanPresent": set(source["platformPlan"])
            == {
                "linux-x64",
                "linux-arm64",
                "windows-x64-native",
                "macos-arm64",
            },
            "independentReviewAccepted": review["currentDecision"] == "accepted",
        },
    }
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://sagejs.org/schemas/m2/clu-004983-assessment.schema.json",
        **scalar_schema(assessment),
    }
    return assessment, schema


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment, schema = generate()
    outputs = {
        HERE / "assessment.json": json.dumps(assessment, indent=2, sort_keys=True)
        + "\n",
        HERE / "assessment.schema.json": json.dumps(schema, indent=2, sort_keys=True)
        + "\n",
    }
    for path, encoded in outputs.items():
        if args.check:
            if not path.is_file() or path.read_text() != encoded:
                raise SystemExit(f"stale generated artifact: {path}")
        else:
            path.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
