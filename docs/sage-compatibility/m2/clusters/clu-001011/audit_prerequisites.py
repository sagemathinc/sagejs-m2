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
present = {}
for name, spec in packages.items():
    path = ROOT / spec["path"]; text = path.read_text(errors="ignore") if path.exists() else ""
    present[name] = {"pathExists": path.is_file(), "symbolsAtCanonicalPath": {symbol: symbol in text for symbol in spec["symbols"]}}
lanes = json.loads((ROOT / ".agents/lanes.json").read_text())
owned = any("src/lib/sage/schemes/elliptic_curves" in json.dumps(lane) for lane in lanes.get("lanes", lanes if isinstance(lanes, list) else []))
ready = owned and all(item["pathExists"] and all(item["symbolsAtCanonicalPath"].values()) for item in present.values())
print(json.dumps({"schemaVersion": 2, "finitePackages": packages, "canonicalPresence": present, "ellipticCurvePathOwned": owned, "decision": {"leafImplementationSound": ready, "reason": "ready" if ready else "Canonical selected-package modules and an explicit elliptic-curve source ownership boundary are not both present."}}, indent=2, sort_keys=True))
