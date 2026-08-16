#!/usr/bin/env python3
"""Capture bounded Sage 10.9 semantic witnesses for clu-001011."""
import hashlib, importlib, inspect, json, platform, sys
from pathlib import Path
from sage.all import EllipticCurve, GF, QQ
from sage.schemes.elliptic_curves.cm import cm_j_invariants_and_orders
from sage.schemes.elliptic_curves.constructor import chord_and_tangent

HERE = Path(__file__).resolve().parent
def norm(points): return sorted(str(x) for x in points)

E = EllipticCurve(GF(11), [1, 1]); points = E.points(); P = next(x for x in points if not x.is_zero())
Et = EllipticCurve(QQ, [0, 0, 1, -7, 6]); torsion = Et.torsion_points()
cm = cm_j_invariants_and_orders(QQ, 13)
cases = {
    "finiteFieldPoints": {"curve": str(E), "count": int(E.count_points()), "points": norm(points)},
    "divisionPoints": {"point": str(P), "n": 2, "preimages": norm(P.division_points(2))},
    "rationalTorsion": {"curve": str(Et), "points": norm(torsion)},
    "cmOrders": {"discriminantBound": 13, "values": [[int(d), int(f), str(j)] for d, f, j in cm]},
    "chordAndTangentSignature": str(inspect.signature(chord_and_tangent)),
}
invariants = {
    "finiteFieldPoints": cases["finiteFieldPoints"]["count"] == len(points) and all(x.curve() == E for x in points),
    "divisionPoints": all(2*x == P for x in P.division_points(2)),
    "rationalTorsion": all(x.order() < 10**6 for x in torsion),
    "cmOrders": all(d < 0 and f > 0 for d, f, _ in cm),
    "chordAndTangentSignature": cases["chordAndTangentSignature"] == "(F, P)",
}
module_names = ["cm", "constructor", "ell_finite_field", "ell_padic_field", "ell_point", "ell_rational_field", "ell_torsion", "heegner", "height", "hom", "hom_composite", "hom_velusqrt", "mod_sym_num", "period_lattice_region"]
modules = [importlib.import_module(f"sage.schemes.elliptic_curves.{name}").__file__ for name in module_names]
scope = json.loads((Path.cwd() / "docs/sage-compatibility/m2/clusters/clu-001011/scope.json").read_text())
frozen = {Path(x["path"]).stem: x["provenance"]["sourceFileSha256"] for x in scope["occurrences"]}
installed = {name: {"path": str(path), "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()} for name, path in zip(module_names, modules)}
matches = {name: installed[name]["sha256"] == frozen[name] for name in module_names}
payload = {"schemaVersion": 3, "sageVersion": "10.9.post1", "runtimeAuthority": {"pythonExecutable": sys.executable, "pythonExecutableSha256": hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest(), "platform": platform.platform(), "installedModules": installed, "frozen10_9SourceSha256": frozen, "installedBytesMatchFrozenSource": matches, "allInstalledBytesMatchFrozenSource": all(matches.values()), "authorityDisclosure": "The executable is Sage 10.9.post1. Frozen scope is Sage 10.9 source. False entries include source divergence and compiled extension bytes; this capture is representative evidence, not an exact frozen-source recapture."}, "scriptSha256": hashlib.sha256((Path.cwd() / "docs/sage-compatibility/m2/clusters/clu-001011/capture_sage_10_9.py").read_bytes()).hexdigest(), "coverage": {"kind": "representative-not-complete", "selectedOperations": 19, "semanticCases": 5}, "cases": cases, "independentInvariants": invariants}
print(json.dumps(payload, indent=2, sort_keys=True))
