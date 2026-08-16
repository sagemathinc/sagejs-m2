#!/usr/bin/env python3
"""Generate the fail-closed ``clu-002719`` feasibility assessment."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
EXPECTED_LIMITATIONS = {
    "implementation-platform-receipts-pending",
    "native-symbol-frame-limited",
    "no-sagejs-performance-comparison",
    "post1-oracle-versus-frozen-source",
}
REVIEWED_FILES = {
    "README.md",
    "assessment.source.json",
    "capture_sage.py",
    "capture_source_authority.py",
    "generate_assessment.py",
    "generate_scope.py",
    "measure_providers.py",
    "probe_sagejs.py",
    "provider-measurement.json",
    "run_sage_repetitions.py",
    "run_sagejs_probe.py",
    "sage-oracle.json",
    "sage-repetitions.json",
    "sagejs-baseline.json",
    "scope.json",
    "source-authority.json",
    "test_feasibility.py",
}


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    return {"path": name, "bytes": path.stat().st_size, "sha256": sha256(path)}


def forecast(packages: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {row["id"]: row for row in packages}
    if len(by_id) != len(packages):
        raise ValueError("duplicate package id")
    if any(dep not in by_id for row in packages for dep in row["dependsOn"]):
        raise ValueError("unknown package dependency")
    active: set[str] = set()
    memo: dict[str, tuple[int, int]] = {}

    def visit(package_id: str) -> tuple[int, int]:
        if package_id in memo:
            return memo[package_id]
        if package_id in active:
            raise ValueError("cyclic package graph")
        active.add(package_id)
        row = by_id[package_id]
        predecessors = [visit(dep) for dep in row["dependsOn"]]
        low, high = row["effortBandPersonDays"]
        value = (
            low + max((item[0] for item in predecessors), default=0),
            high + max((item[1] for item in predecessors), default=0),
        )
        active.remove(package_id)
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
            "low": max(value[0] for value in paths),
            "high": max(value[1] for value in paths),
        },
        "perPackageCumulativePathPersonDays": {
            key: {"low": value[0], "high": value[1]}
            for key, value in sorted(memo.items())
        },
    }


def review_is_current(review: dict[str, Any]) -> bool:
    commit = review.get("reviewedCommit")
    if not isinstance(commit, str) or len(commit) != 40:
        return False
    try:
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", commit, "HEAD"],
            cwd=REPO,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        return False
    hashes = review.get("reviewedFileSha256")
    limitations = review.get("acceptedLimitations", [])
    return (
        review.get("currentDecision") == "accepted"
        and review.get("disposition") == "bounded-feasibility"
        and bool(review.get("reviewer"))
        and isinstance(hashes, dict)
        and set(hashes) == REVIEWED_FILES
        and all(hashes[name] == sha256(HERE / name) for name in REVIEWED_FILES)
        and {row.get("id") for row in limitations} == EXPECTED_LIMITATIONS
        and all(row.get("status") == "accepted-qualified-limitation" for row in limitations)
        and all(row.get("status") == "resolved" for row in review.get("findings", []))
    )


def exact_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(value),
            "properties": {key: exact_schema(item) for key, item in value.items()},
        }
    if isinstance(value, list):
        schema: dict[str, Any] = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
            "items": False,
        }
        if value:
            schema["prefixItems"] = [exact_schema(item) for item in value]
        return schema
    return {"const": value}


def generate() -> tuple[dict[str, Any], dict[str, Any]]:
    source = load("assessment.source.json")
    scope = load("scope.json")
    oracle = load("sage-oracle.json")
    repetitions = load("sage-repetitions.json")
    providers = load("provider-measurement.json")
    sagejs = load("sagejs-baseline.json")
    authority = load("source-authority.json")
    review = load("review-receipt.json")
    operations = {row["publicName"]: row for row in scope["operations"]}
    operation_ids = {row["id"] for row in operations.values()}
    occurrence_ids = {row["id"] for row in scope["occurrences"]}

    packages = []
    assigned_operations = []
    assigned_occurrences = []
    assigned_clues = []
    for package_source in source["workPackages"]:
        unknown = set(package_source["publicNames"]) - set(operations)
        if unknown:
            raise ValueError(f"unknown selected public names: {sorted(unknown)}")
        package_operations = [operations[name] for name in package_source["publicNames"]]
        package_clues = sorted(
            row["clueId"]
            for row in scope["staticHistoricalClues"]
            if row["sourceModule"] in package_source["clueModules"]
        )
        package = {
            **package_source,
            "operationIds": sorted(row["id"] for row in package_operations),
            "occurrenceIds": sorted(
                item for row in package_operations for item in row["occurrenceIds"]
            ),
            "staticClueIds": package_clues,
        }
        packages.append(package)
        assigned_operations.extend(package["operationIds"])
        assigned_occurrences.extend(package["occurrenceIds"])
        assigned_clues.extend(package_clues)

    bounds: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    for name, row in authority["selectedDefinitions"].items():
        bounds[row["sourcePath"]].append((row["lineStart"], row["lineEnd"], name))
    direct_clues = []
    for clue in scope["staticHistoricalClues"]:
        definitions = [
            name
            for low, high, name in bounds[clue["path"]]
            if low <= clue["line"] <= high
        ]
        if definitions:
            direct_clues.append(
                {
                    "clueId": clue["clueId"],
                    "providerId": clue["providerId"],
                    "selectedDefinitions": definitions,
                }
            )
    direct_counts = Counter(row["providerId"] for row in direct_clues)

    token_to_operation = {operation_id[:15]: operation_id for operation_id in operation_ids}
    provider_by_operation: dict[str, Counter[str]] = {
        operation_id: Counter() for operation_id in operation_ids
    }
    provider_functions_by_operation: dict[str, set[str]] = {
        operation_id: set() for operation_id in operation_ids
    }
    initialization = Counter()
    postrun = Counter()
    for row in providers["calls"]:
        token = row["traceToken"]
        if token == "initialization":
            initialization[row["providerId"]] += row["count"]
        elif token == "complete":
            postrun[row["providerId"]] += row["count"]
        elif token in token_to_operation:
            operation_id = token_to_operation[token]
            provider_by_operation[operation_id][row["providerId"]] += row["count"]
            provider_functions_by_operation[operation_id].add(row["function"])
        else:
            raise ValueError(f"unknown provider trace token: {token}")
    selected_provider_totals = Counter()
    for counts in provider_by_operation.values():
        selected_provider_totals.update(counts)
    provider_operations = [
        {
            "operationId": operation_id,
            "callsByProvider": dict(sorted(provider_by_operation[operation_id].items())),
            "distinctFunctions": len(provider_functions_by_operation[operation_id]),
        }
        for operation_id in sorted(operation_ids)
    ]

    sagejs_runs = sagejs["runs"]
    baseline = sagejs_runs[0]["result"]
    forecast_value = forecast(packages)
    artifact_names = [
        "scope.json",
        "sage-oracle.json",
        "sage-repetitions.json",
        "provider-measurement.json",
        "sagejs-baseline.json",
        "source-authority.json",
    ]
    largest_artifact = max(
        (receipt(name) for name in artifact_names), key=lambda row: row["bytes"]
    )
    gates = {
        "exactScope": scope["counts"]
        == {"operations": 8, "occurrences": 8, "assignments": 8, "staticClues": 65}
        and all(scope["gates"].values()),
        "sourceDefinitionsComplete": len(authority["selectedDefinitions"]) == 8
        and all(authority["gates"].values()),
        "oracleComplete": len(oracle["cases"]) == 8
        and {row["operationId"] for row in oracle["cases"]} == operation_ids
        and all(row["outcome"]["status"] == "returned" for row in oracle["cases"]),
        "fiveRunSemanticStability": all(repetitions["gates"].values())
        and len(repetitions["runs"]) == 5,
        "focusedProviderFrameQualified": providers["status"] == "passed"
        and providers["semanticOracleMatched"] is True
        and selected_provider_totals == {"pari": 13964}
        and all(row["callsByProvider"].get("pari", 0) > 0 for row in provider_operations),
        "staticCluesDisposed": len(assigned_clues) == len(set(assigned_clues)) == 65
        and set(assigned_clues) == {row["clueId"] for row in scope["staticHistoricalClues"]}
        and len(direct_clues) == 24
        and direct_counts == {"pari": 24},
        "sagejsGapStable": len(sagejs_runs) == 5
        and len({row["resultSha256"] for row in sagejs_runs}) == 1
        and all(row["status"] == "missing" for row in baseline["selectedSurface"])
        and baseline["prerequisites"]["absoluteNumberField"]["status"] == "present"
        and baseline["prerequisites"]["relativeTowerConstructor"]["status"] == "missing"
        and baseline["prerequisites"]["integerLll"]["status"] == "missing",
        "operationPartitionExact": len(assigned_operations) == len(set(assigned_operations)) == 8
        and set(assigned_operations) == operation_ids,
        "occurrencePartitionExact": len(assigned_occurrences) == len(set(assigned_occurrences)) == 8
        and set(assigned_occurrences) == occurrence_ids,
        "packageDagClosed": forecast_value["dependencyIdsClosed"] and forecast_value["acyclic"],
        "fourPlatformFallbackPlanned": all(
            all(
                term in row["platformAndFallback"].lower()
                for term in (
                    "ordinary",
                    "python",
                    "linux x64",
                    "linux arm64",
                    "windows x64",
                    "macos arm64",
                )
            )
            for row in packages
        ),
        "resourceArtifactCeilingBound": largest_artifact["bytes"] < 2 * 1024 * 1024,
        "reviewedDispositionCandidate": review_is_current(review),
    }
    result = {
        **{key: value for key, value in source.items() if key != "workPackages"},
        "reviewState": (
            "independently-reviewed-awaiting-integration"
            if gates["reviewedDispositionCandidate"]
            else source["reviewState"]
        ),
        "measuredFacts": {
            "operations": 8,
            "occurrences": 8,
            "staticClues": {
                "total": 65,
                "byProvider": scope["clueSummary"]["byProvider"],
                "insideSelectedDefinitions": 24,
                "insideSelectedDefinitionsByProvider": dict(sorted(direct_counts.items())),
                "moduleNeighborOnly": 41,
                "directClues": direct_clues,
            },
            "sageOracle": {
                "version": oracle["runtime"]["sageVersion"],
                "freshProcessRuns": len(repetitions["runs"]),
                "stableSemanticSha256": repetitions["runs"][0]["semanticSha256"],
                "wallNanoseconds": [row["wallNanoseconds"] for row in repetitions["runs"]],
                "medianWallNanoseconds": int(
                    statistics.median(row["wallNanoseconds"] for row in repetitions["runs"])
                ),
                "peakRssKilobytes": max(
                    row["maxChildRssKilobytes"] for row in repetitions["runs"]
                ),
            },
            "providers": {
                "selectedCallsByProvider": dict(sorted(selected_provider_totals.items())),
                "initializationCallsByProvider": dict(sorted(initialization.items())),
                "postrunCallsByProvider": dict(sorted(postrun.items())),
                "perOperation": provider_operations,
                "coveredProviders": sorted(providers["collector"]["symbolsByProvider"]),
                "processExecutions": providers["processExecutions"],
            },
            "sagejs": {
                "runtimeCommit": sagejs["execution"]["sagejsCommit"],
                "freshProcessRuns": len(sagejs_runs),
                "stableResultSha256": sagejs_runs[0]["resultSha256"],
                "medianElapsedNanoseconds": int(
                    statistics.median(row["elapsedNanoseconds"] for row in sagejs_runs)
                ),
                "peakChildRssKilobytes": max(
                    row["maxChildRssKilobytes"] for row in sagejs_runs
                ),
                "moduleImports": baseline["moduleImports"],
                "selectedSurface": baseline["selectedSurface"],
                "prerequisites": baseline["prerequisites"],
            },
            "sourceAuthority": {
                "runtimeRelease": authority["runtimeRelease"],
                "sourceCommit": authority["sourceCheckout"]["gitCommit"],
                "files": authority["files"],
                "qualification": authority["sourceCheckout"]["qualification"],
            },
            "comparisonQualification": "Sage and Sage.js ran on the same compute-vm, but Sage.js lacks the selected surface. No cross-runtime performance ratio is inferred.",
        },
        "workPackages": packages,
        "effort": {**source["effort"], "implementationForecast": forecast_value},
        "implementationReceipts": {
            "status": "not-run-no-complete-sagejs-implementation",
            "platforms": {
                "linux-x64": "feasibility evidence only; implementation receipt pending",
                "linux-arm64": "implementation receipt pending",
                "windows-x64-native": "implementation receipt pending",
                "macos-arm64": "implementation receipt pending",
            },
            "fallback": "source-identical ordinary CPython-parseable Python; Sage/PARI/GAP/Singular/process fallback forbidden",
        },
        "resourceObservations": {
            "sagePeakRssKilobytes": max(
                row["maxChildRssKilobytes"] for row in repetitions["runs"]
            ),
            "sagejsPeakChildRssKilobytes": max(
                row["maxChildRssKilobytes"] for row in sagejs_runs
            ),
            "providerLibraryBytes": providers["collector"]["libraryBytes"],
            "largestCommittedEvidenceArtifact": largest_artifact,
            "largeArtifactsCommitted": False,
        },
        "measurementReceipts": {
            "scope": receipt("scope.json"),
            "oracle": receipt("sage-oracle.json"),
            "sageRepetitions": receipt("sage-repetitions.json"),
            "providers": receipt("provider-measurement.json"),
            "sagejs": receipt("sagejs-baseline.json"),
            "sourceAuthority": receipt("source-authority.json"),
            "review": receipt("review-receipt.json"),
            "generators": {
                "scope": receipt("generate_scope.py"),
                "assessment": receipt("generate_assessment.py"),
                "oracle": receipt("capture_sage.py"),
                "sageRepetitions": receipt("run_sage_repetitions.py"),
                "providers": receipt("measure_providers.py"),
                "sagejs": receipt("run_sagejs_probe.py"),
                "sagejsProbe": receipt("probe_sagejs.py"),
                "sourceAuthority": receipt("capture_source_authority.py"),
            },
        },
        "independentReview": review if gates["reviewedDispositionCandidate"] else None,
        "gates": gates,
    }
    return result, {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **exact_schema(result),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment, schema = generate()
    outputs = {
        HERE / "assessment.json": json.dumps(assessment, indent=2, sort_keys=True) + "\n",
        HERE / "assessment.schema.json": json.dumps(schema, indent=2, sort_keys=True) + "\n",
    }
    for path, encoded in outputs.items():
        if args.check:
            if not path.is_file() or path.read_text() != encoded:
                raise SystemExit(f"stale generated file: {path}")
        else:
            path.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
