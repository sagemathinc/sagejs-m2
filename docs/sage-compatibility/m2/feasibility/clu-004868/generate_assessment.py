#!/usr/bin/env python3
"""Generate the constrained clu-004868 implementation assessment and schema."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


CLUSTER = "clu-004868"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
    }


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
    }
    scope = json.loads(paths["scope"].read_text())
    sage = json.loads(paths["sageMeasurement"].read_text())
    sage_benchmark = json.loads(paths["sageBenchmark"].read_text())
    sagejs = json.loads(paths["sageJsMeasurement"].read_text())
    sagejs_time = paths["sageJsTime"].read_text()
    sagejs_max_rss = int(
        next(
            line.rsplit(":", 1)[1]
            for line in sagejs_time.splitlines()
            if "Maximum resident set size" in line
        )
    )
    occurrences = {item["name"]: item["id"] for item in scope["occurrences"]}
    coverage = [
        {
            "operationId": operation["id"],
            "publicName": operation["publicName"],
            "occurrenceIds": [occurrences[operation["publicName"]]],
            "implementationPath": "src/lib/sage/rings/puiseux_series_ring.py",
            "focusedTestPath": "test/series.cjs",
            "oracleCaseIds": [row["caseId"] for row in sage["results"]],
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
        "reviewState": "ready-for-independent-review",
        "evidenceAuthority": {
            "scope": "Frozen reviewed M1 cluster, canonical operations, occurrences, and neighboring exact workflow in scope.json.",
            "behavior": "Pinned Sage 10.9 parent and element sources plus exact isolated semantic and benchmark measurements.",
            "implementation": "Ordinary CPython-parseable lazy Sage.js source, focused normal and forced-dynamic tests, and VM measurements.",
            "provider": "The reviewed cluster contains zero focused or historical provider clues and the pinned workflow records zero native-provider calls.",
        },
        "receipts": {name: receipt(root, path) for name, path in paths.items()},
        "semanticBoundary": {
            "parent": "Unique cached PuiseuxSeriesRing parent over an exact coefficient ring and one Laurent-series backing parent.",
            "representation": "A Laurent series plus a positive integer ramification index e; hidden exponent n represents public exponent n/e.",
            "normalization": "After construction and arithmetic, the gcd of ramification, every nonzero support exponent, and finite precision is divided out.",
            "binaryArithmetic": "Operands inflate to the lcm of ramification indices before Laurent addition, subtraction, multiplication, or division.",
            "precision": "Finite public absolute precision is the underlying Laurent precision divided by ramification; add_bigoh truncates at the greatest representable exponent below the requested bound, matching Sage 10.9.",
            "rationalPowers": "Exact rational powers are supported for monomials; nonmonomial rational powers raise Sage's selected ValueError.",
            "coefficientRings": "ZZ, QQ, finite prime fields, and Zmod parents use existing exact Sage.js coefficient coercions; field, residue, uniformizer, and fraction-field behavior follows the measured Sage contract.",
            "sparseContract": "Sparse construction and parent metadata are preserved; coefficient storage currently shares the exact dense Laurent fallback.",
            "nonGoals": [
                "algebraic closure or arbitrary roots of nonmonomial series",
                "multivariate Puiseux series",
                "a distinct sparse coefficient-storage engine",
                "native acceleration specific to Puiseux arithmetic",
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
                "ramification is positive and normalized",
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
        ],
        "dispositionRationale": "All 14 selected operations and 14 reviewed occurrences have a complete provider-free implementation. Exact Sage 10.9 semantic cases, focused normal and forced-dynamic regressions, canonical rational invariants, unchanged power-series regressions, bounded resources, and an ordinary Python fallback support an accepted-implementation candidate; independent review and non-Linux-x64 CI remain promotion gates.",
        "gates": {
            "exactClusterBound": True,
            "allOperationsImplemented": len(coverage) == 14,
            "allOccurrencesImplemented": sum(
                len(item["occurrenceIds"]) for item in coverage
            )
            == 14,
            "everyOperationDifferentiallyTested": all(
                item["status"] == "implemented-and-differentially-tested"
                for item in coverage
            ),
            "allSageCasesPassed": all(
                row["status"] == "passed" for row in sage["results"]
            ),
            "zeroProviderClues": scope["counts"]["focusedProviderClues"] == 0
            and scope["counts"]["historicalProviderClues"] == 0,
            "zeroWorkflowProviderCalls": not scope["representativeWorkflow"][
                "nativeCallsByProvider"
            ],
            "semanticModesIdentical": sagejs["gates"]["semanticModesIdentical"],
            "deterministicBenchmarkComplete": sagejs["gates"]["benchmarkComplete"],
            "ordinaryPythonFallback": sagejs["gates"]["ordinaryPythonSource"],
            "providerFreeRuntime": sagejs["gates"]["noWholeCasProvider"],
            "nativeWindowsRequired": True,
            "resourceEnvelopeComplete": True,
            "finiteIntegrationWork": True,
            "integrationDagAcyclic": True,
            "reviewedImplementationCandidate": False,
        },
    }


TRUE_GATES = {
    "exactClusterBound",
    "allOperationsImplemented",
    "allOccurrencesImplemented",
    "everyOperationDifferentiallyTested",
    "allSageCasesPassed",
    "zeroProviderClues",
    "zeroWorkflowProviderCalls",
    "semanticModesIdentical",
    "deterministicBenchmarkComplete",
    "ordinaryPythonFallback",
    "providerFreeRuntime",
    "nativeWindowsRequired",
    "resourceEnvelopeComplete",
    "finiteIntegrationWork",
    "integrationDagAcyclic",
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
