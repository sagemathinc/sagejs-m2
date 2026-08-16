#!/usr/bin/env python3
"""Derive finite prerequisite presence from the current Sage.js tree."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[5]
packages = {
 "finite-field-curves": {"path": "src/lib/sage/schemes/elliptic_curves/ell_finite_field.py", "symbols": ["EllipticCurve_finite_field", "count_points", "_points_via_group_structure"]},
 "rational-integral-points": {"path": "src/lib/sage/schemes/elliptic_curves/ell_rational_field.py", "symbols": ["integral_points", "S_integral_points", "integral_points_with_bounded_mw_coeffs"]},
 "cm-and-modular": {"path": "src/lib/sage/schemes/elliptic_curves/cm.py", "symbols": ["cm_j_invariants_and_orders"]},
 "isogeny-kernels": {"path": "src/lib/sage/schemes/elliptic_curves/hom.py", "symbols": ["EllipticCurveHom", "kernel_points"]},
 "padic-and-regions": {"path": "src/lib/sage/schemes/elliptic_curves/ell_padic_field.py", "symbols": ["EllipticCurve_padic_field", "weierstrass_points"]},
}
selected_modules = {
 "cm.py": ["cm_j_invariants_and_orders"], "constructor.py": ["chord_and_tangent"],
 "ell_finite_field.py": ["EllipticCurve_finite_field", "count_points", "points", "_points_via_group_structure"],
 "ell_padic_field.py": ["EllipticCurve_padic_field", "weierstrass_points"], "ell_point.py": ["division_points"],
 "ell_rational_field.py": ["integral_points", "S_integral_points", "integral_points_with_bounded_mw_coeffs", "torsion_points"],
 "ell_torsion.py": ["EllipticCurveTorsionSubgroup", "points"], "heegner.py": ["heegner_points"],
 "height.py": ["UnionOfIntervals", "__and__"], "hom.py": ["EllipticCurveHom", "kernel_points"],
 "hom_composite.py": ["EllipticCurveHom_composite", "kernel_points"], "hom_velusqrt.py": ["_points_range"],
 "mod_sym_num.py": ["ModularSymbolNumerical", "_get_truncation_and_prec"], "period_lattice_region.py": ["PeriodicRegion", "__and__"],
}
present = {}
for name, spec in packages.items():
    path = ROOT / spec["path"]; text = path.read_text(errors="ignore") if path.exists() else ""
    present[name] = {"pathExists": path.is_file(), "symbolsAtCanonicalPath": {symbol: symbol in text for symbol in spec["symbols"]}}
lanes = json.loads((ROOT / ".agents/lanes.json").read_text())
owned = any("src/lib/sage/schemes/elliptic_curves" in json.dumps(lane) for lane in lanes.get("lanes", lanes if isinstance(lanes, list) else []))
ready = owned and all(item["pathExists"] and all(item["symbolsAtCanonicalPath"].values()) for item in present.values())
selected_presence = {}
for filename, symbols in selected_modules.items():
    path = ROOT / "src/lib/sage/schemes/elliptic_curves" / filename; text = path.read_text(errors="ignore") if path.exists() else ""
    selected_presence[filename] = {"pathExists": path.is_file(), "symbols": {symbol: symbol in text for symbol in symbols}}
ready = ready and len(selected_presence) == 14 and all(x["pathExists"] and all(x["symbols"].values()) for x in selected_presence.values())
print(json.dumps({"schemaVersion": 3, "finitePackages": packages, "canonicalPresence": present, "selectedModulePresence": selected_presence, "ellipticCurvePathOwned": owned, "decision": {"leafImplementationSound": ready, "reason": "ready" if ready else "All fourteen canonical selected modules/APIs and an explicit elliptic-curve source ownership boundary are not present."}}, indent=2, sort_keys=True))
