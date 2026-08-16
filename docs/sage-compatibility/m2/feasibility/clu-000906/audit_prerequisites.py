#!/usr/bin/env python3
"""Generate the Sage.js prerequisite audit for linear-code part two."""

from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path

REQUIREMENTS = [
    ("finite-fields-and-matrices", ["src/baselib/builtins.py", "src/baselib/matrix.py"], True, "finite fields and dense matrix foundations exist"),
    ("basic-permutation-groups", ["src/baselib/groups.py"], True, "basic permutation groups exist without coding equivalence/canonicalization"),
    ("graph-core", ["src/baselib/graphs.py"], True, "graph objects exist without code coset-graph construction"),
    ("polynomial-core", ["src/baselib/polynomial.py"], True, "basic polynomial arithmetic exists"),
    ("abstract-linear-code", ["src/lib/sage/coding/linear_code.py"], False, "canonical selected class and module are absent"),
    ("code-encoders-decoders", ["src/lib/sage/coding/encoder.py", "src/lib/sage/coding/decoder.py"], False, "encoder/decoder registry and iteration protocols are absent"),
    ("code-enumeration", ["src/lib/sage/coding/codecan/autgroup_can_label.py"], False, "canonical labeling and automorphism machinery are absent"),
    ("gap-guava", ["src/lib/sage/libs/gap/libgap.py"], False, "GAP/Guava is forbidden and unavailable as a portable runtime provider"),
    ("designs", ["src/lib/sage/combinat/designs/incidence_structures.py"], False, "Assmus-Mattson design construction is absent"),
    ("matroids-tutte", ["src/lib/sage/matroids/linear_matroid.py"], False, "characteristic/Tutte polynomial code bridge is absent"),
    ("coding-invariant-polynomials", ["src/lib/sage/coding/code_bounds.py"], False, "zeta, Chinen, and characteristic polynomial support is absent"),
    ("coset-graphs", ["src/lib/sage/coding/codecan/codecan.py"], False, "coset graph and covering-radius infrastructure is absent"),
    ("galois-closure", ["src/lib/sage/coding/galois_closure.py"], False, "Galois closure and semilinear equivalence are absent"),
    ("module-composition", ["src/lib/sage/modules/with_basis/representation.py"], False, "module composition factor integration is absent"),
    ("code-derived-constructors", ["src/lib/sage/coding/linear_code_no_metric.py"], False, "puncture, extend, product, and construction-X parent semantics are absent"),
    ("canonical-publication", ["src/lib/sage/coding/__init__.py"], False, "coding package publication is absent")
]

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def generate(repo):
    rows=[]
    for identifier,paths,expected,note in REQUIREMENTS:
        existing=[p for p in paths if (repo/p).is_file()]; available=len(existing)==len(paths)
        if available != expected: raise RuntimeError(f"prerequisite drift: {identifier}={available}")
        rows.append({"id":identifier,"paths":paths,"available":available,"evidence":[{"path":p,"sha256":digest(repo/p)} for p in existing],"note":note})
    missing=[r["id"] for r in rows if not r["available"]]
    return {"schemaVersion":1,"artifactKind":"sagejs-m2-prerequisite-audit","clusterId":"clu-000906","requirements":rows,"summary":{"available":len(rows)-len(missing),"missing":len(missing),"missingIds":missing,"canonicalModulePublished":False,"completeSelectedSurfaceImplementableInClaim":False}}
def main():
    p=argparse.ArgumentParser();p.add_argument('--check',action='store_true');p.add_argument('--repo-root',type=Path,default=Path(__file__).resolve().parents[5]);p.add_argument('--output',type=Path,default=Path(__file__).with_name('prerequisite-audit.json'));a=p.parse_args(); encoded=json.dumps(generate(a.repo_root.resolve()),indent=2,sort_keys=True)+'\n'
    if a.check:
        if not a.output.is_file() or a.output.read_text()!=encoded: raise SystemExit(f"stale prerequisite audit: {a.output}")
    else:a.output.write_text(encoded)
    return 0
if __name__=='__main__':raise SystemExit(main())
