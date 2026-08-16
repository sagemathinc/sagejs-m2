#!/usr/bin/env python3
"""Pinned Sage 10.9 semantic probes for PuiseuxSeriesRing."""

from __future__ import annotations

import argparse
import json

from sage.all import GF, QQ, ZZ, LaurentSeriesRing, PuiseuxSeriesRing, Zmod


def error(callable_):
    try:
        callable_()
    except Exception as exc:  # exact public error fixture
        return {"type": type(exc).__name__, "message": str(exc)}
    raise AssertionError("expected operation to fail")


def parent_surface():
    ring = PuiseuxSeriesRing(QQ, "y")
    generator = ring.gen()
    return {
        "repr": repr(ring),
        "base": repr(ring.base_ring()),
        "variable": ring.variable_name(),
        "defaultPrec": int(ring.default_prec()),
        "gen": repr(generator),
        "genIdentity": generator is ring.gen(),
        "gens": repr(ring.gens()),
        "ngens": int(ring.ngens()),
        "laurent": repr(ring.laurent_series_ring()),
        "sparse": bool(ring.is_sparse()),
        "dense": bool(ring.is_dense()),
        "field": bool(ring.is_field()),
        "fractionFieldIdentity": ring.fraction_field() is ring,
        "residue": repr(ring.residue_field()),
        "uniformizer": repr(ring.uniformizer()),
        "badGenerator": error(lambda: ring.gen(1)),
    }


def coefficient_changes():
    ring = PuiseuxSeriesRing(ZZ, "t", 30)
    fraction = ring.fraction_field()
    return {
        "baseExtend": repr(ring.base_extend(QQ)),
        "changeRing": repr(ring.change_ring(QQ)),
        "fraction": repr(fraction),
        "fractionDefaultPrec": int(fraction.default_prec()),
        "notField": bool(ring.is_field()),
        "residueError": error(ring.residue_field),
        "uniformizerError": error(ring.uniformizer),
        "nonDomainFractionError": error(
            PuiseuxSeriesRing(Zmod(4), "t").fraction_field
        ),
    }


def finite_field_and_sparse():
    finite = PuiseuxSeriesRing(GF(17), "x")
    sparse_laurent = LaurentSeriesRing(QQ, "s", sparse=True)
    sparse = PuiseuxSeriesRing(sparse_laurent)
    return {
        "finiteResidue": repr(finite.residue_field()),
        "finiteField": bool(finite.is_field()),
        "sparse": bool(sparse.is_sparse()),
        "dense": bool(sparse.is_dense()),
        "underlyingIdentity": sparse.laurent_series_ring() is sparse_laurent,
        "uniqueRepresentation": PuiseuxSeriesRing(QQ, "x")
        is PuiseuxSeriesRing(QQ, name="x"),
    }


def rational_exponents():
    ring = PuiseuxSeriesRing(QQ, "y")
    y = ring.gen()
    first = y ** (QQ(1) / 2)
    mixed = y ** (QQ(1) / 2) + y ** (QQ(1) / 3)
    workflow = y ** (QQ(4) / 3) + y ** (-QQ(5) / 6)
    adapted = (y ** (-QQ(1) / 3) + 2 * y ** (QQ(1) / 5)).add_bigoh(
        QQ(1) / 2
    )
    return {
        "half": repr(first),
        "halfRamification": int(first.ramification_index()),
        "mixed": repr(mixed),
        "mixedRamification": int(mixed.ramification_index()),
        "mixedExponents": [str(value) for value in mixed.exponents()],
        "workflow": repr(workflow),
        "workflowRamification": int(workflow.ramification_index()),
        "bigoh2": repr(workflow.add_bigoh(2)),
        "bigoh1": repr(workflow.add_bigoh(1)),
        "adaptedPrecision": repr(adapted),
        "adaptedPrecisionValue": str(adapted.prec()),
        "normalizesIntegral": int((y ** (QQ(6) / 3)).ramification_index()),
        "nonMonomialRationalPower": error(lambda: mixed ** (QQ(1) / 2)),
    }


CASES = {
    "parent-surface": parent_surface,
    "coefficient-changes": coefficient_changes,
    "finite-field-and-sparse": finite_field_and_sparse,
    "rational-exponents": rational_exponents,
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=sorted(CASES))
    args = parser.parse_args()
    print(json.dumps(CASES[args.case](), sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
