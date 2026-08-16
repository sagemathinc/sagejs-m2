#!/usr/bin/env python3
"""Generate the closed bounded-feasibility assessment for ``clu-001160``."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
EXPECTED_LIMITATIONS = {
    "maxima-unmeasured",
    "initial-trace-import-only",
    "implementation-platform-receipts-pending",
}
REVIEWED_FILES = {
    "assessment.source.json",
    "audit_prerequisites.py",
    "benchmark-sage-10.9.json",
    "benchmark_sage_10_9.py",
    "capture_sage_10_9.py",
    "generate_assessment.py",
    "generate_scope.py",
    "measure_providers.py",
    "prerequisite-audit.json",
    "provider-measurement.json",
    "sage-10.9-oracle.json",
    "scope.json",
    "test_feasibility.py",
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
        raise ValueError("duplicate work-package id")
    if any(dep not in by_id for row in packages for dep in row["dependsOn"]):
        raise ValueError("unknown work-package dependency")
    visiting: set[str] = set()
    memo: dict[str, tuple[float, float]] = {}

    def visit(package_id: str) -> tuple[float, float]:
        if package_id in memo:
            return memo[package_id]
        if package_id in visiting:
            raise ValueError("cyclic work-package graph")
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
        result: dict[str, Any] = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
            "items": False,
        }
        if value:
            result["prefixItems"] = [exact_schema(item) for item in value]
        return result
    return {"const": value}


def resolve_packages(
    source_packages: list[dict[str, Any]], scope: dict[str, Any]
) -> list[dict[str, Any]]:
    by_name = {row["publicName"]: row for row in scope["operations"]}
    result = []
    for source in source_packages:
        missing = set(source["publicNames"]) - set(by_name)
        if missing:
            raise ValueError(f"unknown selected public names: {sorted(missing)}")
        rows = [by_name[name] for name in source["publicNames"]]
        result.append(
            {
                **{key: value for key, value in source.items() if key != "publicNames"},
                "operationIds": sorted(row["id"] for row in rows),
                "occurrenceIds": sorted(
                    occurrence for row in rows for occurrence in row["occurrenceIds"]
                ),
                "publicNames": source["publicNames"],
            }
        )
    return result


def review_is_current(review: dict[str, Any]) -> bool:
    reviewed_commit = review.get("reviewedCommit")
    if not isinstance(reviewed_commit, str) or len(reviewed_commit) != 40:
        return False
    try:
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", reviewed_commit, "HEAD"],
            cwd=REPO,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        return False
    hashes = review.get("reviewedFileSha256")
    if not isinstance(hashes, dict) or set(hashes) != REVIEWED_FILES:
        return False
    if any(hashes[name] != sha256(HERE / name) for name in REVIEWED_FILES):
        return False
    limitations = review.get("acceptedLimitations", [])
    return (
        review.get("currentDecision") == "accepted"
        and review.get("disposition") == "bounded-feasibility"
        and isinstance(review.get("reviewer"), str)
        and bool(review["reviewer"])
        and {row.get("id") for row in limitations} == EXPECTED_LIMITATIONS
        and all(
            row.get("status") == "accepted-qualified-limitation"
            for row in limitations
        )
        and all(row.get("status") == "resolved" for row in review.get("findings", []))
    )


def derive_gates(
    scope: dict[str, Any],
    oracle: dict[str, Any],
    benchmark: dict[str, Any],
    providers: dict[str, Any],
    prerequisites: dict[str, Any],
    packages: list[dict[str, Any]],
    review: dict[str, Any],
) -> dict[str, bool]:
    operation_ids = {row["id"] for row in scope["operations"]}
    occurrence_ids = {row["id"] for row in scope["occurrences"]}
    assigned_operations = [item for row in packages for item in row["operationIds"]]
    assigned_occurrences = [item for row in packages for item in row["occurrenceIds"]]
    provider_inputs = providers["inputs"]
    return {
        "exactScope": scope["counts"]["operations"] == 15
        and scope["counts"]["occurrences"] == 27
        and all(scope["gates"].values()),
        "staticProviderFrameExhausted": scope["staticProviderFrame"]["disposition"]
        == "exact-empty-frame",
        "initialTraceQualified": scope["initialWorkflowTrace"]["result"]["status"]
        == "passed"
        and scope["initialWorkflowTrace"]["selectedProviderCalls"] == {},
        "focusedOracleComplete": oracle["target"]["sageVersion"] == "10.9"
        and oracle["source"]["sha256"] == scope["sourceAuthority"]["sourceSha256"]
        and all(oracle["cases"]["independentInvariants"].values())
        and set(oracle["cases"]["selectedClassSurface"])
        == {
            "Cocommutative",
            "DualObjects",
            "ElementMethods",
            "Filtered",
            "Graded",
            "ParentMethods",
            "Realizations",
            "SubcategoryMethods",
            "Super",
            "TensorProducts",
            "WithBasis",
            "WithRealizations",
        },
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
        and prerequisites["sagejsSource"]["presentCanonicalPaths"] == 0
        and not any(
            prerequisites["sagejsSource"]["requiredProtocolMethods"].values()
        )
        and prerequisites["sagejsSource"]["coalgebraModuleRegistrations"] == 0,
        "packageDagClosed": forecast(packages)["dependencyIdsClosed"]
        and forecast(packages)["acyclic"],
        "operationPartitionExact": len(assigned_operations)
        == len(set(assigned_operations))
        and set(assigned_operations) == operation_ids,
        "occurrencePartitionExact": len(assigned_occurrences)
        == len(set(assigned_occurrences))
        and set(assigned_occurrences) == occurrence_ids,
        "fourPlatformFallbackPlanned": all(
            all(term in row["platformAndFallback"].lower() for term in terms)
            for row in packages
            for terms in [
                (
                    "ordinary",
                    "python",
                    "linux x64",
                    "linux arm64",
                    "windows x64",
                    "macos arm64",
                )
            ]
        ),
        "reviewedDispositionCandidate": review_is_current(review),
    }


def generate() -> tuple[dict[str, Any], dict[str, Any]]:
    source = load("assessment.source.json")
    scope = load("scope.json")
    oracle = load("sage-10.9-oracle.json")
    benchmark = load("benchmark-sage-10.9.json")
    providers = load("provider-measurement.json")
    prerequisites = load("prerequisite-audit.json")
    review = load("review-receipt.json")
    packages = resolve_packages(source["workPackages"], scope)
    gates = derive_gates(
        scope, oracle, benchmark, providers, prerequisites, packages, review
    )
    initialization = providers["initializationProviderCalls"]
    provider_resolution = [
        {
            "providerId": provider,
            "staticDisposition": "not-present-in-exact-selected-frame",
            "historicalClueIds": [],
            "sourceClueIds": [],
            "focusedDynamicDisposition": (
                "unmeasured-uncovered-collector"
                if provider == "maxima"
                else "covered-zero-selected-calls"
            ),
            "selectedDynamicCalls": None if provider == "maxima" else 0,
            "initializationCalls": initialization.get(provider, 0),
            "runtimeEligibility": "forbidden",
        }
        for provider in ("gap", "maxima", "pari", "singular")
    ]
    result = {
        **{key: value for key, value in source.items() if key != "workPackages"},
        "reviewState": (
            "independently-reviewed-awaiting-integration"
            if gates["reviewedDispositionCandidate"]
            else source["reviewState"]
        ),
        "historicalProviderResolution": provider_resolution,
        "implementationReceipts": {
            "benchmark": {
                "status": "not-run-no-sagejs-implementation",
                "performanceMotivated": False,
                "oracleLadder": "Sage 10.9 sizes 100, 1000, 10000, 100000; two warmups and seven measured repetitions",
                "futureAcceptance": "Run the same exact-output and invariant-first ladder as a regression ceiling.",
            },
            "fallback": {
                "status": "not-run-no-sagejs-implementation",
                "requiredRoute": "source-identical ordinary CPython-parseable Python",
                "nativeCapability": "not-applicable",
                "providerFallback": "forbidden",
            },
            "platforms": {
                "linux-x64": "feasibility evidence only; implementation receipt pending",
                "linux-arm64": "implementation receipt pending",
                "windows-x64-native": "implementation receipt pending",
                "macos-arm64": "implementation receipt pending",
            },
        },
        "workPackages": packages,
        "effort": {
            **source["effort"],
            "implementationForecast": forecast(packages),
        },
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
        "gates": gates,
    }
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://sagejs.org/schemas/m2/clu-001160-bounded-feasibility.schema.json",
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
