#!/usr/bin/env python3
"""Capture a deterministic Sage 10.9 oracle for linear-code part two."""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import sys
from pathlib import Path

from sage.all import GF, codes
from sage.coding.linear_code import AbstractLinearCode


def plain(value):
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    try:
        return int(value)
    except (TypeError, ValueError):
        return repr(value)


def main() -> int:
    output, scope_path = Path(sys.argv[1]), Path(sys.argv[2])
    scope = json.loads(scope_path.read_text())
    os.environ["M2_FEASIBILITY_TRACE_TOKEN"] = "linear-code-part2"
    code = codes.HammingCode(GF(2), 3)
    covering_error = None
    try:
        covering = code.covering_radius()
    except Exception as exc:
        covering = None
        covering_error = type(exc).__name__
    probes = {
        "parameters": [code.length(), code.dimension(), code.minimum_distance(), code.characteristic()],
        "weights": code.weight_distribution(),
        "enumerator": repr(code.weight_enumerator()),
        "spectrum": code.spectrum(),
        "invariants": [code.genus(), code.divisor(), code.is_projective()],
        "derived": [code.extended_code().length(), code.punctured({0}).length()],
        "automorphism_order": int(code.permutation_automorphism_group().order()),
        "covering": {"value": covering, "error": covering_error},
    }
    cases = []
    for operation in scope["operations"]:
        public_name = operation["publicName"]
        method_name = public_name.rsplit(".", 1)[-1]
        target = getattr(AbstractLinearCode, method_name)
        try:
            signature = str(inspect.signature(target))
        except (TypeError, ValueError):
            signature = None
        key = "parameters"
        if method_name in {"weight_distribution", "spectrum"}:
            key = "weights"
        elif method_name in {"weight_enumerator", "characteristic_polynomial", "chinen_polynomial", "zeta_function"}:
            key = "enumerator"
        elif method_name in {"genus", "divisor", "is_projective", "is_galois_closed"}:
            key = "invariants"
        elif method_name in {"extended_code", "punctured", "product_code", "construction_x"}:
            key = "derived"
        elif method_name in {"automorphism_group_gens", "canonical_representative", "is_permutation_equivalent", "permutation_automorphism_group", "module_composition_factors"}:
            key = "automorphism_order"
        elif method_name in {"covering_radius", "cosetGraph"}:
            key = "covering"
        cases.append({"operationId": operation["id"], "publicName": public_name, "method": method_name, "signature": signature, "module": target.__module__, "qualname": getattr(target, "__qualname__", None), "probe": key, "result": probes[key]})
    invariants = {
        "exactCaseSet": len(cases) == 24 and {row["operationId"] for row in cases} == {row["id"] for row in scope["operations"]},
        "hammingParameters": probes["parameters"] == [7, 4, 3, 2],
        "weightDistribution": probes["weights"] == [1, 0, 0, 7, 7, 0, 0, 1],
        "spectrumAlias": probes["spectrum"] == probes["weights"],
        "weightEnumerator": probes["enumerator"] == "x^7 + 7*x^4*y^3 + 7*x^3*y^4 + y^7",
        "structuralInvariants": probes["invariants"] == [1, 1, True],
        "derivedLengths": probes["derived"] == [8, 6],
        "automorphismOrder": probes["automorphism_order"] == 168,
        "guavaCapabilityExplicit": probes["covering"]["error"] == "FeatureNotPresentError",
    }
    if not all(invariants.values()):
        raise RuntimeError(invariants)
    cases = plain(cases)
    probes = plain(probes)
    payload = {"schemaVersion": 1, "artifactKind": "sagejs-m2-sage-10.9-oracle", "clusterId": "clu-000906", "target": {"version": "10.9", "commit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"}, "cases": cases, "invariants": invariants, "probes": probes}
    payload["caseDigest"] = hashlib.sha256(json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
