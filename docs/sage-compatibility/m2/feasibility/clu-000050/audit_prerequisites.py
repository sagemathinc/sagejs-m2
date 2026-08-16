#!/usr/bin/env python3
"""Generate the Sage.js prerequisite audit for abvar part one."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


REQUIREMENTS = [
    (
        "exact-integer-rational-fields",
        ["src/baselib/builtins.py"],
        True,
        [],
        "exact integer and rational foundations exist",
    ),
    (
        "exact-matrix-and-lattice-kernels",
        ["src/baselib/matrix.py"],
        True,
        [
            "def hermite_form(",
            "def smith_form(",
            "def row_space(",
            "def right_kernel(",
        ],
        "dense exact matrices already supply HNF, SNF, row-space, and kernel algorithms; free-module and finite-subgroup parent protocols remain separate gaps",
    ),
    (
        "polynomial-core",
        ["src/baselib/polynomial.py"],
        True,
        [],
        "basic polynomial arithmetic exists",
    ),
    (
        "modular-dimension-helpers",
        ["src/lib/sage/modular/dims.py"],
        True,
        [],
        "canonical modular dimension helpers exist",
    ),
    (
        "congruence-subgroups",
        ["src/baselib/modular.py"],
        True,
        ["class CongruenceSubgroup:", "def Gamma0(", "def Gamma1("],
        "ordinary-Python congruence-subgroup parents and Gamma0/Gamma1 factories exist",
    ),
    (
        "modular-cusps",
        ["src/baselib/modular.py"],
        True,
        ["class ModularCusp:"],
        "canonical modular cusp arithmetic and coercion foundations exist",
    ),
    (
        "modular-symbols-and-boundary",
        ["src/baselib/modular.py"],
        True,
        [
            "class ModularSymbolsSpace(",
            "class ModularSymbolsBoundaryMap:",
            "def ModularSymbols(",
            "def boundary_map(",
        ],
        "ordinary-Python modular-symbol spaces, factory, and exact boundary maps exist",
    ),
    (
        "cuspidal-new-and-decomposition",
        ["src/baselib/modular.py"],
        True,
        ["def cuspidal_submodule(", "def new_submodule(", "def decomposition("],
        "ordinary-Python cuspidal/new submodules and Hecke decomposition exist",
    ),
    (
        "modular-abelian-variety-parent",
        ["src/lib/sage/modular/abvar/abvar.py"],
        False,
        [],
        "the canonical modular abelian variety parent and J0/J1 factories are absent",
    ),
    (
        "free-module-lattice-parent-protocol",
        ["src/lib/sage/modules/free_module.py"],
        False,
        [],
        "matrix normal-form kernels exist, but the exact free-module, submodule, lattice quotient, and parent/coercion protocols required by the selected API are absent",
    ),
    (
        "finite-subgroup-protocol",
        ["src/lib/sage/modular/abvar/finite_subgroup.py"],
        False,
        [],
        "finite subgroup parents, equality, containment, and order protocols are absent",
    ),
    (
        "abelian-variety-homology",
        ["src/lib/sage/modular/abvar/homspace.py"],
        False,
        [],
        "abelian-variety integral/rational homology spaces and their lattice bridge are absent",
    ),
    (
        "abelian-variety-quotient-maps",
        ["src/lib/sage/modular/abvar/morphism.py"],
        False,
        [],
        "abelian-variety morphisms and quotient-map integration are absent",
    ),
    (
        "cuspidal-torsion-invariants",
        ["src/lib/sage/modular/abvar/cuspidal_subgroup.py"],
        False,
        [],
        "the selected subgroup algorithms, caches, representations, and lattice invariants are absent",
    ),
    (
        "rational-torsion-integration",
        ["src/lib/sage/modular/abvar/torsion_subgroup.py"],
        False,
        [],
        "rational torsion subgroup integration needed to distinguish rational cusp and rational cuspidal variants is absent",
    ),
    (
        "canonical-publication",
        ["src/lib/sage/modular/abvar/__init__.py"],
        False,
        [],
        "the canonical modular abvar package and publication surface are absent",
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
        "clusterId": "clu-000050",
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
