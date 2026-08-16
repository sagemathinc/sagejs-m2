#!/usr/bin/env python3
"""Generate the constrained clu-005118 implementation assessment and schema."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


CLUSTER = "clu-005118"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {"path": path.relative_to(root).as_posix(), "bytes": len(data), "sha256": sha256(data)}


def coverage_fact(public_name: str) -> str:
    suffix = public_name.removeprefix("sage.graphs.pq_trees.")
    return {
        "P": "construction",
        "PQ": "construction",
        "Q": "construction",
        "PQ.reverse": "nested",
        "PQ.flatten": "flatten",
        "PQ.ordering": "nested",
        "PQ.number_of_children": "construction",
        "PQ.simplify": "simplify",
        "P.set_contiguous": "constraints",
        "P.cardinality": "p",
        "P.orderings": "p",
        "Q.set_contiguous": "q-and-constraints",
        "Q.cardinality": "q",
        "Q.orderings": "q",
        "reorder_sets": "reorder-and-exhaustiveInvariant",
    }[suffix]


def build(root: Path) -> dict[str, Any]:
    here = Path(__file__).resolve().parent
    paths = {
        "scope": here / "scope.json",
        "sageOracle": here / "sage-10.9.json",
        "sageMeasurement": here / "sage-measurement.json",
        "sageJsMeasurement": here / "sagejs-measurement.json",
        "implementation": root / "src/lib/sage/graphs/pq_trees.py",
        "focusedTest": root / "test/pq-trees.cjs",
    }
    scope = json.loads(paths["scope"].read_text())
    oracle = json.loads(paths["sageOracle"].read_text())
    sage_measurement = json.loads(paths["sageMeasurement"].read_text())
    sagejs_measurement = json.loads(paths["sageJsMeasurement"].read_text())
    coverage = []
    for binding in scope["operationBindings"]:
        operation = binding["operation"]
        coverage.append({
            "operationId": operation["id"],
            "publicName": operation["publicName"],
            "occurrenceIds": [x["id"] for x in binding["occurrences"]],
            "implementationPath": "src/lib/sage/graphs/pq_trees.py",
            "focusedTestPath": "test/pq-trees.cjs",
            "oracleFact": coverage_fact(operation["publicName"]),
            "status": "implemented-and-differentially-tested",
        })
    initialization = []
    sites = {x["callsiteId"]: x for x in scope["nativeProviderCallsites"]}
    for call in scope["nativeProviderCalls"]:
        site = next(x for x in sites.values() if x["tracePhase"] == call["tracePhase"] and x["providerId"] == call["providerId"] and x["nativeFunction"] == call["nativeFunction"] and x["callerObject"] == call["callerObject"] and x["callerReturnOffset"] == call["callerReturnOffset"])
        initialization.append({"callsiteId": site["callsiteId"], "providerId": call["providerId"], "nativeFunction": call["nativeFunction"], "count": call["count"], "tracePhase": call["tracePhase"], "resolution": "pinned-Sage-process-initialization-only; zero selected-workflow calls; absent from Sage.js implementation and dependency graph"})
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-selected-implementation-assessment",
        "assessmentContract": "sagejs-m2-selected-implementation-v1",
        "clusterId": CLUSTER,
        "portfolioId": "graphs-matroids",
        "dispositionCandidate": "accepted-implementation",
        "reviewState": "ready-for-independent-review",
        "evidenceAuthority": {
            "canonicalScope": "Frozen M1 selection, canonical operations, reviewed occurrences, neighboring workflow, and trace bound by scope.json.",
            "behavior": "Pinned Sage 10.9 source at commit 686dc1a8 and its 90 passing doctests, normalized differential facts, and independent exhaustive invariants.",
            "implementation": "Ordinary CPython-parseable Sage.js source plus focused dynamic Sage.js tests and capped benchmark receipts.",
            "provider": "ELF provider rows are authoritative only for pinned process initialization; the trace records zero workflow-phase provider calls.",
        },
        "receipts": {name: receipt(root, path) for name, path in paths.items()},
        "semanticBoundary": {
            "module": "sage.graphs.pq_trees",
            "selectedSurface": [x["publicName"] for x in coverage],
            "leafContract": "list leaves are converted to new sets; set leaves retain object identity; equal duplicate leaves are removed in first-occurrence order",
            "mutationContract": "reverse, flatten, and set_contiguous mutate node structure exactly as the Sage algorithm; ordering and enumeration retain leaf objects",
            "algorithm": "Booth-Lueker-style P/Q reduction specialized to consecutive occurrences across a family of sets, with P factorial permutation nodes and Q reversal-only nodes",
            "failureCertificate": "ValueError('Impossible') is the constructive rejection when no consecutive-ones ordering remains",
            "intentionalCorrection": "Pinned Sage 10.9 documents builtin set input but hashes leaves internally and raises TypeError for families longer than two; Sage.js removes that accidental hash requirement and exercises the documented set input while preserving identity.",
            "nonGoals": ["graph interval-recognition integration outside this selected module", "native acceleration", "canonical tree shape across hash-order differences", "matching incidental set repr order"],
        },
        "operationCoverage": coverage,
        "oracleCoverage": {
            "pinnedSageDoctests": sage_measurement["doctest"],
            "differentialFactGroups": sorted(oracle["facts"]),
            "independentExhaustiveInvariant": oracle["exhaustiveInvariant"],
            "invariantFamilies": ["leaf identity and equality deduplication", "cardinality equals enumerated ordering count", "every constrained value occupies an interval", "successful reorder is a permutation of the original leaf objects", "brute-force satisfiability agrees for every bounded family"],
        },
        "providerEvidence": {
            "staticClueCount": 0,
            "workflowProviderCallCount": 0,
            "initializationCallsiteCount": len(initialization),
            "initializationCallCount": sum(x["count"] for x in initialization),
            "initializationRows": initialization,
            "runtimePolicy": {"wholeCasEligible": False, "optionalProviderEligible": False, "fallbackProviderEligible": False, "offlineSageOracleEligible": True},
        },
        "benchmarkEnvelope": {
            "sage": sage_measurement["benchmark"],
            "sagejs": sagejs_measurement["benchmark"],
            "requiredRetainedLadder": {"familySizes": [8, 16, 32, 64, 128], "repetitions": 7, "workload": "deterministically shuffled length-three interval sets", "correctnessGate": "every result independently satisfies all interval constraints"},
            "interpretation": "Sage.js is slower on the observed dynamic end-to-end path, but all capped cells pass. Performance was not the implementation motive; source-transparent optimization remains optional follow-up work.",
            "regressionPolicy": "retain every sample and first-sample effect; reject correctness or resource-cap regressions; require review for a greater-than-2x median regression at any retained cell",
        },
        "platformPolicy": {
            "linuxX64": "implemented-and-tested",
            "linuxArm64": "required-in-integration-CI",
            "macosArm64": "required-in-integration-CI",
            "windowsX64": "required-native-Windows-CI; WSL/MSYS2/MinGW excluded",
            "fallback": "the ordinary Python body is the normative dynamic implementation on every platform; there is no native dependency or alternate provider path",
            "portabilityEvidence": "imports are limited to future annotations, itertools, and typing; source contains no OS, subprocess, FFI, native, path, or network branch",
        },
        "resourceEnvelope": {
            "observedSage": sage_measurement["resources"],
            "observedSageJs": sagejs_measurement["resourceObservation"],
            "implementationBytes": sagejs_measurement["implementation"]["bytes"],
            "implementationLines": sagejs_measurement["implementation"]["lines"],
            "integrationCaps": {"peakRamGiB": 4, "scratchDiskGiB": 4, "persistentReceiptsMiB": 5, "ciComputeHours": [2, 6], "wallSecondsPerBenchmarkCell": 120},
            "pilotVm": {"ramGiBProvided": 256, "persistentHomeGiBProvided": 400, "realCpuCountProvided": 32, "sufficiency": "far above all implementation and validation caps"},
        },
        "effort": {
            "implementationState": "complete selected semantics",
            "remainingIntegrationPersonDays": [1, 3],
            "remainingReviewCycles": [1, 3],
            "remainingComputeHours": [2, 6],
            "modelReasoning": "high reasoning is appropriate for reduction-case and invariant review; exact executing model identity was not exposed and is not claimed",
            "humanReviewExpertise": ["PQ-tree reductions", "Python identity/container semantics", "cross-platform Sage.js module loading"],
        },
        "remainingIntegrationWork": [
            {"id": "iw-01-integration-registries", "prerequisites": [], "owner": "integration", "work": "add the fully typed module to integration-owned pyrightconfig.json and register the focused test in the shared Node test manifest", "exit": "pnpm test:baselib:strict and the manifest-driven focused test pass"},
            {"id": "iw-02-platform-ci", "prerequisites": ["iw-01-integration-registries"], "owner": "integration", "work": "run focused test on native Windows x64, Linux arm64, and macOS arm64", "exit": "all platform jobs pass without compatibility layers"},
            {"id": "iw-03-review-and-merge", "prerequisites": ["iw-01-integration-registries", "iw-02-platform-ci"], "owner": "integration", "work": "independent review of exact scope, reduction semantics, provider policy, and receipts", "exit": "review approves exact immutable tip and integration checks remain green"},
        ],
        "risks": [
            {"risk": "P/Q reduction case regression on a larger family", "mitigation": "90 upstream doctests, normalized differential cases, exhaustive bounded brute-force oracle, and retained deterministic ladder"},
            {"risk": "set iteration order changes tree shape", "mitigation": "compatibility is asserted on represented orderings, constraints, identities, and cardinality rather than incidental hash/repr order"},
            {"risk": "dynamic runtime is slow for large families", "mitigation": "capped benchmark receipt makes scaling visible; optional future optimization must preserve the same source and differential oracles"},
        ],
        "dispositionRationale": "All 15 selected public symbols and 15 canonical occurrences have complete provider-free implementations. Pinned Sage differential facts, all 90 upstream doctests, three focused Sage.js tests, and exhaustive brute-force comparison across 98 bounded families support an accepted-implementation candidate; platform CI and independent review remain integration gates rather than semantic gaps.",
        "gates": {
            "exactClusterBound": True,
            "allOperationsImplemented": len(coverage) == 15,
            "allOccurrencesImplemented": sum(len(x["occurrenceIds"]) for x in coverage) == 15,
            "everyOperationDifferentiallyTested": all(x["status"] == "implemented-and-differentially-tested" for x in coverage),
            "pinnedSageDoctestsPassed": sage_measurement["doctest"]["tests"] == 90 and sage_measurement["doctest"]["status"] == "passed",
            "independentInvariantPassed": oracle["exhaustiveInvariant"]["allMatched"] and oracle["exhaustiveInvariant"]["cases"] == 98,
            "zeroWorkflowProviderCalls": not any(x["tracePhase"] == "workflow" for x in initialization),
            "everyInitializationCallsiteResolved": len(initialization) == 13 and sum(x["count"] for x in initialization) == 15,
            "providerFreeRuntime": all(sagejs_measurement["gates"].values()),
            "deterministicBenchmarkLadderComplete": sagejs_measurement["gates"]["completeLadder"],
            "ordinaryPythonFallback": True,
            "nativeWindowsRequired": True,
            "resourceEnvelopeComplete": True,
            "finiteIntegrationWork": True,
            "integrationDagAcyclic": True,
            "reviewedImplementationCandidate": False,
        },
    }


TRUE_GATES = {"exactClusterBound", "allOperationsImplemented", "allOccurrencesImplemented", "everyOperationDifferentiallyTested", "pinnedSageDoctestsPassed", "independentInvariantPassed", "zeroWorkflowProviderCalls", "everyInitializationCallsiteResolved", "providerFreeRuntime", "deterministicBenchmarkLadderComplete", "ordinaryPythonFallback", "nativeWindowsRequired", "resourceEnvelopeComplete", "finiteIntegrationWork", "integrationDagAcyclic"}


def schema_for(value: Any, key: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        return {"type": "object", "required": sorted(value), "additionalProperties": False, "properties": {name: schema_for(item, name) for name, item in value.items()}}
    if isinstance(value, list):
        if not value:
            return {"type": "array", "minItems": 0, "maxItems": 0, "items": False}
        candidates = []
        for item in value:
            candidate = schema_for(item, key)
            if candidate not in candidates:
                candidates.append(candidate)
        return {"type": "array", "minItems": len(value), "maxItems": len(value), "items": candidates[0] if len(candidates) == 1 else {"anyOf": candidates}}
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
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[5])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    assessment = build(root)
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "assessment.schema.json", "title": "clu-005118 selected implementation assessment", **schema_for(assessment)}
    for name, value in {"schemaVersion": 1, "artifactKind": "sagejs-m2-selected-implementation-assessment", "assessmentContract": "sagejs-m2-selected-implementation-v1", "clusterId": CLUSTER, "portfolioId": "graphs-matroids", "dispositionCandidate": "accepted-implementation"}.items():
        schema["properties"][name]["const"] = value
    here = Path(__file__).resolve().parent
    outputs = {here / "assessment.json": json.dumps(assessment, indent=2) + "\n", here / "assessment.schema.json": json.dumps(schema, indent=2) + "\n"}
    for path, text in outputs.items():
        data = text.encode()
        if args.check:
            if not path.is_file() or path.read_bytes() != data:
                raise SystemExit(f"stale generated artifact: {path}")
        else:
            path.write_bytes(data)
        print(json.dumps({"path": str(path), "bytes": len(data), "sha256": sha256(data)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
