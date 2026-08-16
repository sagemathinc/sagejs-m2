#!/usr/bin/env python3
"""Derive finite prerequisite presence from the current Sage.js tree."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[5]
packages = {
 "finite-field-curves": ["EllipticCurve_finite_field", "count_points", "division_points"],
 "rational-integral-points": ["integral_points", "S_integral_points", "integral_points_with_bounded_mw_coeffs", "EllipticCurveTorsionSubgroup"],
 "cm-and-modular": ["cm_j_invariants_and_orders", "ModularSymbolNumerical", "heegner_points"],
 "isogeny-kernels": ["EllipticCurveHom", "EllipticCurveHom_composite", "hom_velusqrt"],
 "padic-and-regions": ["EllipticCurve_padic_field", "UnionOfIntervals", "PeriodicRegion"],
}
text = "\n".join(path.read_text(errors="ignore") for path in (ROOT / "src").rglob("*.py"))
present = {name: {symbol: symbol in text for symbol in symbols} for name, symbols in packages.items()}
ready = all(all(group.values()) for group in present.values())
print(json.dumps({"schemaVersion": 1, "finitePackages": packages, "presentSymbols": present, "decision": {"leafImplementationSound": ready, "reason": "ready" if ready else "The complete selected surface lacks owned finite-field, rational/integral-point, CM/modular/Heegner, isogeny, p-adic, and region foundations."}}, indent=2, sort_keys=True))
