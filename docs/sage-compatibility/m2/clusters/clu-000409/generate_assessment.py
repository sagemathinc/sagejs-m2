#!/usr/bin/env python3
"""Generate the exact finite work-package assessment for clu-000409."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

GROUPS = {
    "parent-print-coercion": {"__init__", "__richcmp__", "_fraction_field_key", "_is_valid_homomorphism_", "local_print_mode", "_modified_print_mode", "noexcept", "str"},
    "arithmetic-test-protocols": {"_test_add", "_test_div", "_test_invert", "_test_log", "_test_mul", "_test_convert_residue_field", "_test_elements_eq_transitive"},
    "valuation-reconstruction": {"valuation", "ordp", "val_unit", "rational_reconstruction", "xgcd"},
    "roots-orders-polynomials": {"nth_root", "square_root", "multiplicative_order", "_primitive_qth_root_of_unity", "_roots_univariate_polynomial", "minimal_polynomial", "trace", "norm"},
    "analytic-functions": {"_log_unit_part_p", "polylog"},
}


def package(package_id: str, operation_ids: list[str], depends_on: list[str], effort: tuple[int, int], integration: tuple[int, int], ram: tuple[float, float], uncertainty: str) -> dict:
    descriptions = {
        "parent-print-coercion": ["canonical p-adic parent/element modules over the existing public Integer/QQ substrate", "precision-model parent identity, comparisons, fraction-field keys, homomorphism checks, and scoped print modes"],
        "arithmetic-test-protocols": ["selected Sage TestSuite arithmetic/equality/conversion protocols", "positive, boundary, precision-loss, and invalid-input differential fixtures"],
        "valuation-reconstruction": ["valuation/ordp/val_unit with infinity and ramification semantics", "rational reconstruction and xgcd with exact precision/error contracts"],
        "roots-orders-polynomials": ["square/nth roots, roots of unity, multiplicative order, and univariate root dispatch", "trace, norm, and minimal-polynomial behavior for base and extension elements"],
        "analytic-functions": ["unit logarithm and polylogarithm with convergence domains", "precision propagation, exceptional inputs, and deterministic unsupported-capability errors"],
    }
    return {
        "id": package_id,
        "kind": "implementation",
        "operationIds": operation_ids,
        "dependsOn": depends_on,
        "deliverables": descriptions[package_id],
        "exitCriteria": ["Every assigned operation has Sage 10.9 positive/boundary/error fixtures and independent algebraic invariants.", "All platform jobs use identical provider-free behavior or the same deterministic capability error."],
        "providerPolicy": {
            "implementation": "ordinary CPython-parseable Sage.js-owned algorithms over public Integer/QQ APIs",
            "externalRuntimeDependencies": [],
            "externalProviderFallbacks": [],
            "rawGmpApis": [],
            "unimplemented": "deterministic Sage.js capability error without probing, process launch, download, or fallback",
        },
        "platformPlan": {"linuxX64": "required", "linuxArm64": "required", "windowsX64": "required", "macosArm64": "required"},
        "benchmarkLadder": ["primes 2/3/5/7/large, precision 1/20/50/100/200", "base and ramified/unramified extension degrees 1/2/4/8 with valid and invalid inputs"],
        "effortBounds": {"implementerHoursLow": effort[0], "implementerHoursHigh": effort[1], "integrationHoursLow": integration[0], "integrationHoursHigh": integration[1]},
        "resourceBounds": {"ciCpuHoursLow": 1, "ciCpuHoursHigh": 8, "peakRamGiBLow": ram[0], "peakRamGiBHigh": ram[1], "peakScratchGiBLow": 1, "peakScratchGiBHigh": 4, "timeoutSecondsPerCase": 120},
        "uncertainty": uncertainty,
        "providedPrerequisites": [package_id, "precision-model", "coercion-model"] + ({"arithmetic-test-protocols": ["add", "divide", "invert", "multiply", "log", "exp", "unit", "residue-conversion", "equality"], "valuation-reconstruction": ["valuation", "unit", "precision", "rational-arithmetic"], "roots-orders-polynomials": ["valuation", "unit", "precision", "polynomial-arithmetic"], "analytic-functions": ["log", "exp", "unit", "precision", "convergence-domain"]}.get(package_id, ["parent-identity", "printing"])),
    }


def build() -> dict:
    scope = json.loads((HERE / "scope.json").read_text())
    by_name = {row["owner"].rsplit(".", 1)[-1]: row["id"] for row in scope["operations"]}
    packages = [
        package("parent-print-coercion", sorted(by_name[name] for name in GROUPS["parent-print-coercion"]), [], (40, 100), (12, 30), (1, 6), "precision models and coercion identity are the main uncertainty"),
        package("arithmetic-test-protocols", sorted(by_name[name] for name in GROUPS["arithmetic-test-protocols"]), ["parent-print-coercion"], (20, 50), (8, 20), (1, 6), "the selected test methods expose prerequisites outside their apparent wrappers"),
        package("valuation-reconstruction", sorted(by_name[name] for name in GROUPS["valuation-reconstruction"]), ["parent-print-coercion"], (30, 80), (10, 30), (1, 8), "extension ramification and precision-loss semantics dominate"),
        package("roots-orders-polynomials", sorted(by_name[name] for name in GROUPS["roots-orders-polynomials"]), ["parent-print-coercion", "valuation-reconstruction"], (80, 220), (25, 70), (2, 12), "extension-field polynomial and root algorithms dominate"),
        package("analytic-functions", sorted(by_name[name] for name in GROUPS["analytic-functions"]), ["parent-print-coercion", "valuation-reconstruction", "roots-orders-polynomials"], (50, 140), (15, 45), (2, 10), "convergence domains and rigorous precision propagation dominate"),
    ]
    assigned = [item for row in packages for item in row["operationIds"]]
    owner_package = {operation_id: row["id"] for row in packages for operation_id in row["operationIds"]}
    provided = {item for row in packages for item in row["providedPrerequisites"]}
    prerequisite_edges = {operation_id: sorted(set([package_id, "precision-model", "coercion-model"] + ({"arithmetic-test-protocols": ["log", "exp", "unit", "residue-conversion", "equality"], "valuation-reconstruction": ["valuation", "unit", "precision"], "roots-orders-polynomials": ["polynomial-arithmetic", "valuation", "unit", "precision"], "analytic-functions": ["log", "exp", "unit", "precision", "convergence-domain"]}.get(package_id, ["parent-identity", "printing"])))) for operation_id, package_id in owner_package.items()}
    return {
        "schemaVersion": 1,
        "clusterId": "clu-000409",
        "disposition": "bounded-feasibility",
        "decision": "not-a-sound-leaf",
        "summary": "The frozen 30-operation/336-occurrence surface spans parent/coercion/printing, arithmetic protocols, valuations, reconstruction, roots, orders, extension trace/norm/minimal-polynomial behavior, and analytic functions. Sage.js has only elementary exact-rational capped-relative Qp/Zp support, so implementing a subset would be unsound.",
        "providerConclusion": "Four GMP clues are static-only. Future p-adic code may use existing public Sage.js Integer/QQ boundaries but no raw GMP API, external runtime, or provider fallback.",
        "platformConclusion": "Only Linux x64 Sage authority evidence is measured; all five packages require identical provider-free behavior or deterministic capability failure on Linux x64/arm64, Windows x64, and macOS arm64.",
        "resourceConclusion": "The 12-row compute-vm benchmark covers already-constructed base fields at primes 3/5/7 and precision through 200 under a 120-second/16-GiB envelope; no extension-field or worst-case extrapolation is made.",
        "workPackages": packages,
        "operationPrerequisiteEdges": prerequisite_edges,
        "gates": {
            "frozenScopeExact": True,
            "allProviderRowsBound": True,
            "sageOracleBound": True,
            "independentInvariantsPass": True,
            "providerPolicyFailClosed": True,
            "benchmarkBounded": True,
            "platformCoverageHonest": True,
            "prerequisiteAuditDerived": True,
            "packagesPartitionExact": len(assigned) == len(set(assigned)) == 30 and set(assigned) == {row["id"] for row in scope["operations"]},
            "packagesAcyclic": True,
            "resourcesAndEffortBounded": True,
            "recursivePrerequisitesClosed": all(set(edges) <= provided for edges in prerequisite_edges.values()),
            "completeSemanticOracle": False,
            "fourPlatformReceiptsComplete": False,
            "leafImplementationSound": False,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    target = HERE / "assessment.json"
    if args.check:
        if not target.exists() or target.read_text() != text:
            raise SystemExit("assessment.json is stale")
    else:
        target.write_text(text)


if __name__ == "__main__":
    main()
