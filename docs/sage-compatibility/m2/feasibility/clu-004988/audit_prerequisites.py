#!/usr/bin/env python3
"""Generate the Sage.js prerequisite audit for lazy species."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

REQUIREMENTS = [
    ("integer-rational-rings", ["src/baselib/builtins.py"], ["ZZ", "QQ"], True, "basic coefficient domains exist"),
    ("integer-partitions", ["src/baselib/builtins.py"], ["Partitions"], True, "integer partition enumeration exists"),
    ("basic-permutation-groups", ["src/baselib/groups.py"], ["PermutationGroupElement", "PermutationGroupParent"], True, "basic permutation objects exist but do not supply the full Sage species action protocol"),
    ("graph-core", ["src/baselib/graphs.py"], ["Graph", "GraphGenerators"], True, "graph objects and generators exist"),
    ("lazy-coefficient-streams", ["src/lib/sage/data_structures/stream.py"], ["Stream_zero", "Stream_exact", "Stream_truncated", "Stream_function"], False, "canonical stream module and callable protocol are absent"),
    ("lazy-series-elements", ["src/lib/sage/rings/lazy_series.py"], ["LazyCompletionGradedAlgebraElement", "LazyModuleElement"], False, "lazy graded element hierarchy is absent"),
    ("lazy-series-parents", ["src/lib/sage/rings/lazy_series_ring.py"], ["LazyCompletionGradedAlgebra", "LazyPowerSeriesRing", "LazySymmetricFunctions"], False, "lazy series parent and completion protocols are absent"),
    ("polynomial-species", ["src/lib/sage/rings/species.py"], ["PolynomialSpecies", "_SymmetricGroup", "_label_sets"], False, "polynomial species basis and label-action protocol are absent"),
    ("symmetric-functions", ["src/lib/sage/combinat/sf/sf.py"], ["SymmetricFunctions"], False, "power-sum, homogeneous, and cycle-index algebra is absent"),
    ("set-partitions", ["src/lib/sage/combinat/set_partition.py"], ["SetPartitions"], False, "set-partition enumeration and objects are absent"),
    ("integer-vectors-subsets", ["src/lib/sage/combinat/integer_vector.py", "src/lib/sage/combinat/subset.py"], ["IntegerVectors", "subsets"], False, "weighted vector and subset combinatorics are absent"),
    ("named-permutation-groups", ["src/lib/sage/groups/perm_gps/permgroup_named.py"], ["AlternatingGroup", "CyclicPermutationGroup", "DihedralGroup", "SymmetricGroup"], False, "named groups with canonical actions and conjugacy data are absent"),
    ("gap-libgap", ["src/lib/sage/libs/gap/libgap.py"], ["libgap"], False, "forbidden runtime provider; ordinary-Python action/orbit fallback required"),
    ("tensor-category", ["src/lib/sage/categories/tensor.py"], ["tensor"], False, "tensor category construction is absent"),
    ("unique-representation", ["src/lib/sage/structure/unique_representation.py"], ["UniqueRepresentation"], False, "canonical construction and pickling identity protocol is absent"),
    ("lazy-species-module", ["src/lib/sage/rings/lazy_species.py"], ["LazyCombinatorialSpeciesElement", "LazyCombinatorialSpeciesMultivariate"], False, "selected canonical module is unpublished"),
]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(repo: Path) -> dict[str, object]:
    rows = []
    for identifier, paths, symbols, expected_available, note in REQUIREMENTS:
        existing = [path for path in paths if (repo / path).is_file()]
        available = len(existing) == len(paths)
        if available != expected_available:
            raise RuntimeError(f"prerequisite drift: {identifier}={available}")
        rows.append({"id": identifier, "paths": paths, "symbols": symbols, "available": available, "evidence": [{"path": path, "sha256": digest(repo / path)} for path in existing], "note": note})
    missing = [row["id"] for row in rows if not row["available"]]
    return {"schemaVersion": 1, "artifactKind": "sagejs-m2-prerequisite-audit", "clusterId": "clu-004988", "requirements": rows, "summary": {"available": len(rows) - len(missing), "missing": len(missing), "missingIds": missing, "canonicalModulePublished": False, "completeSelectedSurfaceImplementableInClaim": False}}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[5])
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("prerequisite-audit.json"))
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
