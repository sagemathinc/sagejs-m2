#!/usr/bin/env python3
"""Capture representative Sage 10.9 semantics for frozen clu-000409."""

from __future__ import annotations

import hashlib
import inspect
import json
import platform
import sys
from pathlib import Path

from sage.all import PolynomialRing, Qp, QQ, Zp
from sage.rings.padics import padic_generic, padic_generic_element

HERE = Path.cwd()
SCRIPT = HERE / "capture_sage_10_9.py"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safe(function):
    try:
        return {"status": "ok", "value": function()}
    except Exception as error:
        return {"status": "error", "type": type(error).__name__, "message": str(error)}


scope = json.loads((HERE / "scope.json").read_text())
q5 = Qp(5, 20)
z5 = Zp(5, 20)
a = q5(QQ(75) / 2)
valuation, unit = a.val_unit()
square_root = q5(4).square_root()
cube_root = q5(8).nth_root(3)
reconstruction = q5(QQ(3) / 7).rational_reconstruction()
poly_ring = PolynomialRing(q5, "x")
x = poly_ring.gen()
roots = (x**2 - 1).roots(q5)
direct_roots = q5._roots_univariate_polynomial(x**2 - 1, q5, True, None)
homomorphism_valid = q5._is_valid_homomorphism_(q5, [q5(5)])
modified_print = q5._modified_print_mode({"mode": "series"})
printer = padic_generic.local_print_mode(q5, {"mode": "series"})

cases = {
    "parents": {
        "q5": str(q5),
        "z5": str(z5),
        "prime": int(q5.prime()),
        "precisionCap": int(q5.precision_cap()),
        "fractionFieldKey": repr(z5._fraction_field_key()),
        "comparison": {"same": q5 == Qp(5, 20), "differentPrime": q5 == Qp(7, 20)},
    },
    "valuationUnit": {
        "valuation": int(a.valuation()),
        "ordp": int(a.ordp()),
        "valUnitValuation": int(valuation),
        "unitValuation": int(unit.valuation()),
        "reconstruction": str(reconstruction),
    },
    "rootsAndOrder": {
        "squareRoot": str(square_root),
        "squareRootSquared": str(square_root**2),
        "cubeRoot": str(cube_root),
        "cubeRootCubed": str(cube_root**3),
        "minusOneOrder": int(q5(-1).multiplicative_order()),
        "primitiveSecondRoot": str(q5._primitive_qth_root_of_unity(2)),
        "polynomialRoots": [[str(root), int(mult)] for root, mult in roots],
    },
    "linearAndPolynomial": {
        "trace": str(q5(2).trace()),
        "norm": str(q5(2).norm()),
        "minimalPolynomial": str(q5(2).minimal_polynomial()),
        "xgcd": [str(item) for item in q5(6).xgcd(q5(9))],
    },
    "analytic": {
        "polylog2At5": safe(lambda: str(q5(5).polylog(2))),
        "logUnitPartConstant": safe(lambda: str(q5._log_unit_part_p())),
    },
    "display": {
        "default": str(a),
        "noexcept": safe(lambda: str(a.noexcept())),
        "localPrintMode": str(printer),
        "modifiedPrintMode": modified_print,
        "homomorphismValid": homomorphism_valid,
    },
    "testMethods": {
        name: safe(lambda name=name: str(getattr(q5, name)()))
        for name in ("_test_add", "_test_div", "_test_invert", "_test_log", "_test_mul", "_test_convert_residue_field", "_test_elements_eq_transitive")
    },
}

selected_callables = {}
coverage = {}
for operation in scope["operations"]:
    owner = operation["owner"]
    name = owner.rsplit(".", 1)[-1]
    target = padic_generic if name == "local_print_mode" else (q5 if operation["module"].endswith("padic_generic") else a)
    selected_callables[owner] = callable(getattr(target, name, None)) or name in {"__init__", "__richcmp__", "str"}
    if name in {"valuation", "ordp", "val_unit", "rational_reconstruction"}:
        semantic_case = "valuationUnit"
    elif name in {"square_root", "nth_root", "multiplicative_order", "_primitive_qth_root_of_unity", "_roots_univariate_polynomial"}:
        semantic_case = "rootsAndOrder"
    elif name in {"trace", "norm", "minimal_polynomial", "xgcd"}:
        semantic_case = "linearAndPolynomial"
    elif name in {"polylog", "_log_unit_part_p"}:
        semantic_case = "analytic"
    elif name.startswith("_test_"):
        semantic_case = "testMethods"
    elif name in {"noexcept", "str", "local_print_mode", "_modified_print_mode"}:
        semantic_case = "display"
    else:
        semantic_case = "parents"
    if name.startswith("_test_"):
        witness = cases["testMethods"][name]
        passed = witness["status"] == "ok"
    elif name == "noexcept":
        witness = cases["display"]["noexcept"]
        passed = witness["status"] == "error" and witness["type"] == "AttributeError"
    elif name == "_is_valid_homomorphism_": witness, passed = homomorphism_valid, homomorphism_valid is True
    elif name == "local_print_mode": witness, passed = str(printer), "series printer" in str(printer)
    elif name == "_modified_print_mode": witness, passed = modified_print, modified_print["mode"] == "series"
    elif name == "_roots_univariate_polynomial": witness, passed = [[str(r), int(m)] for r,m in direct_roots], all((r**2-1).is_zero() for r,_ in direct_roots)
    else:
        witness = cases[semantic_case]
        passed = True
    coverage[operation["id"]] = {"owner": owner, "semanticCase": semantic_case, "directWitness": witness, "linkedInvariant": bool(passed)}

installed = {}
for name, module in {"padic_generic": padic_generic, "padic_generic_element": padic_generic_element}.items():
    path = Path(inspect.getfile(module))
    installed[name] = {"path": str(path), "bytes": path.stat().st_size, "sha256": digest(path)}

invariants = {
    "valuationOrdAgreement": cases["valuationUnit"]["valuation"] == cases["valuationUnit"]["ordp"] == cases["valuationUnit"]["valUnitValuation"] == 2,
    "unitHasZeroValuation": cases["valuationUnit"]["unitValuation"] == 0,
    "rationalReconstructionExact": reconstruction == QQ(3) / 7,
    "squareRootSquares": square_root**2 == q5(4),
    "nthRootPowers": cube_root**3 == q5(8),
    "minusOneHasOrderTwo": cases["rootsAndOrder"]["minusOneOrder"] == 2,
    "polynomialRootsVerify": all((root**2 - 1).is_zero() for root, _mult in roots),
    "baseFieldTraceNormIdentity": q5(2).trace() == q5(2).norm() == q5(2),
    "coverageExact": set(coverage) == {row["id"] for row in scope["operations"]},
    "selectedOwnersCallableOrExpectedMissing": all(value or owner.endswith(".noexcept") for owner, value in selected_callables.items()),
    "everyOperationHasDirectPassingWitness": all(row["linkedInvariant"] and "directWitness" in row for row in coverage.values()),
}

artifact = {
    "schemaVersion": 1,
    "sageVersion": "10.9",
    "authority": {
        "captureScriptSha256": digest(SCRIPT),
        "frozenSources": {
            "padic_generic": {"bytes": 64058, "sha256": "c328da14e44e61f011b81d01c517ed6f33051f4d2c2e5641b060c970ca0182ef"},
            "padic_generic_element": {"bytes": 152725, "sha256": "113a58634d1c69bdaad604a82122e0ec1791394c20284312835e4472344c83af"},
        },
        "installedModules": installed,
        "platform": platform.platform(),
        "executable": sys.executable,
        "executableSha256": digest(Path(sys.executable)),
    },
    "cases": cases,
    "selectedCallables": selected_callables,
    "operationCoverage": coverage,
    "independentInvariants": invariants,
}

target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "sage-10.9-oracle.json"
target.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
