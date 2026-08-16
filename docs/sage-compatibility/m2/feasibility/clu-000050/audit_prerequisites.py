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
        "exact integer and rational foundations exist",
    ),
    (
        "dense-exact-matrices",
        ["src/baselib/matrix.py"],
        True,
        "dense exact matrix foundations exist without lattice parents",
    ),
    (
        "polynomial-core",
        ["src/baselib/polynomial.py"],
        True,
        "basic polynomial arithmetic exists",
    ),
    (
        "modular-dimension-helpers",
        ["src/lib/sage/modular/dims.py"],
        True,
        "dimension helpers exist without modular-symbol or abelian-variety parents",
    ),
    (
        "modular-abelian-variety-parent",
        ["src/lib/sage/modular/abvar/abvar.py"],
        False,
        "the canonical modular abelian variety parent and J0/J1 factories are absent",
    ),
    (
        "modular-symbols",
        ["src/lib/sage/modular/modsym/space.py"],
        False,
        "modular-symbol spaces and their integral structures are absent",
    ),
    (
        "congruence-subgroups",
        ["src/lib/sage/modular/arithgroup/congroup_gamma0.py"],
        False,
        "congruence-subgroup parents and cusp equivalence are absent",
    ),
    (
        "modular-cusps",
        ["src/lib/sage/modular/cusps.py"],
        False,
        "canonical modular cusp objects and coercions are absent",
    ),
    (
        "free-modules-and-lattices",
        ["src/lib/sage/modules/free_module.py"],
        False,
        "exact free-module, submodule, and lattice quotient protocols are absent",
    ),
    (
        "finite-subgroup-protocol",
        ["src/lib/sage/modular/abvar/finite_subgroup.py"],
        False,
        "finite subgroup parents, equality, containment, and order protocols are absent",
    ),
    (
        "eisenstein-cuspidal-decomposition",
        ["src/lib/sage/modular/modsym/ambient.py"],
        False,
        "ambient modular-symbol decomposition needed for cuspidal lattices is absent",
    ),
    (
        "abelian-variety-quotient-maps",
        ["src/lib/sage/modular/abvar/morphism.py"],
        False,
        "abelian-variety morphisms and quotient-map integration are absent",
    ),
    (
        "cuspidal-torsion-invariants",
        ["src/lib/sage/modular/abvar/cuspidal_subgroup.py"],
        False,
        "the selected subgroup algorithms, caches, representations, and lattice invariants are absent",
    ),
    (
        "portable-provider-replacements",
        ["src/lib/sage/libs/pari/convert_sage.py"],
        False,
        "portable ordinary-Python replacements for the measured PARI and Singular work are absent",
    ),
    (
        "category-parent-integration",
        ["src/lib/sage/categories/modules.py"],
        False,
        "module category, parent, and coercion integration required by exact lattices is absent",
    ),
    (
        "canonical-publication",
        ["src/lib/sage/modular/abvar/__init__.py"],
        False,
        "the canonical modular abvar package and publication surface are absent",
    ),
]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(repo: Path) -> dict[str, object]:
    rows = []
    for identifier, paths, expected, note in REQUIREMENTS:
        existing = [path for path in paths if (repo / path).is_file()]
        available = len(existing) == len(paths)
        if available != expected:
            raise RuntimeError(f"prerequisite drift: {identifier}={available}")
        rows.append(
            {
                "id": identifier,
                "paths": paths,
                "available": available,
                "evidence": [
                    {"path": path, "sha256": digest(repo / path)}
                    for path in existing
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
    encoded = json.dumps(generate(args.repo_root.resolve()), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit(f"stale prerequisite audit: {args.output}")
    else:
        args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
