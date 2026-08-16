#!/usr/bin/env python3
"""Generate the closed bounded-feasibility assessment for clu-002264."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
REVIEWED_CANDIDATE_COMMIT = "de335a10d809bc4f2adc6a2ed895f9d3e4aad758"
REVIEWED_EVIDENCE_COMMIT = "36279ffb0ae11af4ab0c387e9afbe2a67ce5906a"
REQUIRED_ACCEPTED_LIMITATIONS = {
    "maxima-unmeasured",
    "initial-trace-import-only",
    "implementation-platform-receipts-pending",
}


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    return {"path": name, "bytes": path.stat().st_size, "sha256": sha256(path)}


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=REPO, text=True).strip()


def forecast(packages: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {row["id"]: row for row in packages}
    if len(by_id) != len(packages):
        raise ValueError("duplicate package id")
    missing = {
        dependency
        for row in packages
        for dependency in row["dependsOn"]
        if dependency not in by_id
    }
    if missing:
        raise ValueError(f"missing package dependencies: {sorted(missing)}")
    visiting: set[str] = set()
    memo: dict[str, tuple[float, float]] = {}

    def visit(package_id: str) -> tuple[float, float]:
        if package_id in memo:
            return memo[package_id]
        if package_id in visiting:
            raise ValueError("cyclic package graph")
        visiting.add(package_id)
        row = by_id[package_id]
        predecessors = [visit(dep) for dep in row["dependsOn"]]
        low, high = row["effortBandPersonDays"]
        value = (
            low + max((item[0] for item in predecessors), default=0),
            high + max((item[1] for item in predecessors), default=0),
        )
        visiting.remove(package_id)
        memo[package_id] = value
        return value

    paths = [visit(package_id) for package_id in by_id]
    return {
        "packageCount": len(packages),
        "dependencyIdsClosed": True,
        "acyclic": True,
        "totalPersonDays": {
            "low": sum(row["effortBandPersonDays"][0] for row in packages),
            "high": sum(row["effortBandPersonDays"][1] for row in packages),
        },
        "criticalPathPersonDays": {
            "low": max(item[0] for item in paths),
            "high": max(item[1] for item in paths),
        },
    }


def exact_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(value),
            "properties": {key: exact_schema(item) for key, item in value.items()},
        }
    if isinstance(value, list):
        answer: dict[str, Any] = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
            "items": False,
        }
        if value:
            answer["prefixItems"] = [exact_schema(item) for item in value]
        return answer
    return {"const": value}


def derive_gates(
    source: dict[str, Any],
    scope: dict[str, Any],
    oracle: dict[str, Any],
    benchmark: dict[str, Any],
    providers: dict[str, Any],
    prerequisites: dict[str, Any],
    review: dict[str, Any],
) -> dict[str, bool]:
    operation_ids = {row["id"] for row in scope["operations"]}
    occurrence_ids = {row["id"] for row in scope["occurrences"]}
    assigned_operations = [
        operation
        for package in source["workPackages"]
        for operation in package["operationIds"]
    ]
    assigned_occurrences = [
        occurrence
        for package in source["workPackages"]
        for occurrence in package["occurrenceIds"]
    ]
    provider_inputs = providers["inputs"]
    accepted_limitations = review.get("acceptedLimitations", [])
    return {
        "exactScope": scope["counts"]["operations"] == 15
        and scope["counts"]["occurrences"] == 19
        and all(scope["gates"].values()),
        "staticProviderFrameExhausted": scope["staticProviderFrame"]["disposition"]
        == "exact-empty-frame",
        "initialTraceQualified": scope["initialWorkflowTrace"]["result"]["status"]
        == "passed"
        and scope["initialWorkflowTrace"]["selectedProviderCalls"] == {},
        "focusedOracleComplete": oracle["sageVersion"] == "10.9"
        and oracle["source"]["sha256"] == scope["sourceAuthority"]["sourceSha256"]
        and all(oracle["cases"]["independentInvariants"].values()),
        "benchmarkLadderComplete": benchmark["policy"]["sizes"]
        == [100, 1000, 10000, 100000]
        and len(benchmark["rows"]) == 12
        and all(row["invariantPassed"] for row in benchmark["rows"]),
        "focusedProviderFrameQualified": providers["status"] == "passed"
        and providers["selectedProviderCalls"] == {}
        and providers["oracleCaseDigest"] == oracle["caseDigest"]
        and providers["oracleSourceSha256"] == oracle["source"]["sha256"]
        and providers["collector"]["coveredProviders"] == ["gap", "pari", "singular"]
        and providers["collector"]["uncoveredForbiddenProviders"] == ["maxima"]
        and provider_inputs["runnerSha256"] == sha256(HERE / "measure_providers.py")
        and provider_inputs["probeSha256"] == sha256(HERE / "capture_sage_10_9.py")
        and provider_inputs["interposerBuilderSha256"]
        == sha256(REPO / "docs/sage-compatibility/m2/build-provider-interposer.py"),
        "prerequisiteGapMeasured": prerequisites["decision"]["leafImplementationSound"]
        is False
        and prerequisites["sagejsSource"]["presentRequiredCanonicalPaths"] == 0
        and prerequisites["sagejsSource"]["indexedFreeGroupModuleRegistrations"] == 0,
        "packageDagClosed": forecast(source["workPackages"])["dependencyIdsClosed"]
        and forecast(source["workPackages"])["acyclic"],
        "operationPartitionExact": len(assigned_operations)
        == len(set(assigned_operations))
        and set(assigned_operations) == operation_ids,
        "occurrencePartitionExact": len(assigned_occurrences)
        == len(set(assigned_occurrences))
        and set(assigned_occurrences) == occurrence_ids,
        "portableFallbackPlanned": all(
            "ordinary python" in package["platformAndFallback"].lower()
            for package in source["workPackages"]
        ),
        "reviewedDispositionCandidate": review.get("currentDecision") == "accepted"
        and review.get("disposition") == "bounded-feasibility"
        and isinstance(review.get("reviewer"), str)
        and bool(review["reviewer"])
        and review.get("reviewedCommit") == REVIEWED_CANDIDATE_COMMIT
        and review.get("reviewedEvidenceCommit") == REVIEWED_EVIDENCE_COMMIT
        and {row.get("id") for row in accepted_limitations}
        == REQUIRED_ACCEPTED_LIMITATIONS
        and all(
            row.get("status") == "accepted-qualified-limitation"
            for row in accepted_limitations
        )
        and all(finding.get("status") == "resolved" for finding in review["findings"]),
    }


def generate() -> tuple[dict[str, Any], dict[str, Any]]:
    source = load("assessment.source.json")
    scope = load("scope.json")
    oracle = load("sage-10.9-oracle.json")
    benchmark = load("benchmark-sage-10.9.json")
    providers = load("provider-measurement.json")
    prerequisites = load("prerequisite-audit.json")
    review = load("review-receipt.json")
    review_accepted = derive_gates(
        source, scope, oracle, benchmark, providers, prerequisites, review
    )["reviewedDispositionCandidate"]
    result = {
        **source,
        "reviewState": (
            "independently-reviewed-awaiting-integration"
            if review_accepted
            else source["reviewState"]
        ),
        "scopeReceipt": {
            **receipt("scope.json"),
            "operations": scope["counts"]["operations"],
            "occurrences": scope["counts"]["occurrences"],
            "operationIds": sorted(row["id"] for row in scope["operations"]),
            "occurrenceIds": sorted(row["id"] for row in scope["occurrences"]),
        },
        "measurementReceipts": {
            "oracle": receipt("sage-10.9-oracle.json"),
            "benchmark": receipt("benchmark-sage-10.9.json"),
            "providers": receipt("provider-measurement.json"),
            "prerequisites": receipt("prerequisite-audit.json"),
            "review": receipt("review-receipt.json"),
            "generators": {
                "scope": receipt("generate_scope.py"),
                "assessment": receipt("generate_assessment.py"),
                "oracle": receipt("capture_sage_10_9.py"),
                "benchmark": receipt("benchmark_sage_10_9.py"),
                "providers": receipt("measure_providers.py"),
                "prerequisites": receipt("audit_prerequisites.py"),
            },
        },
        "gates": derive_gates(
            source, scope, oracle, benchmark, providers, prerequisites, review
        ),
    }
    result["effort"] = {
        **result["effort"],
        "implementationForecast": forecast(result["workPackages"]),
    }
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://sagejs.org/schemas/m2/clu-002264-bounded-feasibility.schema.json",
        **exact_schema(result),
    }
    return result, schema


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result, schema = generate()
    outputs = {
        HERE / "assessment.json": json.dumps(result, indent=2, sort_keys=True) + "\n",
        HERE / "assessment.schema.json": json.dumps(schema, indent=2, sort_keys=True)
        + "\n",
    }
    if args.check:
        stale = [
            str(path)
            for path, payload in outputs.items()
            if not path.is_file() or path.read_text() != payload
        ]
        if stale:
            raise SystemExit("stale generated artifacts: " + ", ".join(stale))
    else:
        for path, payload in outputs.items():
            path.write_text(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
