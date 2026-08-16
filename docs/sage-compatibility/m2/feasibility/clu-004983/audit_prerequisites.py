#!/usr/bin/env python3
"""Generate the Sage.js prerequisite audit for modular forms."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


REQUIREMENTS = [
    (
        "exact-arithmetic-polynomial-series",
        [
            "src/baselib/builtins.py",
            "src/baselib/polynomial.py",
            "src/baselib/series.py",
        ],
        True,
        [],
        "exact rings, polynomials, and power-series foundations exist",
    ),
    (
        "exact-matrix-linear-algebra",
        ["src/baselib/matrix.py"],
        True,
        ["def hermite_form(", "def smith_form(", "def right_kernel("],
        "exact matrix normal forms and kernels exist",
    ),
    (
        "dirichlet-and-cyclotomic-fields",
        ["src/baselib/dirichlet.py"],
        True,
        [
            "class CyclotomicFieldParent(",
            "class DirichletCharacter(",
            "class DirichletGroup_class(",
        ],
        "Dirichlet characters, cyclotomic fields, and character L-functions exist",
    ),
    (
        "congruence-subgroups-and-cusps",
        ["src/baselib/modular.py"],
        True,
        [
            "class CongruenceSubgroup:",
            "def Gamma0(",
            "def Gamma1(",
            "class ModularCusp:",
        ],
        "ordinary-Python congruence subgroup and modular cusp foundations exist",
    ),
    (
        "eisenstein-form-foundations",
        ["src/baselib/modular.py"],
        True,
        [
            "def eisenstein_series_qexp(",
            "class EisensteinSeriesElement(",
            "class EisensteinSubspace(",
            "def EisensteinForms(",
        ],
        "an Eisenstein forms parent, elements, and exact q-expansion kernel already exist, but not the full selected canonical surface",
    ),
    (
        "modular-symbol-foundations",
        ["src/baselib/modular.py"],
        True,
        [
            "class ModularSymbolsSpace(",
            "def ModularSymbols(",
            "def cuspidal_submodule(",
            "def decomposition(",
        ],
        "modular-symbol spaces, cuspidal submodules, and decomposition exist",
    ),
    (
        "modular-dimension-helpers",
        ["src/lib/sage/modular/dims.py"],
        True,
        [],
        "canonical modular dimension helpers exist",
    ),
    (
        "portable-flint-gmp-provider-foundation",
        [
            "packages/flint/vcpkg.json",
            "packages/flint/scripts/triplets/x64-windows-static-md-release.cmake",
            "packages/flint/README.md",
        ],
        True,
        [
            "Windows uses a pinned vcpkg baseline",
            "ordinary Python implementation remains the readable correctness fallback",
        ],
        "FLINT/GMP packaging, native Windows policy, and ordinary-Python fallback architecture exist",
    ),
    (
        "canonical-modform-publication",
        ["src/lib/sage/modular/modform/__init__.py"],
        False,
        [],
        "the canonical nine-module modform package and publication surface are absent",
    ),
    (
        "cuspidal-modular-form-parent",
        ["src/lib/sage/modular/modform/cuspidal_submodule.py"],
        False,
        [],
        "the selected CuspForms/cuspidal modular-form parent and its identity/coercion semantics are absent",
    ),
    (
        "selected-eisenstein-series-elements",
        ["src/lib/sage/modular/modform/element.py"],
        False,
        [],
        "the selected EisensteinSeries parameter, level, character, and L-series API is absent",
    ),
    (
        "eisenstein-submodule-variants",
        ["src/lib/sage/modular/modform/eisenstein_submodule.py"],
        False,
        [],
        "Gamma0/Gamma1/GammaH/character submodule variants, parameter caches, and change-ring semantics are absent",
    ),
    (
        "cyclotomic-restriction-maps",
        ["src/lib/sage/modular/modform/cyclotomic_restriction.py"],
        False,
        [],
        "cyclotomic fields exist, but the selected compositum restriction maps are absent",
    ),
    (
        "modular-form-l-series",
        ["src/lib/sage/modular/modform/l_series.py"],
        False,
        [],
        "portable Eisenstein and Delta L-series implementations replacing measured PARI calls are absent",
    ),
    (
        "eisenstein-parameter-enumeration",
        ["src/lib/sage/modular/modform/eis_series.py"],
        False,
        [],
        "the selected character-parameter enumeration and canonical q-expansion module are absent",
    ),
    (
        "victor-miller-delta-basis",
        ["src/lib/sage/modular/modform/vm_basis.py"],
        False,
        [],
        "the selected Delta q-expansion and Victor Miller publication surface are absent",
    ),
    (
        "binary-quadratic-theta-series",
        ["src/lib/sage/modular/modform/l_series_gross_zagier_coeffs.py"],
        False,
        [],
        "the selected positive-definite binary quadratic theta-series algorithm is absent",
    ),
    (
        "cuspidal-modform-symbol-bridge",
        ["src/lib/sage/modular/modform/modular_symbols_bridge.py"],
        False,
        [],
        "modular symbols exist, but the selected cuspidal modular-form parent bridge is absent",
    ),
]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(repo: Path) -> dict[str, object]:
    rows = []
    for identifier, paths, expected, required_text, note in REQUIREMENTS:
        existing = [path for path in paths if (repo / path).is_file()]
        available = len(existing) == len(paths)
        if available != expected:
            raise RuntimeError(f"prerequisite drift: {identifier}={available}")
        combined = "\n".join((repo / path).read_text() for path in existing)
        missing_text = [text for text in required_text if text not in combined]
        if missing_text:
            raise RuntimeError(
                f"prerequisite capability drift: {identifier} lacks {missing_text!r}"
            )
        rows.append(
            {
                "id": identifier,
                "paths": paths,
                "available": available,
                "requiredText": required_text,
                "evidence": [
                    {"path": path, "sha256": digest(repo / path)} for path in existing
                ],
                "note": note,
            }
        )
    missing = [row["id"] for row in rows if not row["available"]]
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-prerequisite-audit",
        "clusterId": "clu-004983",
        "requirements": rows,
        "summary": {
            "available": len(rows) - len(missing),
            "missing": len(missing),
            "missingIds": missing,
            "canonicalModulePublished": False,
            "completeSelectedSurfaceImplementableInClaim": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[5]
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).with_name("prerequisite-audit.json"),
    )
    args = parser.parse_args()
    encoded = (
        json.dumps(generate(args.repo_root.resolve()), indent=2, sort_keys=True) + "\n"
    )
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit(f"stale prerequisite audit: {args.output}")
    else:
        args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
