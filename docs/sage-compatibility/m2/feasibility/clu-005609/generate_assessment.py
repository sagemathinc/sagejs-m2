#!/usr/bin/env python3
"""Generate the receipt-bound assessment and its exact Draft 2020-12 schema."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent


PACKAGE_REVIEW: dict[str, dict[str, Any]] = {
    "clu-005609-wp1-extension-representation": {
        "accountingRole": "implementation",
        "requiresReceiptIds": ["receipt:scope", "receipt:semantic", "receipt:facts"],
        "benchmarkLadder": {
            "dimensions": [
                {"name": "prime-degree-precision", "values": [[2, 2, 20], [3, 3, 40], [5, 3, 80], [7, 4, 160]]}
            ],
            "fixedSeed": 560901,
            "warmupRuns": 1,
            "measuredRuns": 5,
            "metrics": ["wallNanoseconds", "cpuNanoseconds", "peakRssBytes", "outputSha256"],
        },
        "verificationPlan": {
            "independentOracle": "Pinned Sage 10.9 fixtures are generated offline; a separate ordinary-Python checker verifies every certificate without importing Sage.",
            "invariants": ["defining polynomial is monic and irreducible", "generator satisfies the defining polynomial", "coefficient lifts agree modulo p^precision"],
            "outputEquivalence": ["parent kind, prime, precision and relative degree", "canonical defining polynomial", "exact-field generator image"],
        },
        "platformPolicy": {
            "nativeWindowsX64": "required",
            "linuxX64": "required",
            "implementation": "ordinary CPython-parseable Python first",
            "nativeAcceleration": "focused FLINT primitives only after Linux and native Windows CI proof",
            "fallback": "source-identical dynamic implementation is mandatory and differentially tested",
            "forbidden": "no whole-CAS runtime, subprocess, WSL, MSYS2 or MinGW fallback",
        },
        "resourceEnvelope": {"elapsedSecondsPerLargestCase": 120, "cpuCores": 2, "rssMiB": 2048, "diskMiB": 512, "integrationPersonDays": [1, 2]},
    },
    "clu-005609-wp2-number-field-protocols": {
        "accountingRole": "implementation",
        "requiresReceiptIds": ["receipt:scope", "receipt:semantic", "receipt:facts"],
        "benchmarkLadder": {
            "dimensions": [{"name": "tower-depth-total-degree", "values": [[1, 2], [1, 8], [2, 16], [3, 32]]}],
            "fixedSeed": 560902,
            "warmupRuns": 1,
            "measuredRuns": 5,
            "metrics": ["wallNanoseconds", "cpuNanoseconds", "peakRssBytes", "outputSha256"],
        },
        "verificationPlan": {
            "independentOracle": "Pinned Sage quotient/tower fixtures plus a checker over rational polynomial arithmetic independent of the implementation protocols.",
            "invariants": ["base/fraction-field diagram commutes", "relative degree products equal total degree", "defining polynomial annihilates the generator"],
            "outputEquivalence": ["base field identity", "relative polynomial coefficients", "relative degree and normalized parent key"],
        },
        "platformPolicy": {
            "nativeWindowsX64": "required",
            "linuxX64": "required",
            "implementation": "ordinary CPython-parseable Python",
            "nativeAcceleration": "none required by this package",
            "fallback": "the ordinary-Python path is the reference and fallback",
            "forbidden": "no whole-CAS or platform shell fallback",
        },
        "resourceEnvelope": {"elapsedSecondsPerLargestCase": 60, "cpuCores": 1, "rssMiB": 1024, "diskMiB": 256, "integrationPersonDays": [1, 2]},
    },
    "clu-005609-wp3-mac-lane-valuations": {
        "accountingRole": "implementation",
        "requiresReceiptIds": ["receipt:clu-005609-wp2-number-field-protocols"],
        "benchmarkLadder": {
            "dimensions": [{"name": "polynomial-degree-key-steps", "values": [[2, 1], [4, 2], [8, 4], [16, 8]]}],
            "fixedSeed": 560903,
            "warmupRuns": 1,
            "measuredRuns": 5,
            "metrics": ["wallNanoseconds", "cpuNanoseconds", "peakRssBytes", "augmentationSteps", "certificateSha256", "outputSha256"],
        },
        "verificationPlan": {
            "independentOracle": "Pinned Sage Mac Lane results are compared with certificates checked by separate polynomial/valuation code that does not call the implementation under test.",
            "invariants": ["valuation axioms on a fixed polynomial basis", "augmentation values strictly refine", "residual factors multiply to the residual polynomial", "reported approximants are pairwise incomparable"],
            "outputEquivalence": ["augmentation chain values and slopes", "residual factor multiset", "canonical selected approximant and restriction"],
        },
        "platformPolicy": {
            "nativeWindowsX64": "required",
            "linuxX64": "required",
            "implementation": "ordinary CPython-parseable Python reference",
            "nativeAcceleration": "focused finite-field polynomial primitives may be used behind declared interfaces",
            "fallback": "correct dynamic reference executes when a focused native capability is absent",
            "forbidden": "no PARI, Singular, GAP or Maxima runtime/fallback",
        },
        "resourceEnvelope": {"elapsedSecondsPerLargestCase": 300, "cpuCores": 4, "rssMiB": 4096, "diskMiB": 1024, "integrationPersonDays": [2, 4]},
    },
    "clu-005609-wp4-ideal-selection": {
        "accountingRole": "implementation",
        "requiresReceiptIds": ["receipt:clu-005609-wp2-number-field-protocols", "receipt:clu-005609-wp3-mac-lane-valuations"],
        "benchmarkLadder": {
            "dimensions": [{"name": "field-degree-ideal-generators", "values": [[2, 1], [4, 2], [6, 2], [12, 4]]}],
            "fixedSeed": 560904,
            "warmupRuns": 1,
            "measuredRuns": 5,
            "metrics": ["wallNanoseconds", "cpuNanoseconds", "peakRssBytes", "refinementSteps", "certificateSha256", "outputSha256"],
        },
        "verificationPlan": {
            "independentOracle": "Pinned Sage ideal/valuation fixtures plus independent exact HNF, determinant/norm, membership, and certificate verification.",
            "invariants": ["HNF spans the input fractional ideal", "norm equals the certified determinant quotient", "all ideal generators have positive selected valuation", "exactly one candidate satisfies the witness"],
            "outputEquivalence": ["normalized ideal HNF and norm", "prime-above residue data", "selected valuation augmentation chain"],
        },
        "platformPolicy": {
            "nativeWindowsX64": "required",
            "linuxX64": "required",
            "implementation": "ordinary CPython-parseable Python using Sage.js-owned ideals",
            "nativeAcceleration": "eligible focused HNF/polynomial primitives only",
            "fallback": "source-owned dynamic HNF/ideal arithmetic remains correct and tested",
            "forbidden": "no PARI ideal object or whole-CAS fallback",
        },
        "resourceEnvelope": {"elapsedSecondsPerLargestCase": 300, "cpuCores": 4, "rssMiB": 8192, "diskMiB": 2048, "integrationPersonDays": [2, 4]},
    },
    "clu-005609-wp5-provider-replacements": {
        "accountingRole": "cross-cutting",
        "requiresReceiptIds": ["receipt:provider", "receipt:clu-005609-wp1-extension-representation", "receipt:clu-005609-wp3-mac-lane-valuations", "receipt:clu-005609-wp4-ideal-selection"],
        "benchmarkLadder": {
            "dimensions": [{"name": "accepted-case-repetitions", "values": [1, 10, 100, 1000]}],
            "fixedSeed": 560905,
            "warmupRuns": 1,
            "measuredRuns": 5,
            "metrics": ["wallNanoseconds", "cpuNanoseconds", "peakRssBytes", "forbiddenProviderCrossings", "outputSha256"],
        },
        "verificationPlan": {
            "independentOracle": "Sage/PARI remains offline fixture generation only; provider-free Sage.js runs are checked against immutable hashes and package certificates.",
            "invariants": ["forbidden provider crossing count is exactly zero under fail-closed collectors", "native and dynamic fallback outputs are identical", "unsupported capability injection selects the dynamic fallback"],
            "outputEquivalence": ["all package output hashes", "all certificate hashes", "error type/message fixtures at unsupported boundaries"],
        },
        "platformPolicy": {
            "nativeWindowsX64": "required with a Windows-capable fail-closed dependency audit",
            "linuxX64": "required with ELF boundary audit",
            "implementation": "Sage.js-owned algorithms with declared focused primitives",
            "nativeAcceleration": "each primitive requires Windows CI and architecture classification",
            "fallback": "forced-capability-off tests must execute the correct dynamic path",
            "forbidden": "PARI, Singular, GAP and Maxima are forbidden as runtime, optional provider, test dependency or fallback",
        },
        "resourceEnvelope": {"elapsedSecondsPerLargestCase": 600, "cpuCores": 8, "rssMiB": 8192, "diskMiB": 4096, "integrationPersonDays": [2, 4]},
    },
    "clu-005609-wp6-acceptance": {
        "accountingRole": "integration",
        "requiresReceiptIds": ["receipt:clu-005609-wp1-extension-representation", "receipt:clu-005609-wp2-number-field-protocols", "receipt:clu-005609-wp3-mac-lane-valuations", "receipt:clu-005609-wp4-ideal-selection", "receipt:clu-005609-wp5-provider-replacements"],
        "benchmarkLadder": {
            "dimensions": [{"name": "corpus-cases", "values": [1, 5, 23, 100]}],
            "fixedSeed": 560906,
            "warmupRuns": 1,
            "measuredRuns": 5,
            "metrics": ["wallNanoseconds", "cpuNanoseconds", "peakRssBytes", "evidenceBytes", "outputSha256"],
        },
        "verificationPlan": {
            "independentOracle": "Frozen Sage 10.9 fixture corpus, independently checked certificates, and randomized cases from a fixed published seed.",
            "invariants": ["all 23 selected occurrences retain coverage", "malformed certificates fail closed", "provider audit is clean", "dynamic and compiled modes agree"],
            "outputEquivalence": ["canonical repr and parent identity", "exact polynomial/ideal/valuation data", "documented errors and coercion decisions"],
        },
        "platformPolicy": {
            "nativeWindowsX64": "required acceptance receipt on a native runner",
            "linuxX64": "required acceptance receipt",
            "implementation": "same source and fixture corpus on every platform",
            "nativeAcceleration": "compiled mode is additional evidence, never the only correct mode",
            "fallback": "capability-off dynamic receipt required on every supported platform",
            "forbidden": "no WSL/MSYS2/MinGW or whole-CAS substitution for native Windows evidence",
        },
        "resourceEnvelope": {"elapsedSecondsPerLargestCase": 900, "cpuCores": 8, "rssMiB": 12288, "diskMiB": 8192, "integrationPersonDays": [3, 5]},
    },
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    return {"path": name, "bytes": path.stat().st_size, "sha256": digest(path)}


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def critical_path(packages: list[dict[str, Any]], bound: str) -> tuple[int, list[str]]:
    by_id = {package["id"]: package for package in packages}
    if len(by_id) != len(packages):
        raise RuntimeError("duplicate work-package id")
    visiting: set[str] = set()
    memo: dict[str, tuple[int, list[str]]] = {}

    def visit(package_id: str) -> tuple[int, list[str]]:
        if package_id in memo:
            return memo[package_id]
        if package_id in visiting:
            raise RuntimeError(f"cyclic work-package dependency at {package_id}")
        if package_id not in by_id:
            raise RuntimeError(f"unknown work-package dependency {package_id}")
        visiting.add(package_id)
        package = by_id[package_id]
        predecessor = (0, [])
        for dependency in package["dependsOn"]:
            candidate = visit(dependency)
            if candidate[0] > predecessor[0]:
                predecessor = candidate
        visiting.remove(package_id)
        value = (
            predecessor[0] + package["estimateImplementerDays"][bound],
            [*predecessor[1], package_id],
        )
        memo[package_id] = value
        return value

    return max((visit(package_id) for package_id in by_id), key=lambda row: row[0])


def derive_gates(
    result: dict[str, Any],
    scope: dict[str, Any],
    measurement: dict[str, Any],
    providers: dict[str, Any],
    facts: dict[str, Any],
    review: dict[str, Any],
) -> dict[str, bool]:
    operation_ids = {row["id"] for row in scope["operations"]}
    occurrence_ids = {
        occurrence["id"]
        for operation in scope["operations"]
        for occurrence in operation["occurrences"]
    }
    authoritative_ids = {
        row["id"] for row in scope["authoritativeOccurrenceBindings"]
    }
    semantic_statuses = {row["caseId"]: row["status"] for row in measurement["results"]}
    package_ids = {row["id"] for row in result["workPackages"]}
    dependencies_closed = all(
        set(row["dependsOn"]).issubset(package_ids) for row in result["workPackages"]
    )
    low_path = critical_path(result["workPackages"], "low")
    high_path = critical_path(result["workPackages"], "high")
    forecast = result["effort"]["forecastCriticalPathImplementerDays"]
    derived_total = {
        bound: sum(
            package["estimateImplementerDays"][bound]
            for package in result["workPackages"]
        )
        for bound in ("low", "high")
    }
    facts_inputs = facts["inputs"]
    inputs_current = all(
        facts_inputs[key]["sha256"] == digest(HERE / facts_inputs[key]["path"])
        for key in ("scope", "semantic", "providers", "operationFrame", "scopeGenerator", "semanticCollector", "providerCollector", "probe")
    )
    semantic_runner_bound = measurement["inputs"].get("runnerSha256") == digest(
        HERE / "run_capped_probes.py"
    )
    provider_runner_bound = providers["inputs"].get("runnerSha256") == digest(
        HERE / "run_provider_probes.py"
    )
    return {
        "exactClusterBound": scope["clusterId"] == "clu-005609" and len(operation_ids) == 5,
        "allOperationsAccounted": operation_ids
        == {
            operation
            for package in result["workPackages"]
            if package["accountingRole"] == "implementation"
            for operation in package["operations"]
        },
        "allOccurrencesAccounted": len(occurrence_ids) == 23
        and occurrence_ids == authoritative_ids,
        "everyHistoricalClueResolved": scope["counts"]["historicalProviderClues"]
        == len(scope["historicalProviderClueResolutions"]),
        "concreteMeasuredBlocker": len(result["measuredBlockers"]) >= 4
        and semantic_statuses.get("representative-baseline") == "passed"
        and semantic_statuses.get("boundary-profile-full") == "hard-timeout",
        "compatibilityGapPreserved": result["compatibilityGap"]["status"]
        == "preserved-not-implemented",
        "finiteWorkPackages": dependencies_closed
        and forecast == {"low": low_path[0], "high": high_path[0]}
        and result["effort"]["derivedTotalImplementerDays"] == derived_total
        and all(
            row["estimateImplementerDays"]["low"] > 0
            and row["estimateImplementerDays"]["high"]
            >= row["estimateImplementerDays"]["low"]
            and row["benchmarkLadder"]["dimensions"]
            and row["verificationPlan"]["invariants"]
            for row in result["workPackages"]
        ),
        "forbiddenWholeCasRejected": set(result["providerPolicy"]["forbiddenWholeCas"])
        == {"pari", "singular", "gap", "maxima"}
        and result["providerPolicy"]["runtimeDecision"]
        == "reject-all-forbidden-whole-cas-dependencies"
        and facts["providerCollectorFacts"]["coveredCaseTotals"]["pari"] == 3538,
        "deterministicEvidenceValidated": inputs_current
        and semantic_runner_bound
        and provider_runner_bound
        and len(facts["staticFrame"]["occurrenceIds"]) == 23,
        "reviewedDispositionCandidate": review["currentDecision"] == "accepted",
    }


def exact_schema(value: Any) -> dict[str, Any]:
    """Return a closed schema whose leaves are the reviewed values."""
    if isinstance(value, dict):
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(value),
            "properties": {key: exact_schema(item) for key, item in value.items()},
        }
    if isinstance(value, list):
        schema = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
        }
        if value:
            schema["prefixItems"] = [exact_schema(item) for item in value]
        return schema
    return {"const": value}


def generate() -> dict[str, Any]:
    result = load("assessment-source.json")
    scope = load("scope.json")
    measurement = load("measurement.json")
    providers = load("provider-measurement.json")
    facts = load("evidence-facts.json")
    review = load("review-receipt.json")
    result["reviewState"] = (
        "independently-reviewed-awaiting-integration"
        if review["currentDecision"] == "accepted"
        else "lane-remediated-awaiting-same-reviewer"
    )
    result["scopeReceipt"] = {**receipt("scope.json"), "operations": 5, "occurrences": 23, "historicalProviderClues": 0, "focusedGmpClues": 4}
    result["measurementReceipt"] = {
        "semantic": {**receipt("measurement.json"), "cases": 8, "passed": 7, "expectedHardTimeouts": 1},
        "providers": {**receipt("provider-measurement.json"), "cases": 5, "coveredCaseCalls": {"pari": 3538, "gap": 0, "singular": 0}, "uncoveredProviders": ["maxima"]},
        "facts": receipt("evidence-facts.json"),
        "review": receipt("review-receipt.json"),
    }
    result["evidenceAuthority"]["gateDerivation"] = {
        "generator": "generate_assessment.py derive_gates()",
        "reviewReceipt": "review-receipt.json",
        "reviewDecision": review["currentDecision"],
        "rule": "nine evidence gates are computed from checked artifacts; reviewedDispositionCandidate additionally requires an accepted independent-review receipt",
    }
    result["providerPolicy"]["collectorQualification"] = {
        "coveredZeroClaims": ["gap", "singular"],
        "uncoveredNoZeroClaim": ["maxima"],
        "authority": "evidence-facts.json providerCollectorFacts; null means unmeasured",
    }
    provider_case_index = {
        case_id: index
        for index, case_id in enumerate(
            ["representative-baseline", "normalize-number-field", "factory-prime", "factory-valuation", "factory-ideal"]
        )
    }
    for resolution in result["historicalProviderResolution"]:
        resolution["providerFactReceipt"] = {
            "path": "evidence-facts.json",
            "caseId": resolution["caseId"],
            "factPointer": f"/providerCollectorFacts/caseFacts/{provider_case_index[resolution['caseId']]}",
            "zeroQualification": (
                "covered-zero" if resolution["nativeCalls"] == 0 else "covered-positive"
            ),
    }
    for package in result["workPackages"]:
        package_review = PACKAGE_REVIEW[package["id"]]
        package.update(package_review)
        package["acceptanceReceiptId"] = f"receipt:{package['id']}"
        package["acceptanceReceiptContract"] = {
            "artifactKind": "sagejs-m2-work-package-acceptance",
            "requiredFields": ["packageId", "sourceCommit", "fixtureSha256", "certificateSha256", "benchmarkReceiptSha256", "platformReceipts", "providerAuditSha256"],
            "status": "required-not-produced",
        }
    result["resourceObservations"]["planningEnvelope"] = {
        "maximumElapsedSecondsPerCase": 900,
        "maximumCpuCores": 8,
        "maximumRssMiB": 12288,
        "maximumDiskMiB": 8192,
        "integrationPersonDays": [3, 5],
        "modelEffort": "GPT-5-class high-reasoning implementation plus two independent review cycles per acceptance receipt",
    }
    result["effort"].update({
        "studyElapsedImplementerMinutes": 72,
        "integrationPersonDays": [3, 5],
        "independentReviewCyclesRequired": 2,
        "measurementReproductionModelEffort": "mechanical scripts; no model judgment required",
    })
    low_path = critical_path(result["workPackages"], "low")
    high_path = critical_path(result["workPackages"], "high")
    result["effort"]["derivedCriticalPath"] = {
        "lowPersonDays": low_path[0],
        "highPersonDays": high_path[0],
        "lowPathPackageIds": low_path[1],
        "highPathPackageIds": high_path[1],
    }
    result["effort"]["derivedTotalImplementerDays"] = {
        bound: sum(
            package["estimateImplementerDays"][bound]
            for package in result["workPackages"]
        )
        for bound in ("low", "high")
    }
    result["gates"] = derive_gates(
        result, scope, measurement, providers, facts, review
    )
    if not all(
        value
        for name, value in result["gates"].items()
        if name != "reviewedDispositionCandidate"
    ):
        failed = [name for name, value in result["gates"].items() if not value]
        raise RuntimeError(f"derived feasibility gates failed: {failed}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment = generate()
    schema = exact_schema(assessment)
    schema.update({
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "sagejs-m2-bounded-feasibility-clu-005609-v1",
        "title": "Exact reviewed bounded-feasibility assessment for clu-005609",
    })
    outputs = {
        HERE / "assessment.json": json.dumps(assessment, indent=2) + "\n",
        HERE / "assessment.schema.json": json.dumps(schema, indent=2) + "\n",
    }
    if args.check:
        stale = [str(path) for path, text in outputs.items() if not path.is_file() or path.read_text(encoding="utf-8") != text]
        if stale:
            raise SystemExit("stale generated assessment artifacts: " + ", ".join(stale))
    else:
        for path, text in outputs.items():
            path.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
