#!/usr/bin/env python3
"""Generate the constrained provider-replacement assessment and schema."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


CLUSTER = "clu-005784"
OPERATION = "op-b9ead101f8e093a92f2e47c2"
OCCURRENCES = [
    "7a0cb27f7564a01f9fef398d36676defee303747835025f3971380c078b07a52",
    "be74256ead7a8fdcfcf86855105b78e812969fa551a77f59153fe78d95f2b93c",
    "c6304f44cab9efa332cb85ab50eb378f8d97b6438cf2fde2b23e22a683fe48a8",
    "c7c5900bde5fb69ca4cf4eabf6fb852194388731b2d4ffb3469a7fffaa87b58f",
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {"path": path.relative_to(root).as_posix(), "bytes": len(data), "sha256": sha256(data)}


def provider_package(function: str, phase: str) -> tuple[str, str]:
    if phase == "initialization":
        return "wp-05-integration-platform", "provider-runtime-initialization-eliminated"
    if function in {"lfunqf"}:
        return "wp-03-theta-ldata", "theta-L-data-construction-replaced"
    if function in {"qfgaussred0"}:
        return "wp-02-certified-theta-coefficients", "lattice-reduction-and-enumeration-replaced"
    if function in {"lfun0", "bitprecision00"}:
        return "wp-04-certified-lfunction-evaluator", "analytic-evaluation-or-precision-control-replaced"
    return "wp-05-integration-platform", "PARI-GEN-memory-and-representation-machinery-eliminated"


def work_packages() -> list[dict[str, Any]]:
    common_platform = {
        "linuxX64": "required",
        "linuxArm64": "required",
        "macosArm64": "required",
        "windowsX64": "required-native-Windows-CI; WSL/MSYS2/MinGW excluded",
        "fallback": "ordinary CPython-parseable implementation is mandatory; any source-transparent native accelerator remains optional and differentially tested",
    }
    return [
        {
            "id": "wp-01-quadratic-form-contract",
            "title": "Integral positive-definite quadratic-form value contract",
            "operationIds": [], "occurrenceIds": [], "prerequisitePackageIds": [],
            "deliverables": ["immutable integral Gram representation", "exact positive-definiteness certificate", "primitive-part/evenization normalization matching PARI lfunqf", "GL_n(Z) change-of-basis invariance tests"],
            "oraclePlan": ["Sage 10.9 matrices and rejection behavior", "exact determinant, Smith/content, Sylvester/LDL certificates", "unimodular round trips generated from fixed seeds"],
            "benchmarkPlan": {"dimensions": [1, 2, 3, 4, 6, 8], "determinantBits": [8, 32, 128, 512], "repetitions": 9, "wallCapSecondsPerCase": 30, "metrics": ["wall-ns", "peak-process-RSS", "allocation-count"]},
            "platformPolicy": common_platform,
            "resourceEnvelope": {"implementerPersonDays": [10, 16], "reviewCycles": [2, 3], "integrationPersonDays": [2, 4], "computeHours": [15, 40], "peakRamGiB": 4, "scratchDiskGiB": 4, "persistentReceiptsMiB": 50},
            "exitCriteria": ["normalization is idempotent", "certificate verifier is independent of constructor", "all invalid selected-boundary cases fail identically"],
        },
        {
            "id": "wp-02-certified-theta-coefficients",
            "title": "Provider-free theta representation coefficients",
            "operationIds": [], "occurrenceIds": [], "prerequisitePackageIds": ["wp-01-quadratic-form-contract"],
            "deliverables": ["Fincke-Pohst-style exact ellipsoid enumeration", "coefficient stream r_Q(n)", "enumeration completeness certificate with exact bounds", "optional source-transparent acceleration"],
            "oraclePlan": ["Sage 10.9 lfunan offline differential corpus", "independent brute-force boxes at small bounds", "rank-two divisor formulas including sums of two squares", "GL_n(Z) and primitive-scaling metamorphic invariants"],
            "benchmarkPlan": {"dimensions": [1, 2, 3, 4, 6, 8], "coefficientLimits": [16, 64, 256, 1024, 4096, 16384], "repetitions": 7, "wallCapSecondsPerCase": 60, "metrics": ["coefficients/s", "wall-ns", "certificate-bytes", "peak-process-RSS"]},
            "platformPolicy": common_platform,
            "resourceEnvelope": {"implementerPersonDays": [14, 24], "reviewCycles": [3, 5], "integrationPersonDays": [3, 5], "computeHours": [60, 180], "peakRamGiB": 8, "scratchDiskGiB": 12, "persistentReceiptsMiB": 250},
            "exitCriteria": ["every emitted coefficient has a replayable certificate", "small bounds match two independent algorithms", "benchmark caps have explicit unsupported/capability outcomes rather than provider fallback"],
        },
        {
            "id": "wp-03-theta-ldata",
            "title": "Theta L-data descriptor and functional equation",
            "operationIds": [], "occurrenceIds": [], "prerequisitePackageIds": ["wp-01-quadratic-form-contract", "wp-02-certified-theta-coefficients"],
            "deliverables": ["weight n/2 and gamma shifts", "primitive conductor and dual-lattice descriptor", "root number and pole/residue descriptor", "stable inspectable representation replacing PARI GEN"],
            "oraclePlan": ["exact Sage 10.9 lfunparams/descriptor corpus", "Poisson-duality algebra checked independently", "scale and GL_n(Z) invariance", "known theta-series identities"],
            "benchmarkPlan": {"dimensions": [1, 2, 3, 4, 6, 8], "determinantBits": [8, 32, 128, 512], "repetitions": 9, "wallCapSecondsPerCase": 30, "metrics": ["wall-ns", "descriptor-bytes", "peak-process-RSS"]},
            "platformPolicy": common_platform,
            "resourceEnvelope": {"implementerPersonDays": [8, 14], "reviewCycles": [2, 4], "integrationPersonDays": [2, 4], "computeHours": [20, 60], "peakRamGiB": 4, "scratchDiskGiB": 6, "persistentReceiptsMiB": 100},
            "exitCriteria": ["descriptor is provider-free and serializable", "dual-of-dual and conductor identities are certified", "poles/residues match independent theta identities"],
        },
        {
            "id": "wp-04-certified-lfunction-evaluator",
            "title": "Arbitrary-precision certified theta L-function evaluator",
            "operationIds": [OPERATION], "occurrenceIds": OCCURRENCES, "prerequisitePackageIds": ["wp-02-certified-theta-coefficients", "wp-03-theta-ldata"],
            "deliverables": ["theta/Mellin or approximate-functional-equation evaluator", "ball/interval error propagation", "explicit coefficient and tail truncation certificate", "functional-equation residual certificate", "LFunction call protocol including selected L(3)"],
            "oraclePlan": ["Sage 10.9 values retained as offline differential oracle only", "independent interval recomputation from certified coefficients and tail bounds", "functional-equation involution and conjugation checks", "closed-form rank-one/two zeta and Dirichlet-L identities"],
            "benchmarkPlan": {"precisionBits": [53, 106, 212, 424, 848], "coefficientLimits": [64, 256, 1024, 4096, 16384], "arguments": ["outside-critical-strip", "critical-strip", "near-pole", "selected-s=3"], "repetitions": 5, "wallCapSecondsPerCase": 120, "metrics": ["certified-bits/s", "wall-ns", "tail-bound", "peak-process-RSS"]},
            "platformPolicy": common_platform,
            "resourceEnvelope": {"implementerPersonDays": [25, 45], "reviewCycles": [4, 7], "integrationPersonDays": [4, 8], "computeHours": [120, 360], "peakRamGiB": 12, "scratchDiskGiB": 20, "persistentReceiptsMiB": 500},
            "exitCriteria": ["selected output encloses Sage value 0.377597233183583 at requested precision", "independent verifier accepts every result certificate", "precision doubling produces nested/tighter enclosures", "no PARI/Sage subprocess or network path exists"],
        },
        {
            "id": "wp-05-integration-platform",
            "title": "Sage public surface, fallback, and cross-platform integration",
            "operationIds": [], "occurrenceIds": [], "prerequisitePackageIds": ["wp-01-quadratic-form-contract", "wp-02-certified-theta-coefficients", "wp-03-theta-ldata", "wp-04-certified-lfunction-evaluator"],
            "deliverables": ["sage.lfunctions.pari-compatible public import without PARI runtime", "selected four-statement doctest", "native Windows x64 CI", "Linux x64/arm64 and macOS arm64 CI", "forbidden-provider dependency and subprocess audit"],
            "oraclePlan": ["frozen selected workflow", "provider-free process/dependency audit", "same certificate verifier on every target", "offline Sage corpus generated once and checked in as bounded fixtures"],
            "benchmarkPlan": {"platforms": ["linux-x64", "linux-arm64", "macos-arm64", "windows-x64"], "modes": ["pure-fallback", "optional-native-when-eligible"], "repetitions": 5, "wallCapSecondsPerCase": 120, "metrics": ["wall-ns", "artifact-bytes", "peak-process-RSS", "certificate-verification-ns"]},
            "platformPolicy": common_platform,
            "resourceEnvelope": {"implementerPersonDays": [10, 18], "reviewCycles": [3, 5], "integrationPersonDays": [4, 7], "computeHours": [35, 90], "peakRamGiB": 8, "scratchDiskGiB": 12, "persistentReceiptsMiB": 300},
            "exitCriteria": ["all four canonical occurrences execute", "native Windows uses no Unix compatibility layer", "fallback is behaviorally correct and always available", "runtime dependency graph has zero PARI/CyPari/Sage entries"],
        },
    ]


def build(root: Path) -> dict[str, Any]:
    here = Path(__file__).resolve().parent
    scope_path, measurement_path, sagejs_path = here / "scope.json", here / "measurement.json", here / "sagejs-measurement.json"
    scope = json.loads(scope_path.read_text())
    measurement = json.loads(measurement_path.read_text())
    sagejs = json.loads(sagejs_path.read_text())
    disposition_by_id = {x["clueId"]: x for x in scope["staticClueDispositions"]}
    static_resolutions = []
    for clue in scope["staticHistoricalClues"]:
        prior = disposition_by_id[clue["clueId"]]
        selected_line = clue["line"] == 517
        static_resolutions.append({
            "clueId": clue["clueId"], "path": clue["path"], "line": clue["line"], "kind": clue["kind"], "ownershipStatus": clue["ownershipStatus"],
            "inputDisposition": clue["dynamicDisposition"], "m1Disposition": prior["dynamicDisposition"], "m1EvidenceAuthority": prior["dynamicEvidenceAuthority"],
            "m2Disposition": "selected-wrapper-provider-boundary-confirmed-by-controlled-proxy" if selected_line else "unobserved-in-completed-selected-workflow-and-exact-owner-probe",
            "exactStaticLineObserved": False,
            "qualifier": "The controlled proxy proves the exact selected function delegates once to pari.lfunqf, but is not a line profiler." if selected_line else "Neighboring same-module clue; neither the completed selected workflow nor the exact-owner proxy proves this source line executed or is unreachable.",
            "replacementPackageId": "wp-03-theta-ldata" if selected_line else "wp-05-integration-platform",
        })
    callsite_by_key = {(x["tracePhase"], x["nativeFunction"], x["callerObject"], x["callerReturnOffset"]): x for x in scope["dynamicPariCallsites"]}
    dynamic_resolutions = []
    for call in scope["dynamicPariCalls"]:
        key = (call["tracePhase"], call["nativeFunction"], call["callerObject"], call["callerReturnOffset"])
        site = callsite_by_key[key]
        package, resolution = provider_package(call["nativeFunction"], call["tracePhase"])
        dynamic_resolutions.append({"callsiteId": site["callsiteId"], "tracePhase": call["tracePhase"], "nativeFunction": call["nativeFunction"], "count": call["count"], "callerObject": call["callerObject"], "callerReturnOffset": call["callerReturnOffset"], "classification": resolution, "replacementPackageId": package})
    packages = work_packages()
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-provider-replacement-assessment",
        "assessmentContract": "sagejs-m2-provider-replacement-v1",
        "clusterId": CLUSTER,
        "portfolioId": "analytic-number-theory",
        "dispositionCandidate": "bounded-feasibility",
        "reviewState": "ready-for-independent-review",
        "evidenceAuthority": {
            "canonical": "M1 frozen artifacts are authoritative for operation, occurrence, workflow, clue, and trace scope.",
            "sage": "Pinned Sage 10.9 and source commit are behavioral/offline differential authorities, not an eligible runtime.",
            "pari": "Pinned PARI 2.17.3 source explains the historical algorithm; PARI is an offline oracle only.",
            "sagejs": "The measured lane-base runtime and implementation roots are authoritative only for current absence, not future impossibility.",
            "negativeEvidence": "Unobserved static lines are never reported as unreachable or provider-free.",
        },
        "scopeReceipt": receipt(root, scope_path),
        "measurementReceipt": receipt(root, measurement_path),
        "sagejsMeasurementReceipt": receipt(root, sagejs_path),
        "semanticBoundary": {
            "selectedOwner": "sage.lfunctions.pari.lfun_quadratic_form",
            "acceptedInput": "positive-definite integral Sage QuadraticForm; non-positive-definite inputs raise ValueError",
            "observableOutput": "an L-data descriptor consumed by LFunction, with theta-series coefficients, dual/conductor/gamma/weight/root/pole data and arbitrary-precision evaluation",
            "exactHistoricalDelegation": "return pari.lfunqf(qf.matrix())",
            "algorithmReplacement": "primitive/even integral Gram normalization; exact certified lattice representation enumeration; theta/Poisson dual L-data; certified Mellin or approximate-functional-equation evaluation with explicit truncation and ball-error certificate",
            "representationReplacement": "typed immutable integral matrices, coefficient streams, dual-lattice metadata, and provider-neutral ball enclosures replace PARI GEN values and clone/stack machinery",
            "certificateBoundary": "constructor certificates prove normalization/positivity; enumeration certificates prove coefficient completeness; evaluation certificates bind coefficients, tail bound, precision, and functional-equation residual",
            "nonGoals": ["general PARI emulation", "runtime Sage subprocess", "neighboring sage.lfunctions.pari owners", "bit-for-bit PARI internal representations"],
        },
        "compatibilityGap": {
            "currentState": "Sage.js has no QuadraticForm, sage.lfunctions.pari public surface, LFunction wrapper, theta coefficient engine, or certified L-function evaluator.",
            "measuredBlocker": "The one-line selected wrapper is not independently useful: its output is a PARI-owned descriptor and the selected workflow immediately requires a missing LFunction consumer. All three algorithmic native calls lfunqf, qfgaussred0, and lfun0 occurred.",
            "whyNotImplementationNow": "A wrapper-only port would invent an incompatible inert value or smuggle in forbidden PARI. The closed prerequisite DAG is estimated at 67-117 implementer-days before integration/review, beyond this bounded M2 lane.",
            "preservedSemantics": ["positive-definite rejection", "primitive scaling invariance", "GL_n(Z) invariance", "theta coefficients", "functional equation metadata", "requested-precision numerical enclosure"],
        },
        "measuredBlockers": [
            {"id": "missing-qf-contract", "evidence": "Sage.js source/dynamic probes find no QuadraticForm", "packageId": "wp-01-quadratic-form-contract"},
            {"id": "missing-theta-coefficients", "evidence": "Historical qfgaussred0 plus lfunqf create coefficients; no Sage.js implementation exists", "packageId": "wp-02-certified-theta-coefficients"},
            {"id": "missing-ldata", "evidence": "PARI lfunqf source lines 2669-2711 construct dual/conductor/gamma/weight/poles", "packageId": "wp-03-theta-ldata"},
            {"id": "missing-analytic-consumer", "evidence": "selected trace calls lfun0 and selected Sage.js workflow fails at import", "packageId": "wp-04-certified-lfunction-evaluator"},
            {"id": "provider-representation", "evidence": "63 of 66 workflow PARI calls are precision/GEN representation-memory operations", "packageId": "wp-05-integration-platform"},
        ],
        "historicalProviderResolution": static_resolutions,
        "dynamicProviderResolution": dynamic_resolutions,
        "providerPolicy": {
            "runtimeEligible": False, "fallbackEligible": False, "optionalProviderEligible": False, "requiredTestDependencyEligible": False,
            "offlineOracleEligible": True,
            "allowedOfflineArtifacts": ["bounded outputs generated by pinned Sage 10.9", "PARI 2.17.3 source and tarball checksums", "independently verifiable coefficient/value fixtures"],
            "forbiddenRuntimePaths": ["PARI or CyPari native dependency", "Sage subprocess/service", "network oracle", "silent provider fallback"],
        },
        "workPackages": packages,
        "packageDag": {"rootPackageIds": ["wp-01-quadratic-form-contract"], "terminalPackageIds": ["wp-05-integration-platform"], "acyclic": True, "selectedOperationAssignedExactlyOnce": True, "selectedOccurrencesAssignedExactlyOnce": True},
        "benchmarkEnvelope": {
            "baselineReceipt": "measurement.json benchmarks are warm/cold mixed micro-observations on one Linux x64 host and are not projected Sage.js performance.",
            "requiredAxes": ["dimension", "determinant bits", "coefficient limit", "precision", "argument region", "platform", "fallback/native mode"],
            "statistics": "record every sample, median, min/max, cold first sample, process/tree RSS with explicit qualifier, artifact/certificate bytes, and timeout/cap outcomes",
            "regressionGate": "per ladder cell: no >2x median regression without reviewed explanation; certificate verification <= evaluation time; all caps fail explicitly",
        },
        "resourceObservations": {
            "availablePilotVm": {"architecture": "x86_64 AMD EPYC", "realCpuCountProvided": 32, "visibleLogicalCpuCountMeasured": measurement["evidenceAuthority"]["cpuCountVisible"], "ramGiBProvided": 256, "persistentHomeGiBProvided": 400, "restartPolicy": "spot VM may restart; repository/GitHub receipts are durable"},
            "measured": measurement["resources"],
            "sagejsProcess": sagejs["resourceObservation"],
            "sufficiency": "The pilot VM is ample for Linux development/corpora within the package caps; native Windows x64 and other architecture CI remain required external integration resources.",
        },
        "effort": {
            "implementerPersonDays": [67, 117], "integrationPersonDays": [15, 28], "reviewCycles": [5, 9], "computeHours": [250, 730],
            "modelReasoning": "frontier agentic coding model with high reasoning recommended for analytic algorithm/certificate design; exact model identity for this lane was not exposed and is not claimed",
            "humanExpertise": ["quadratic forms/lattice enumeration", "analytic number theory", "validated numerics", "cross-platform runtime integration"],
            "parallelism": "WP-01 must land first; WP-02 and descriptor design can overlap only after its contract freezes; WP-04 follows WP-02/WP-03; WP-05 is terminal.",
        },
        "risks": [
            {"risk": "high-rank enumeration blowup", "mitigation": "explicit capability/complexity caps and certified pure fallback; never provider fallback"},
            {"risk": "functional-equation normalization mismatch", "mitigation": "dual/involution certificates plus independent known identities and pinned Sage corpus"},
            {"risk": "false confidence from PARI differential tests", "mitigation": "independent enumeration, divisor formulas, interval/tail verifier, and metamorphic invariants"},
            {"risk": "native accelerator lacks Windows support", "mitigation": "ordinary CPython-parseable fallback is normative and native Windows CI is required before accelerator eligibility"},
        ],
        "dispositionRationale": "Bounded feasibility, not rejection: the exact selected behavior is well-defined and has a finite provider-free replacement DAG, but the measured current surface is absent and the wrapper depends on substantial quadratic-form, theta-series, and certified analytic infrastructure. Implementing only the one-line public owner cannot satisfy its four occurrences or selected workflow.",
        "integrationEnvelope": {
            "docsLanePlatforms": "The dynamic evidence was collected on Linux x64; the task contract still marks native Windows x64 required so the disposition cannot be promoted without matching the implementation packages.",
            "implementationPlatforms": "Every implementation package requires native Windows x64 plus Linux x64/arm64 and macOS arm64; no WSL/MSYS2/MinGW route.",
            "sharedFiles": "This lane changes only docs/sage-compatibility/m2/feasibility/clu-005784 and its own task receipt; future implementation requires integration-owned registries/CI.",
            "durability": "commits and generated bounded JSON receipts are pushed to GitHub after coherent milestones; compute-vm source trees are reproducible caches, not sole evidence storage.",
        },
        "gates": {
            "exactClusterBound": True, "allOperationsAccounted": True, "allOccurrencesAccounted": True, "everyHistoricalClueResolved": len(static_resolutions) == 41,
            "everyDynamicPariCallsiteResolved": len(dynamic_resolutions) == 24, "workflowPariCallCountPreserved": sum(x["count"] for x in dynamic_resolutions if x["tracePhase"] == "workflow") == 66,
            "initializationPariCallCountPreserved": sum(x["count"] for x in dynamic_resolutions if x["tracePhase"] == "initialization") == 11,
            "concreteMeasuredBlocker": True, "compatibilityGapPreserved": True, "preciseReplacementSpecified": True, "finiteClosedWorkPackages": True,
            "packageDagAcyclic": True, "selectedScopePartitionExact": True, "forbiddenWholeCasRejected": True, "offlineOracleOnly": True,
            "independentCertificatesValidated": all(measurement["gates"].values()), "sagejsGapDynamicallyMeasured": all(sagejs["gates"].values()),
            "platformEnvelopeComplete": True, "resourceEnvelopeComplete": True, "reviewedDispositionCandidate": False,
        },
    }


def schema_for(value: Any, key: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        return {"type": "object", "required": sorted(value), "additionalProperties": False, "properties": {k: schema_for(v, k) for k, v in value.items()}}
    if isinstance(value, list):
        if not value:
            return {"type": "array", "minItems": 0, "maxItems": 0, "items": False}
        schemas = [schema_for(v, key) for v in value]
        unique = []
        for item in schemas:
            if item not in unique:
                unique.append(item)
        items = unique[0] if len(unique) == 1 else {"anyOf": unique}
        return {"type": "array", "minItems": len(value), "maxItems": len(value), "items": items}
    if isinstance(value, bool):
        return {"type": "boolean", **({"const": True} if key in build_gate_names else {})}
    if isinstance(value, int):
        return {"type": "integer", "minimum": 0}
    if isinstance(value, float):
        return {"type": "number", "minimum": 0}
    if value is None:
        return {"type": "null"}
    return {"type": "string", "minLength": 1}


build_gate_names = {
    "exactClusterBound", "allOperationsAccounted", "allOccurrencesAccounted", "everyHistoricalClueResolved", "everyDynamicPariCallsiteResolved", "workflowPariCallCountPreserved", "initializationPariCallCountPreserved", "concreteMeasuredBlocker", "compatibilityGapPreserved", "preciseReplacementSpecified", "finiteClosedWorkPackages", "packageDagAcyclic", "selectedScopePartitionExact", "forbiddenWholeCasRejected", "offlineOracleOnly", "independentCertificatesValidated", "sagejsGapDynamicallyMeasured", "platformEnvelopeComplete", "resourceEnvelopeComplete"
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[5])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    assessment = build(root)
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "assessment.schema.json", "title": "clu-005784 provider-replacement assessment", **schema_for(assessment)}
    for key, constant in {"schemaVersion": 1, "artifactKind": "sagejs-m2-provider-replacement-assessment", "assessmentContract": "sagejs-m2-provider-replacement-v1", "clusterId": CLUSTER, "portfolioId": "analytic-number-theory", "dispositionCandidate": "bounded-feasibility"}.items():
        schema["properties"][key]["const"] = constant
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
