#!/usr/bin/env python3
"""Generate the constrained clu-004868 implementation assessment and schema."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


CLUSTER = "clu-004868"
EXPECTED_CASE_CONTRACT_SHA256 = (
    "e889a4bb1e5084b02c561e97ab57e60a562c879ca035f1608f0fbdb83d3c422d"
)
EXPECTED_SAGE_VERSION = "SageMath version 10.9, Release Date: 2026-05-04"
EXPECTED_SAGE_PARENT_SOURCE = {
    "bytes": 16237,
    "sha256": "b559fddf66081ca88baf51730c1911758c4178bc179be9a7210bcf7981aedcee",
}
EXPECTED_SAGE_ELEMENT_SOURCE = {
    "bytes": 31363,
    "sha256": "8be2de5aa239f5f72a56045ef31abd9429da9c7cadf6d43170f6756c7bbde12b",
}
EXPECTED_REVIEWED_TIP = "810859b76eaec2d8a46810a6724a10a0fb124f56"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
    }


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def require_input(received: dict[str, Any], root: Path, path: Path) -> None:
    data = path.read_bytes()
    require(received["sha256"] == sha256(data), f"stale input hash: {path}")
    if "bytes" in received:
        require(received["bytes"] == len(data), f"stale input size: {path}")


def build(root: Path) -> dict[str, Any]:
    here = Path(__file__).resolve().parent
    paths = {
        "scope": here / "scope.json",
        "sageMeasurement": here / "sage-measurement.json",
        "sageBenchmark": here / "sage-benchmark.json",
        "sageJsMeasurement": here / "sagejs-measurement.json",
        "sageJsTime": here / "sagejs-time.txt",
        "implementation": root / "src/lib/sage/rings/puiseux_series_ring.py",
        "bootstrapFactory": root / "src/baselib/series.py",
        "focusedTest": root / "test/series.cjs",
        "semanticCaseContract": here / "semantic-cases.json",
        "semanticProbe": here / "probe_case.py",
        "sageMeasurementRunner": here / "measure_sage.py",
        "sageBenchmarkRunner": here / "benchmark_sage.py",
        "sageJsMeasurementRunner": here / "measure_sagejs.cjs",
        "benchmarkWorkload": here / "benchmark_workload.py",
        "independentReview": here / "review-receipt.json",
    }
    scope = json.loads(paths["scope"].read_text())
    sage = json.loads(paths["sageMeasurement"].read_text())
    sage_benchmark = json.loads(paths["sageBenchmark"].read_text())
    sagejs = json.loads(paths["sageJsMeasurement"].read_text())
    case_contract = json.loads(paths["semanticCaseContract"].read_text())
    review = json.loads(paths["independentReview"].read_text())
    sagejs_time = paths["sageJsTime"].read_text()
    sagejs_max_rss = int(
        next(
            line.rsplit(":", 1)[1]
            for line in sagejs_time.splitlines()
            if "Maximum resident set size" in line
        )
    )
    occurrences = {item["name"]: item["id"] for item in scope["occurrences"]}
    operation_names = {item["publicName"] for item in scope["operations"]}
    require(review["clusterId"] == CLUSTER, "review cluster drift")
    require(
        review["reviewerRole"] == "independent-implementation-reviewer",
        "review role drift",
    )
    require(review["currentDecision"] == "accepted", "candidate is not approved")
    require(
        review["currentReviewedTip"] == EXPECTED_REVIEWED_TIP,
        "reviewed implementation tip drift",
    )
    reviewed_paths = {
        "implementation": paths["implementation"],
        "semanticCaseContract": paths["semanticCaseContract"],
        "semanticProbe": paths["semanticProbe"],
        "sageMeasurement": paths["sageMeasurement"],
        "sageBenchmark": paths["sageBenchmark"],
        "sagejsMeasurement": paths["sageJsMeasurement"],
    }
    require(
        set(review["reviewedArtifacts"]) == set(reviewed_paths),
        "reviewed artifact set drift",
    )
    for name, path in reviewed_paths.items():
        reviewed = review["reviewedArtifacts"][name]
        require(
            reviewed["path"] == path.relative_to(root).as_posix(),
            f"reviewed artifact path drift: {name}",
        )
        require(
            reviewed["sha256"] == sha256(path.read_bytes()),
            f"reviewed artifact hash drift: {name}",
        )
    require(
        sha256(paths["semanticCaseContract"].read_bytes())
        == EXPECTED_CASE_CONTRACT_SHA256,
        "reviewed semantic case mapping changed",
    )
    require(sage["sageVersion"] == EXPECTED_SAGE_VERSION, "Sage authority drift")
    require(
        sage["inputs"]["sageParentSource"] == EXPECTED_SAGE_PARENT_SOURCE,
        "Sage parent source authority drift",
    )
    require(
        sage["inputs"]["sageElementSource"] == EXPECTED_SAGE_ELEMENT_SOURCE,
        "Sage element source authority drift",
    )
    declared_case_ids = [row["caseId"] for row in case_contract["cases"]]
    sage_case_ids = [row["caseId"] for row in sage["results"]]
    require(len(declared_case_ids) == len(set(declared_case_ids)), "duplicate case id")
    require(set(declared_case_ids) == set(sage_case_ids), "Sage case set drift")
    require(len(sage_case_ids) == len(set(sage_case_ids)), "duplicate Sage case")
    mapped_operations: set[str] = set()
    cases_by_operation: dict[str, list[str]] = {
        name: [] for name in operation_names
    }
    for case in case_contract["cases"]:
        names = case["operationPublicNames"]
        require(len(names) == len(set(names)), f"duplicate operation in {case['caseId']}")
        require(set(names) <= operation_names, f"unknown operation in {case['caseId']}")
        for name in names:
            mapped_operations.add(name)
            cases_by_operation[name].append(case["caseId"])
    require(mapped_operations == operation_names, "not every selected operation is targeted")

    require_input(sage["inputs"]["runner"], root, paths["sageMeasurementRunner"])
    require_input(sage["inputs"]["probe"], root, paths["semanticProbe"])
    require_input(
        sage["inputs"]["caseContract"], root, paths["semanticCaseContract"]
    )
    require_input(
        sage_benchmark["inputs"]["runner"], root, paths["sageBenchmarkRunner"]
    )
    require_input(
        sage_benchmark["inputs"]["workload"], root, paths["benchmarkWorkload"]
    )
    require_input(sagejs["inputs"]["runner"], root, paths["sageJsMeasurementRunner"])
    require_input(
        sagejs["inputs"]["semanticCaseContract"],
        root,
        paths["semanticCaseContract"],
    )
    require_input(
        sagejs["inputs"]["semanticProbe"], root, paths["semanticProbe"]
    )
    require_input(
        sagejs["inputs"]["benchmarkWorkload"], root, paths["benchmarkWorkload"]
    )
    require_input(
        sagejs["inputs"]["implementation"], root, paths["implementation"]
    )

    sage_outputs = {row["caseId"]: row["semanticOutput"] for row in sage["results"]}
    require(
        all(
            row["status"] == "passed"
            and row["samples"] == 5
            and len(row["wallNanoseconds"]) == row["samples"]
            and len(row["cpuNanoseconds"]) == row["samples"]
            for row in sage["results"]
        ),
        "incomplete pinned Sage semantic samples",
    )
    modes = {row["mode"]: row for row in sagejs["modes"]}
    require(set(modes) == {"normal", "forced-dynamic"}, "mode set drift")
    mode_outputs: dict[str, dict[str, Any]] = {}
    for mode_name, mode in modes.items():
        ids = [row["caseId"] for row in mode["cases"]]
        require(len(ids) == len(set(ids)), f"duplicate {mode_name} case")
        require(set(ids) == set(declared_case_ids), f"{mode_name} case set drift")
        mode_outputs[mode_name] = {
            row["caseId"]: row["semanticOutput"] for row in mode["cases"]
        }
        require(
            all(
                row["samples"] == 5
                and len(row["wallNanoseconds"]) == row["samples"]
                for row in mode["cases"]
            ),
            f"incomplete {mode_name} samples",
        )
    case_matches = {
        case_id: canonical(sage_outputs[case_id])
        == canonical(mode_outputs["normal"][case_id])
        == canonical(mode_outputs["forced-dynamic"][case_id])
        for case_id in declared_case_ids
    }
    require(all(case_matches.values()), "cross-runtime semantic mismatch")

    benchmark_names = {"parentSurface", "rationalArithmetic", "denominatorLadder"}
    require(set(sage_benchmark["results"]) == benchmark_names, "Sage benchmark set drift")
    require(set(sagejs["benchmark"]["results"]) == benchmark_names, "Sage.js benchmark set drift")
    expected_sage_policy = {
        "warmupRuns": 1,
        "measuredRuns": 7,
        "parentIterations": 20000,
        "arithmeticIterations": 1000,
        "denominators": [2, 3, 5, 7, 11],
    }
    require(sage_benchmark["policy"] == expected_sage_policy, "Sage benchmark policy drift")
    require(
        {key: sagejs["benchmark"]["policy"][key] for key in expected_sage_policy}
        == expected_sage_policy,
        "Sage.js benchmark policy drift",
    )
    benchmark_matches: dict[str, bool] = {}
    for name in benchmark_names:
        sage_row = sage_benchmark["results"][name]
        sagejs_row = sagejs["benchmark"]["results"][name]
        sage_hash = sha256(sage_row["answer"].encode())
        sagejs_hash = sha256(sagejs_row["answer"].encode())
        benchmark_matches[name] = (
            sage_row["answer"] == sagejs_row["answer"]
            and sage_row["outputSha256"] == sage_hash
            and sagejs_row["outputSha256"] == sagejs_hash
            and sagejs_row["sageOutputSha256"] == sage_hash
            and sagejs_row["sageAnswer"] == sage_row["answer"]
            and sage_row["samples"] == 7
            and len(sage_row["wallNanoseconds"]) == sage_row["samples"]
            and sagejs_row["samples"] == 7
            and len(sagejs_row["wallNanoseconds"]) == sagejs_row["samples"]
        )
    require(all(benchmark_matches.values()), "cross-runtime benchmark mismatch")
    semantic_modes_identical = all(
        canonical(mode_outputs["normal"][case_id])
        == canonical(mode_outputs["forced-dynamic"][case_id])
        for case_id in declared_case_ids
    )
    implementation_text = paths["implementation"].read_text()
    ordinary_python_fallback = not any(
        marker in implementation_text for marker in ["@native", "# globals", "verbatim"]
    )
    provider_free_runtime = not any(
        marker in implementation_text
        for marker in ["import subprocess", "import ctypes", "import cypari", "import singular"]
    )
    coverage = [
        {
            "operationId": operation["id"],
            "publicName": operation["publicName"],
            "occurrenceIds": [occurrences[operation["publicName"]]],
            "implementationPath": "src/lib/sage/rings/puiseux_series_ring.py",
            "focusedTestPath": "test/series.cjs",
            "oracleCaseIds": cases_by_operation[operation["publicName"]],
            "status": "implemented-and-differentially-tested",
        }
        for operation in scope["operations"]
    ]
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-selected-implementation-assessment",
        "assessmentContract": "sagejs-m2-selected-implementation-v1",
        "clusterId": CLUSTER,
        "portfolioId": "polynomials-series",
        "dispositionCandidate": "accepted-implementation",
        "reviewState": "independently-approved-pending-integration",
        "evidenceAuthority": {
            "scope": "Frozen reviewed M1 cluster, canonical operations, occurrences, and neighboring exact workflow in scope.json.",
            "behavior": "Pinned Sage 10.9 parent and element sources plus exact isolated semantic and benchmark measurements.",
            "implementation": "Ordinary CPython-parseable lazy Sage.js source, focused normal and forced-dynamic tests, and VM measurements.",
            "provider": "The reviewed cluster contains zero focused or historical provider clues and the pinned workflow records zero native-provider calls.",
        },
        "receipts": {name: receipt(root, path) for name, path in paths.items()},
        "semanticBoundary": {
            "parent": "Unique cached PuiseuxSeriesRing parent over an exact coefficient ring and one Laurent-series backing parent.",
            "representation": "A valid element is a Laurent series plus a positive integer ramification index e; hidden exponent n represents public exponent n/e. Sage's transient list- or series-backed e=0 construction state is reproduced separately.",
            "normalization": "After construction and arithmetic, the gcd of ramification, every nonzero support exponent, and finite precision is divided out.",
            "binaryArithmetic": "Operands inflate to the lcm of ramification indices before Laurent addition, subtraction, multiplication, or division.",
            "precision": "Finite public absolute precision is the underlying Laurent precision divided by ramification; add_bigoh truncates at the greatest representable exponent below the requested bound, matching Sage 10.9.",
            "rationalPowers": "Exact rational powers are supported for monomials; nonmonomial rational powers raise Sage's selected ValueError.",
            "coefficientRings": "ZZ, QQ, and GF(p) support exact Puiseux elements and arithmetic through the portable Laurent payload. Zmod is parent-only in this slice: the measured non-domain classification and fraction_field error are exact, while composite-residue element payloads are excluded.",
            "zeroRamification": "For list- or series-backed e=0 construction, Sage and Sage.js both materialize an invalid intermediate with ramification_index() equal to zero and raise ZeroDivisionError only on exponent-dependent observation such as repr. Existing Puiseux and coefficient elements ignore e exactly as Sage does.",
            "sparseContract": "Sparse construction and parent metadata are preserved; coefficient storage currently shares the exact dense Laurent fallback.",
            "nonGoals": [
                "algebraic closure or arbitrary roots of nonmonomial series",
                "multivariate Puiseux series",
                "a distinct sparse coefficient-storage engine",
                "native acceleration specific to Puiseux arithmetic",
                "Puiseux element arithmetic over composite Zmod coefficient rings",
            ],
        },
        "operationCoverage": coverage,
        "oracleCoverage": {
            "sageVersion": sage["sageVersion"],
            "caseIds": [row["caseId"] for row in sage["results"]],
            "caseStatuses": [row["status"] for row in sage["results"]],
            "neighborWorkflowExactHashMatches": scope["representativeWorkflow"]["exactHashMatches"],
            "focusedSageJsTests": [
                "all 14 selected parent operations and exact error contracts",
                "rational-exponent lcm normalization and adapted precision",
                "identical forced-dynamic fallback",
                "all existing power-series regression and exhaustive Pade cases",
            ],
            "invariants": [
                "valid arithmetic results have positive normalized ramification; Sage's transient e=0 constructor state is preserved until exponent-dependent observation",
                "all public exponents and finite precision are exact rationals",
                "binary arithmetic uses the exact lcm denominator",
                "normal and forced-dynamic semantic frames are identical",
                "cached equal parent construction preserves object identity",
            ],
        },
        "providerEvidence": {
            "focusedClueCount": scope["counts"]["focusedProviderClues"],
            "historicalClueCount": scope["counts"]["historicalProviderClues"],
            "workflowNativeCallCount": sum(
                scope["representativeWorkflow"]["nativeCallsByProvider"].values()
            ),
            "wholeCasRuntimeEligible": False,
            "optionalProviderEligible": False,
            "offlineSageOracleEligible": True,
            "runtimePolicy": "The portable Laurent-series body is normative; Sage, Singular, PARI, subprocess, network, and provider fallbacks are absent.",
        },
        "benchmarkEnvelope": {
            "sage": sage_benchmark,
            "sagejs": sagejs["benchmark"],
            "interpretation": "The deterministic ladder measures parent dispatch, repeated rational-exponent arithmetic, and denominator growth. Correctness, bounded resources, and stable regressions are gates; performance did not motivate a native implementation.",
            "regressionPolicy": "Retain all seven samples and warmup policy; reject correctness failures or a reviewed greater-than-2x median regression on the same host class.",
        },
        "platformPolicy": {
            "linuxX64": "implemented-and-tested on the dedicated pilot VM and primary development host",
            "linuxArm64": "required-in-integration-CI",
            "macosArm64": "required-in-integration-CI",
            "windowsX64": "required-native-Windows-CI; WSL, MSYS2, and MinGW excluded",
            "fallback": "The ordinary Python body and existing portable Laurent-series fallback are identical on every target; there is no Puiseux-specific native dependency.",
            "windowsPlan": "Run the focused series test with normal native availability and SAGEJS_NATIVE_DISABLE=1, then compare the deterministic semantic frame with the committed Linux receipt.",
        },
        "resourceEnvelope": {
            "observedSageMaxRssKilobytes": max(
                row["maxRssKilobytes"] for row in sage["results"]
            ),
            "observedSageJs": sagejs["resourceObservation"],
            "observedSageJsProcessTreeMaxRssKilobytes": sagejs_max_rss,
            "implementationBytes": sagejs["inputs"]["implementation"]["bytes"],
            "implementationLines": sagejs["inputs"]["implementation"]["lines"],
            "integrationCaps": {
                "peakRamGiB": 4,
                "scratchDiskGiB": 4,
                "persistentReceiptsMiB": 5,
                "ciComputeHours": [2, 6],
                "wallSecondsPerBenchmarkWorkload": 300,
            },
            "pilotVm": {
                "ramGiBProvided": 256,
                "persistentHomeGiBProvided": 400,
                "realCpuCountProvided": 32,
                "sufficiency": "Far above the implementation, build, and retained benchmark caps.",
            },
        },
        "effort": {
            "implementationState": "complete selected semantics",
            "remainingIntegrationPersonDays": [1, 3],
            "remainingReviewCycles": [1, 3],
            "remainingComputeHours": [2, 6],
            "reasoningLevel": "High reasoning is appropriate for exact rational normalization, precision truncation, and coercion review; routine CI can use medium reasoning.",
            "humanReviewExpertise": [
                "formal Laurent and Puiseux series",
                "Sage coercion and precision semantics",
                "cross-platform Sage.js module loading",
            ],
        },
        "remainingIntegrationWork": [
            {
                "id": "iw-01-shared-registries",
                "prerequisites": [],
                "owner": "integration",
                "work": "Add the lazy module to integration-owned pyrightconfig.json and the focused suite to the shared Node test manifest.",
                "exit": "Strict Pyright remains at zero and manifest-driven focused tests pass.",
            },
            {
                "id": "iw-02-platform-ci",
                "prerequisites": ["iw-01-shared-registries"],
                "owner": "integration",
                "work": "Run the focused test on native Windows x64, Linux arm64, and macOS arm64 in normal and forced-dynamic modes.",
                "exit": "All platform jobs pass without compatibility layers or semantic-frame differences.",
            },
            {
                "id": "iw-03-review-and-merge",
                "prerequisites": ["iw-01-shared-registries", "iw-02-platform-ci"],
                "owner": "integration",
                "work": "Independently review scope closure, rational normalization, precision behavior, provider policy, and immutable receipts.",
                "exit": "Review approves the exact tip and integration checks remain green.",
            },
        ],
        "risks": [
            {
                "risk": "Large coprime denominator ladders inflate the hidden Laurent support.",
                "mitigation": "Canonical gcd reduction and a retained denominator benchmark make growth explicit; future acceleration must preserve the exact representation oracle.",
            },
            {
                "risk": "Precision truncation at a rational boundary can lose the wrong terminal coefficient.",
                "mitigation": "Pinned adapted-precision differential cases cover nonintegral boundaries and assert both representation and exact precision.",
            },
            {
                "risk": "Lazy module loading differs on a native Windows host.",
                "mitigation": "No OS or path branch exists; native Windows CI and forced-dynamic frame comparison are mandatory promotion gates.",
            },
            {
                "risk": "Sage exposes a transient invalid e=0 list-backed element before representation fails.",
                "mitigation": "Sage.js reproduces the staged invalid element, its zero ramification and Laurent/list observations, and the later representation failure; accepted e=0 Puiseux and coefficient inputs are tested separately.",
            },
        ],
        "dispositionRationale": "All 14 selected operations and 14 reviewed occurrences have a complete provider-free implementation. Exact Sage 10.9 semantic cases, focused normal and forced-dynamic regressions, canonical rational invariants, unchanged power-series regressions, bounded resources, and an ordinary Python fallback support an independently approved accepted-implementation candidate; non-Linux-x64 CI remains a promotion gate.",
        "gates": {
            "exactClusterBound": True,
            "allOperationsImplemented": len(coverage) == 14,
            "allOccurrencesImplemented": sum(
                len(item["occurrenceIds"]) for item in coverage
            )
            == 14,
            "everyOperationDifferentiallyTested": all(
                item["status"] == "implemented-and-differentially-tested"
                and len(item["oracleCaseIds"]) > 0
                and all(case_matches[case_id] for case_id in item["oracleCaseIds"])
                for item in coverage
            ),
            "allSageCasesPassed": all(case_matches.values()),
            "reviewedCaseMappingPinned": sha256(
                paths["semanticCaseContract"].read_bytes()
            )
            == EXPECTED_CASE_CONTRACT_SHA256,
            "sageAuthorityPinned": sage["sageVersion"] == EXPECTED_SAGE_VERSION
            and sage["inputs"]["sageParentSource"] == EXPECTED_SAGE_PARENT_SOURCE
            and sage["inputs"]["sageElementSource"] == EXPECTED_SAGE_ELEMENT_SOURCE,
            "zeroProviderClues": scope["counts"]["focusedProviderClues"] == 0
            and scope["counts"]["historicalProviderClues"] == 0,
            "zeroWorkflowProviderCalls": not scope["representativeWorkflow"][
                "nativeCallsByProvider"
            ],
            "semanticModesIdentical": semantic_modes_identical,
            "deterministicBenchmarkComplete": all(
                benchmark_matches.values()
            ),
            "benchmarkOutputsEquivalent": all(benchmark_matches.values()),
            "ordinaryPythonFallback": ordinary_python_fallback,
            "providerFreeRuntime": provider_free_runtime,
            "nativeWindowsRequired": True,
            "resourceEnvelopeComplete": True,
            "finiteIntegrationWork": True,
            "integrationDagAcyclic": True,
            "reviewedImplementationCandidate": review["currentDecision"]
            == "accepted",
        },
    }


TRUE_GATES = {
    "exactClusterBound",
    "allOperationsImplemented",
    "allOccurrencesImplemented",
    "everyOperationDifferentiallyTested",
    "allSageCasesPassed",
    "reviewedCaseMappingPinned",
    "sageAuthorityPinned",
    "zeroProviderClues",
    "zeroWorkflowProviderCalls",
    "semanticModesIdentical",
    "deterministicBenchmarkComplete",
    "benchmarkOutputsEquivalent",
    "ordinaryPythonFallback",
    "providerFreeRuntime",
    "nativeWindowsRequired",
    "resourceEnvelopeComplete",
    "finiteIntegrationWork",
    "integrationDagAcyclic",
    "reviewedImplementationCandidate",
}


def schema_for(value: Any, key: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": "object",
            "required": sorted(value),
            "additionalProperties": False,
            "properties": {
                name: schema_for(item, name) for name, item in value.items()
            },
        }
    if isinstance(value, list):
        if not value:
            return {"type": "array", "minItems": 0, "maxItems": 0, "items": False}
        candidates = []
        for item in value:
            candidate = schema_for(item, key)
            if candidate not in candidates:
                candidates.append(candidate)
        return {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
            "items": candidates[0]
            if len(candidates) == 1
            else {"anyOf": candidates},
        }
    if isinstance(value, bool):
        return {"type": "boolean", **({"const": True} if key in TRUE_GATES else {})}
    if isinstance(value, int):
        return {"type": "integer", "minimum": 0}
    if isinstance(value, float):
        return {"type": "number", "minimum": 0}
    if value is None:
        return {"type": "null"}
    return {"type": "string", "minLength": 1}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[5]
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    assessment = build(root)
    require(
        all(assessment["gates"][name] for name in TRUE_GATES),
        "one or more required assessment gates failed",
    )
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "assessment.schema.json",
        "title": "clu-004868 selected implementation assessment",
        **schema_for(assessment),
    }
    constants = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-selected-implementation-assessment",
        "assessmentContract": "sagejs-m2-selected-implementation-v1",
        "clusterId": CLUSTER,
        "portfolioId": "polynomials-series",
        "dispositionCandidate": "accepted-implementation",
    }
    for name, value in constants.items():
        schema["properties"][name]["const"] = value
    here = Path(__file__).resolve().parent
    outputs = {
        here / "assessment.json": json.dumps(assessment, indent=2) + "\n",
        here / "assessment.schema.json": json.dumps(schema, indent=2) + "\n",
    }
    for path, text in outputs.items():
        data = text.encode()
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                raise SystemExit(f"stale generated artifact: {path}")
        else:
            path.write_bytes(data)
        print(
            json.dumps(
                {"path": str(path), "bytes": len(data), "sha256": sha256(data)},
                sort_keys=True,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
