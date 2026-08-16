#!/usr/bin/env python3
"""Generate the bounded-feasibility assessment for ``clu-000756``."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def load(name: str):
    return json.loads((HERE / name).read_text())


def is_acyclic(packages: list[dict]) -> bool:
    dependencies = {row["id"]: set(row["dependsOn"]) for row in packages}
    if any(not edges <= dependencies.keys() for edges in dependencies.values()):
        return False
    remaining = dict(dependencies)
    while remaining:
        ready = {name for name, edges in remaining.items() if not edges}
        if not ready:
            return False
        remaining = {name: edges - ready for name, edges in remaining.items() if name not in ready}
    return True


def receipt_matches(receipt: dict, base: Path) -> bool:
    path = (base / receipt["path"]).resolve()
    try:
        path.relative_to(base.resolve())
    except ValueError:
        return False
    if not path.is_file():
        return False
    data = path.read_bytes()
    return len(data) == receipt["bytes"] and hashlib.sha256(data).hexdigest() == receipt["sha256"]


def package_for(name: str) -> str:
    if name == "sage.tests.benchmark":
        return "benchmark-framework"
    suffix = name.rsplit(".", 1)[-1]
    if suffix in {"sage", "python"}:
        return "native-benchmark-methods"
    if suffix in {"gp", "libgap", "maxima"}:
        return "open-provider-adapters"
    return "optional-provider-adapters"


def generate() -> dict:
    scope = load("scope.json")
    source = load("source-authority.json")
    oracle = load("sage-import-oracle.json")
    baseline = load("sagejs-baseline.json")
    provider = load("provider-measurement.json")
    assignments = {name: [] for name in (
        "benchmark-framework", "native-benchmark-methods",
        "open-provider-adapters", "optional-provider-adapters"
    )}
    for operation in scope["operations"]:
        assignments[package_for(operation["doctestName"])].append(operation["id"])
    packages = [
        {"id": "runtime-measurement", "dependsOn": [], "personDays": [4, 7],
         "contract": "Portable CPU/wall timers, alarms, calibrated repetitions, and structured results."},
        {"id": "mathematical-prerequisites", "dependsOn": [], "personDays": [8, 15],
         "contract": "Polynomial, finite-field, integer, and elliptic-curve workloads used by the selected methods."},
        {"id": "benchmark-framework", "dependsOn": ["runtime-measurement", "mathematical-prerequisites"], "personDays": [7, 12],
         "operationIds": assignments["benchmark-framework"],
         "contract": "Sage-compatible benchmark classes, parameters, dispatch, reporting, and failure isolation."},
        {"id": "native-benchmark-methods", "dependsOn": ["benchmark-framework"], "personDays": [8, 14],
         "operationIds": assignments["native-benchmark-methods"],
         "contract": "Selected Sage.js and Python comparison methods with deterministic correctness sentinels."},
        {"id": "open-provider-adapters", "dependsOn": ["benchmark-framework"], "personDays": [14, 25],
         "operationIds": assignments["open-provider-adapters"],
         "contract": "GP/PARI, GAP, and Maxima adapters; each remains capability-gated and independently testable."},
        {"id": "optional-provider-adapters", "dependsOn": ["benchmark-framework"], "personDays": [15, 27],
         "operationIds": assignments["optional-provider-adapters"],
         "contract": "Magma, Maple, Mathematica, and Macaulay2 adapters; absence must report unavailable, never emulate results."},
        {"id": "portfolio-validation", "dependsOn": ["native-benchmark-methods", "open-provider-adapters", "optional-provider-adapters"], "personDays": [6, 10],
         "contract": "Pinned Sage differential fixtures, resource ceilings, and Linux/macOS/Windows validation."},
    ]
    selected_ids = sorted(op["id"] for op in scope["operations"])
    assigned_ids = sorted(op for package in packages for op in package.get("operationIds", []))
    baseline_runs = baseline["runs"]
    missing_surface = sum(row["status"] == "missing" for row in baseline_runs[0]["result"]["selectedSurface"])
    present_prerequisites = sorted(
        key for key, row in baseline_runs[0]["result"]["prerequisites"].items()
        if row["status"] == "present"
    )
    missing_prerequisites = sorted(
        key for key, row in baseline_runs[0]["result"]["prerequisites"].items()
        if row["status"] == "missing"
    )
    lows = sum(p["personDays"][0] for p in packages)
    highs = sum(p["personDays"][1] for p in packages)
    platform_contract = {
        "required": ["linux-x64", "linux-arm64", "windows-x64", "macos-arm64"],
        "optionalProviders": "Provider adapters report a deterministic unavailable capability when the external system is absent.",
        "forbidden": "Bundling, impersonating, or silently substituting proprietary providers.",
    }
    resource_contract = {
        "measurement": "Each benchmark records repetitions, warmup, wall time, CPU time, peak RSS, provider version, and outcome.",
        "limits": "Every provider invocation has explicit timeout and output limits; portfolio CI uses small deterministic fixtures.",
        "largeRuns": "User-selected large benchmarks are opt-in and never part of startup or import.",
    }
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-source",
        "clusterId": "clu-000756",
        "decision": "bounded-feasibility",
        "reason": "The selected surface is a cross-system benchmark harness, not one mathematical primitive. Sage.js has five useful mathematical prerequisites but lacks all 28 selected names, portable measurement primitives, and nine provider-module boundaries; four selected providers are optional external systems, three of them proprietary.",
        "scope": {"operations": len(selected_ids), "occurrences": scope["counts"]["occurrences"], "module": "sage.tests.benchmark"},
        "evidence": {
            "sourceDefinitions": len(source["selectedDefinitions"]),
            "providerImports": len(source["moduleProviderImports"]),
            "freshSageRuns": len(oracle["runs"]),
            "sageImportOutcome": oracle["runs"][0]["result"]["outcome"],
            "providerTraceStatus": provider["status"],
            "providerTraceQualification": "Import-only trace; it does not prove selected method coverage.",
            "sagejsRuns": len(baseline_runs),
            "missingSelectedSurface": missing_surface,
            "presentPrerequisites": present_prerequisites,
            "missingPrerequisites": missing_prerequisites,
        },
        "packagePlan": {"packages": packages, "totalPersonDays": [lows, highs], "assignedOperationIds": assigned_ids},
        "platformContract": platform_contract,
        "resourceContract": resource_contract,
        "gates": {
            "exactScope": all(scope["gates"].values()) and selected_ids == assigned_ids,
            "sourceAuthorityBound": all(source["gates"].values()),
            "sageOracleQualified": all(oracle["gates"].values()),
            "providerTraceQualified": provider["status"] == "passed-qualified-import-only" and provider["semanticOracleMatched"],
            "sagejsBaselineBound": (
                len(baseline_runs) == 5
                and len({row["resultSha256"] for row in baseline_runs}) == 1
                and all(row["result"]["artifactKind"] == "sagejs-m2-benchmark-prerequisite-probe" for row in baseline_runs)
                and all(
                    sorted(item["operationId"] for item in row["result"]["selectedSurface"] if item["status"] == "missing") == selected_ids
                    and len(row["result"]["providerModules"]) == 9
                    and all(item["status"] == "missing" for item in row["result"]["providerModules"])
                    for row in baseline_runs
                )
                and receipt_matches(baseline["probe"], HERE)
                and receipt_matches(baseline["scope"], HERE)
                and all(receipt_matches(receipt, REPO) for receipt in baseline["sourceReceipts"])
            ),
            "packagePartitionClosed": selected_ids == assigned_ids,
            "packageDagClosed": is_acyclic(packages),
            "fourPlatformPlanPresent": platform_contract["required"] == ["linux-x64", "linux-arm64", "windows-x64", "macos-arm64"] and bool(platform_contract["optionalProviders"]) and bool(platform_contract["forbidden"]),
            "resourceContractPresent": set(resource_contract) == {"measurement", "limits", "largeRuns"} and all(resource_contract.values()),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=HERE / "assessment.json")
    args = parser.parse_args()
    encoded = json.dumps(generate(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit(f"stale generated file: {args.output}")
    else:
        args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
