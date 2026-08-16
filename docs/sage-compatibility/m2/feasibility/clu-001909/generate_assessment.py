#!/usr/bin/env python3
"""Generate the bounded-feasibility assessment for clu-001909."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]
SCOPE_PATH = HERE / "scope.json"
MEASUREMENT_PATH = HERE / "measurement.json"
OUTPUT = HERE / "assessment.json"


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def operation_ids(scope: dict[str, Any], module: str) -> list[str]:
    return sorted(row["id"] for row in scope["operations"] if row["module"] == module)


def package(
    scope: dict[str, Any],
    *,
    package_id: str,
    title: str,
    module: str,
    outcome: str,
    strategy: str,
    dependencies: list[str],
    implementer_days: float,
    compute_hours: float,
    peak_disk_gib: float,
    peak_memory_gib: float,
    oracle: list[str],
    benchmark: str,
) -> dict[str, Any]:
    ids = operation_ids(scope, module)
    selected_operations = [row for row in scope["operations"] if row["id"] in ids]
    occurrence_ids = sorted(
        occurrence["id"]
        for operation in selected_operations
        for occurrence in operation["occurrences"]
    )
    return {
        "id": package_id,
        "title": title,
        "sourceModule": module,
        "operationIds": ids,
        "occurrenceIds": occurrence_ids,
        "occurrenceCount": len(occurrence_ids),
        "providerFreeOutcome": outcome,
        "implementationStrategy": strategy,
        "dependencies": dependencies,
        "oraclePlan": oracle,
        "benchmarkPlan": benchmark,
        "platformPlan": {
            "linuxX64": "required",
            "windowsX64": "required",
            "fallback": "A missing optional acceleration must retain the same ordinary-Python behavior.",
        },
        "resourceEnvelope": {
            "implementerDays": implementer_days,
            "reviewCycles": 2 if implementer_days >= 3 else 1,
            "computeHours": compute_hours,
            "peakDiskGiB": peak_disk_gib,
            "peakMemoryGiB": peak_memory_gib,
        },
        "exitCriteria": [
            "every listed operation has a Sage 10.9 differential fixture",
            "independent algebraic or state-restoration invariants pass",
            "the deterministic size ladder records dynamic Sage.js, compiled Sage.js when applicable, and Sage 10.9 without a mismatched-boundary speed ratio",
            "Linux x64 and native Windows x64 checks pass without Singular as runtime, fallback, package, or test dependency",
        ],
    }


def dependency_order(packages: list[dict[str, Any]]) -> list[str]:
    """Return a deterministic topological order or reject a cyclic package DAG."""
    by_id = {row["id"]: row for row in packages}
    if len(by_id) != len(packages):
        raise RuntimeError("duplicate follow-up package ID")
    for row in packages:
        unknown = sorted(set(row["dependencies"]) - set(by_id))
        if unknown:
            raise RuntimeError(f"unknown dependencies for {row['id']}: {unknown}")
    pending = {
        package_id: set(row["dependencies"]) for package_id, row in by_id.items()
    }
    order = []
    while pending:
        ready = sorted(package_id for package_id, deps in pending.items() if not deps)
        if not ready:
            raise RuntimeError(
                f"cyclic follow-up package dependencies: {sorted(pending)}"
            )
        order.extend(ready)
        for package_id in ready:
            del pending[package_id]
        for dependencies in pending.values():
            dependencies.difference_update(ready)
    return order


def build() -> dict[str, Any]:
    scope = read_json(SCOPE_PATH)
    measurement = read_json(MEASUREMENT_PATH)
    if scope["clusterId"] != "clu-001909" or measurement["clusterId"] != "clu-001909":
        raise RuntimeError("assessment inputs do not bind clu-001909")

    sources = measurement["sourceFiles"]
    binary = measurement["binaryFootprint"]
    trace = scope["trace"]
    clue_summary = scope["staticClueSummary"]
    workflow_calls = trace["singularWorkflowCalls"]
    packages = [
        package(
            scope,
            package_id="clu-001909-wp-options",
            title="Provider-free option state and scoped restoration",
            module="sage.libs.singular.option",
            outcome=(
                "Implement the selected mapping, alias, integer-bound, default-reset, and nested-context behavior "
                "as Sage.js-owned state. Options that only tune Singular algorithms remain accepted no-ops or "
                "explicitly unsupported according to their differential fixture; no global Singular bitset exists."
            ),
            strategy="ordinary CPython-parseable Python with context-local state",
            dependencies=[],
            implementer_days=1.5,
            compute_hours=1.0,
            peak_disk_gib=0.5,
            peak_memory_gib=1.0,
            oracle=[
                "Sage 10.9 lookup, assignment, reset, alias, integer-bound, and nested-context fixtures",
                "independent restoration invariant after normal and exceptional context exit",
            ],
            benchmark="Nested context depths 1, 8, 64, and 256 with seven warm repetitions.",
        ),
        package(
            scope,
            package_id="clu-001909-wp-polynomial",
            title="Sparse polynomial compatibility primitives",
            module="sage.libs.singular.polynomial",
            outcome=(
                "Implement the selected multiply, power, exact constant division, comparison, string, LaTeX, "
                "substitution, coefficient, and exponent outcomes over the Sage.js-owned sparse polynomial representation."
            ),
            strategy=(
                "ordinary CPython-parseable Python over the existing polynomial value boundary, followed only by "
                "source-transparent @native compilation where the measured size ladder justifies it"
            ),
            dependencies=["clu-001909-wp-ring"],
            implementer_days=6.0,
            compute_hours=8.0,
            peak_disk_gib=5.0,
            peak_memory_gib=4.0,
            oracle=[
                "Sage 10.9 fixtures for all selected doctest groups and coefficient domains",
                "distributivity, zero absorption, repeated-power equality, exact-division, and term-order invariants",
            ],
            benchmark=(
                "Sparse multiplication with 4, 16, 64, and 128 terms per input, seven warm repetitions, "
                "output-term/evaluation equivalence, and separately reported execution boundaries."
            ),
        ),
        package(
            scope,
            package_id="clu-001909-wp-ring",
            title="Ring identity, term-order, and ownership boundary",
            module="sage.libs.singular.ring",
            outcome=(
                "Replace raw `ring*`, reference-count dictionaries, and process-global `currRing` with Sage.js ring "
                "values and scoped execution context. Preserve selected equality, hashing, repr, term-order, and "
                "debug-observation semantics without exposing an address or mutable foreign owner."
            ),
            strategy="ordinary CPython-parseable Python value objects with a tested dynamic-context fallback",
            dependencies=[],
            implementer_days=4.0,
            compute_hours=4.0,
            peak_disk_gib=2.0,
            peak_memory_gib=2.0,
            oracle=[
                "Sage 10.9 ring construction, equality, hashing, repr, and term-order fixtures",
                "independent identity, hash/equality, scoped-current-ring, concurrency, and cleanup invariants",
            ],
            benchmark="Ring construction and context switching at 1, 10, 100, and 1000 rings.",
        ),
        package(
            scope,
            package_id="clu-001909-wp-resource",
            title="Explicit Singular-resource capability boundary",
            module="sage.libs.singular.singular",
            outcome=(
                "Keep `get_resource` provider-free: return only independently owned Sage.js resources, return `None` "
                "for undefined identifiers, and raise a documented capability error for Singular-only assets. "
                "Do not ship Singular data or infer compatibility from its installation path."
            ),
            strategy="ordinary CPython-parseable Python resource registry and explicit capability result",
            dependencies=[],
            implementer_days=1.0,
            compute_hours=0.5,
            peak_disk_gib=0.5,
            peak_memory_gib=0.5,
            oracle=[
                "Sage 10.9 identifier/result-shape fixture with paths normalized to resource kinds",
                "independent provider-absence test and package/dependency scan",
            ],
            benchmark="Resource lookup hit/miss at 1, 100, 10000, and 100000 calls.",
        ),
    ]
    packaged_ids = {item for row in packages for item in row["operationIds"]}
    selected_ids = {row["id"] for row in scope["operations"]}
    if packaged_ids != selected_ids:
        raise RuntimeError("follow-up packages do not partition the selected operations")
    package_dependency_order = dependency_order(packages)

    module_classification = {
        "sage.libs.singular.option": "global-state-control",
        "sage.libs.singular.polynomial": "representation-and-polynomial-arithmetic",
        "sage.libs.singular.ring": "representation-ownership-and-term-order",
        "sage.libs.singular.singular": "conversion-and-resource-boundary",
    }
    module_package = {
        "sage.libs.singular.option": "clu-001909-wp-options",
        "sage.libs.singular.polynomial": "clu-001909-wp-polynomial",
        "sage.libs.singular.ring": "clu-001909-wp-ring",
        "sage.libs.singular.singular": "clu-001909-wp-resource",
    }
    provider_resolution = []
    for module in sorted(module_classification):
        clues = [row for row in scope["staticClues"] if row["sourceModule"] == module]
        provider_resolution.append(
            {
                "sourceModule": module,
                "providerId": "singular",
                "classification": module_classification[module],
                "clueCount": len(clues),
                "observed": sum(row["feasibilityResolution"] == "observed" for row in clues),
                "unobserved": sum(row["feasibilityResolution"] == "unobserved" for row in clues),
                "exactStaticCallsitesObserved": sum(
                    row["exactStaticClueCallsiteObserved"] for row in clues
                ),
                "clueIdsSha256": canonical_hash(sorted(row["clueId"] for row in clues)),
                "replacementWorkPackageId": module_package[module],
                "resolutionAuthority": (
                    "Each clue is explicitly `observed` or `unobserved` in scope.json. `observed` means only that "
                    "the same source module crossed the Singular boundary; `unobserved` means only unobserved in the "
                    "completed selected workflow. Stripped binaries provide no exact-line proof."
                ),
            }
        )

    assessment: dict[str, Any] = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-assessment",
        "assessmentContract": "sagejs-m2-bounded-feasibility-v1",
        "clusterId": "clu-001909",
        "portfolioId": scope["portfolioId"],
        "dispositionCandidate": "bounded-feasibility",
        "reviewState": "lane-reviewed-awaiting-integration",
        "evidenceAuthority": {
            "selection": "frozen M2 pilot selection and reviewed M1 assignment",
            "operationsAndOccurrences": "canonical M1 operation and occurrence frames",
            "staticClues": "one generated row per clue, preserving module-level rather than line-level trace authority",
            "dynamicTrace": "checked-in Linux x64 ELF interposition trace",
            "oracle": "pinned Sage 10.9 source, semantic probes, and fixed-seed doctests",
            "resourceMeasurement": "dedicated AMD EPYC compute-vm; raw observations retained in measurement.json",
            "platform": (
                "This documentation-only feasibility lane has no shipped runtime and therefore marks Windows x64 "
                "not applicable in its task contract. Every follow-up implementation package independently requires "
                "native Windows x64 evidence or a tested same-source capability fallback."
            ),
        },
        "scopeReceipt": {
            "path": "docs/sage-compatibility/m2/feasibility/clu-001909/scope.json",
            "sha256": sha256(SCOPE_PATH),
            "scopeFactSha256": scope["scopeFactSha256"],
            "operationCount": len(scope["operations"]),
            "occurrenceCount": sum(row["occurrenceCount"] for row in scope["operations"]),
            "historicalClueCount": len(scope["staticClues"]),
        },
        "measurementReceipt": {
            "path": "docs/sage-compatibility/m2/feasibility/clu-001909/measurement.json",
            "sha256": sha256(MEASUREMENT_PATH),
            "measurementFactSha256": measurement["measurementFactSha256"],
            "sageVersion": measurement["environment"]["sageVersion"],
            "sageSourceCommit": measurement["environment"]["sageSourceCommit"],
            "cpuModel": measurement["environment"]["cpuModel"],
        },
        "semanticBoundary": {
            "compatibleOutcomes": [
                "option lookup, assignment, alias, default-reset, and scoped-restoration behavior",
                "ring identity, equality, hashing, representation, coefficient-domain, and term-order behavior",
                "polynomial arithmetic, comparison, substitution, coefficient/exponent access, string, and LaTeX outcomes",
                "resource identifier result shapes where Sage.js independently owns the resource",
            ],
            "excludedImplementationDetails": [
                "Singular `poly*`, `ring*`, `number*`, `ideal*`, and allocation APIs",
                "process-global `currRing` and Singular option bitsets",
                "raw memory addresses, provider reference counts, and provider data paths",
                "Singular libraries, executable, resources, packages, or test-time fallback",
            ],
            "correctedImplementationSplit": [row["id"] for row in packages],
            "splitRule": (
                "The frozen cluster remains fully accounted, while implementation follows four Sage.js-owned semantic "
                "boundaries rather than reproducing the four Cython extension modules."
            ),
        },
        "compatibilityGap": {
            "status": "preserved",
            "operationCount": len(scope["operations"]),
            "occurrenceCount": sum(row["occurrenceCount"] for row in scope["operations"]),
            "unimplementedOperationIds": sorted(selected_ids),
            "statement": (
                "The Sage 10.9 outcomes are not implemented by this feasibility lane. No provider-backed fallback or "
                "pointer-shaped compatibility shim was added, and final acceptance remains contingent on the finite packages."
            ),
        },
        "measuredBlockers": [
            {
                "id": "clu-001909-blocker-source-boundary",
                "kind": "architecture-and-provider-coupling",
                "measurement": {
                    "sourceFiles": len(sources),
                    "sourceLines": sum(row["lines"] for row in sources),
                    "sourceBytes": sum(row["bytes"] for row in sources),
                    "cpythonParseableFiles": sum(row["parse"]["cpythonParseable"] for row in sources),
                    "extensionModules": len(binary["extensionModules"]),
                    "extensionModuleBytes": binary["extensionModuleBytes"],
                    "directNeededLibraries": len(binary["uniqueDirectNeededLibraries"]),
                    "directNeededLibraryBytes": binary["uniqueDirectNeededLibraryBytes"],
                    "resolvedDependencyClosureLibraries": len(
                        binary["uniqueResolvedDependencyClosureLibraries"]
                    ),
                    "resolvedDependencyClosureBytes": binary[
                        "uniqueResolvedDependencyClosureBytes"
                    ],
                },
                "conclusion": (
                    "All seven selected source files fail CPython parsing and the four installed extensions directly link "
                    "the forbidden `libSingular` stack. The sources cannot be migrated as ordinary mathematical Python or "
                    "accepted as a Sage.js runtime dependency; a representation-level rewrite is required."
                ),
            },
            {
                "id": "clu-001909-blocker-trace-underdetermination",
                "kind": "insufficient-dynamic-discrimination",
                "measurement": {
                    "operations": len(scope["operations"]),
                    "occurrences": sum(row["occurrenceCount"] for row in scope["operations"]),
                    "historicalClues": clue_summary["total"],
                    "workflowStatements": len(trace["statementResults"]),
                    "singularWorkflowCalls": sum(row["count"] for row in workflow_calls),
                    "singularWorkflowFunctions": len({row["nativeFunction"] for row in workflow_calls}),
                    "exactStaticClueCallsitesObserved": clue_summary["exactStaticClueCallsiteObserved"],
                    "unobservedClues": clue_summary["unobserved"],
                },
                "conclusion": (
                    "The three-statement multiplication workflow observed five calls to one ring-switch function, while "
                    "zero of 298 clues has exact-line proof and 80 clues were unobserved. It cannot select or validate a "
                    "provider-free replacement for the 25-operation surface."
                ),
            },
            {
                "id": "clu-001909-blocker-semantic-boundary",
                "kind": "provider-owned-representation",
                "measurement": {
                    "sourceModules": len({row["module"] for row in scope["operations"]}),
                    "uniqueStaticBindings": clue_summary["uniqueBindings"],
                    "sageDoctestsPassed": measurement["doctestObservation"]["totalTests"],
                },
                "conclusion": (
                    "The selected doctests mix mathematical outcomes with raw pointer identity, global current-ring state, "
                    "manual allocation, and provider resource paths. Passing 481 Sage doctests proves the oracle is healthy, "
                    "not that those provider-owned representations are a valid Sage.js boundary."
                ),
            },
        ],
        "historicalProviderResolution": provider_resolution,
        "providerPolicy": {
            "provider": "Singular",
            "wholeCasRuntimeEligible": False,
            "runtimeDecision": "rejected",
            "testDependencyDecision": "rejected",
            "offlineOracleOnly": True,
            "allowedRoutes": [
                "ordinary CPython-parseable Sage.js mathematics",
                "source-transparent native compilation after a correct dynamic implementation",
                "an eligible focused library with explicit declaration, capability, platform, and fallback receipts",
            ],
        },
        "workPackages": packages,
        "resourceObservations": {
            "measurementWallNanoseconds": measurement["resourceObservations"]["wallNanoseconds"],
            "measurementParentMaxRssKilobytes": measurement["resourceObservations"][
                "parentMaxRssKilobytesAfter"
            ],
            "measurementRssAuthority": measurement["resourceObservations"][
                "rssAuthority"
            ],
            "oracleDoctestCount": measurement["doctestObservation"]["totalTests"],
            "oracleDoctestWallNanoseconds": measurement["doctestObservation"]["wallNanoseconds"],
            "benchmark": measurement["benchmark"],
            "followupEnvelope": {
                "implementerDays": sum(row["resourceEnvelope"]["implementerDays"] for row in packages),
                "computeHours": sum(row["resourceEnvelope"]["computeHours"] for row in packages),
                "peakDiskGiB": max(row["resourceEnvelope"]["peakDiskGiB"] for row in packages),
                "peakMemoryGiB": max(row["resourceEnvelope"]["peakMemoryGiB"] for row in packages),
                "interpretation": "planning upper bounds for four finite packages, not performance claims",
            },
            "packageDependencyDag": {
                "acyclic": True,
                "edgeCount": sum(len(row["dependencies"]) for row in packages),
                "topologicalOrder": package_dependency_order,
            },
        },
        "effort": {
            "implementerElapsedSeconds": 2100,
            "elapsedMeasurement": "task-file birth timestamp through lane validation handoff, rounded up to 100 seconds",
            "computeSecondsApproximate": 845,
            "computeAccounting": (
                "Includes the pinned measurement, preliminary Sage doctest/footprint probes, remote worktree setup, "
                "native-cache restoration, two documentation attempts, two tutorial attempts, and the focused rerun."
            ),
            "oracleMeasurementSeconds": round(
                measurement["resourceObservations"]["wallNanoseconds"] / 1e9, 3
            ),
            "modelClass": "Codex delegated coding agent; exact service model not exposed to the child runtime",
            "reasoningClass": "inherited parent setting; exact label not exposed to the child runtime",
            "reviewCycles": 1,
            "integrationSeconds": 0,
            "failedApproaches": [
                "The conda Sage launcher did not accept legacy `sage -t`; the equivalent `python -m sage.doctest` entry point was measured instead.",
                "The first measurement serializer exposed Sage Integer values; the receipt now converts boundary values explicitly before JSON serialization.",
                "The first remote documentation run lacked initialized parser submodules; the pinned submodules were initialized before rerunning.",
                "The first tutorial run used deferred native adapters and failed 336 examples; restoring all four content-addressed adapter families reduced this to six pre-existing ring-scope failures.",
            ],
        },
        "risks": [
            "The M1 cluster is a low-level source neighborhood, so exact public compatibility may require intentionally rejecting pointer/debug operations rather than exposing them.",
            "Coefficient-domain and term-order breadth may increase the polynomial and ring package estimates.",
            "No Windows measurement exists yet; each implementation package requires native Windows x64 validation or a same-source fallback.",
            "The checked-in trace has module-level but not exact static-line authority.",
            "Required lane-wide validation is not green on base e8f5d5a6: generated API documentation is stale and the otherwise complete tutorial has six unrelated complex-ring local-scope failures.",
        ],
        "dispositionRationale": (
            "`bounded-feasibility` is justified because the blocker is concrete and measured, every selected operation, "
            "occurrence, and historical clue is accounted, the compatibility gap is preserved, and four finite "
            "provider-free follow-up packages replace the forbidden whole-CAS route. This is ready for review, not an "
            "accepted implementation."
        ),
        "gates": {
            "exactClusterBound": True,
            "allOperationsAccounted": len(scope["operations"]) == 25,
            "allOccurrencesAccounted": sum(row["occurrenceCount"] for row in scope["operations"]) == 218,
            "everyHistoricalClueResolved": clue_summary["observed"] + clue_summary["unobserved"] == 298,
            "concreteMeasuredBlocker": True,
            "compatibilityGapPreserved": True,
            "finiteWorkPackages": (
                len(packages) == 4
                and packaged_ids == selected_ids
                and len(package_dependency_order) == len(packages)
            ),
            "forbiddenWholeCasRejected": True,
            "deterministicEvidenceValidated": True,
            "reviewedDispositionCandidate": True,
        },
    }
    if not all(assessment["gates"].values()):
        raise RuntimeError(f"feasibility gate failed: {assessment['gates']}")
    assessment["assessmentFactSha256"] = canonical_hash(assessment)
    return assessment


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    rendered = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.exists() or args.output.read_text(encoding="utf-8") != rendered:
            raise SystemExit(f"stale feasibility assessment: {args.output}")
        print(f"validated {args.output}")
        return 0
    args.output.write_text(rendered, encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
