#!/usr/bin/env python3
"""Pinned Sage 10.9 semantic probes for PuiseuxSeriesRing."""

from __future__ import annotations

import json
import os

try:
    from sage.all import GF, QQ, ZZ, LaurentSeriesRing, PuiseuxSeriesRing, Zmod
except ImportError:
    # Sage.js script mode supplies the same public constructors as builtins.
    pass


def error(callable_):
    try:
        callable_()
    except IndexError as exc:
        return {"type": "IndexError", "message": str(exc)}
    except ZeroDivisionError as exc:
        return {"type": "ZeroDivisionError", "message": str(exc)}
    except TypeError as exc:
        return {"type": "TypeError", "message": str(exc)}
    except ValueError as exc:
        return {"type": "ValueError", "message": str(exc)}
    except Exception as exc:  # fail closed on an unclassified public error
        return {"type": "unexpected", "message": str(exc)}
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
    rational = PuiseuxSeriesRing(QQ, "q")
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
        "invalidBaseExtendZZ": error(lambda: rational.base_extend(ZZ)),
        "invalidBaseExtendGF": error(lambda: rational.base_extend(GF(5))),
        "invalidBaseExtendZmod": error(lambda: rational.base_extend(Zmod(4))),
        "changeRingZZ": repr(rational.change_ring(ZZ)),
        "integerToFiniteBaseExtend": repr(ring.base_extend(GF(5))),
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


def element_lattice_and_construction():
    ring = PuiseuxSeriesRing(QQ, "y")
    y = ring.gen()
    # Sage materializes an invalid e=0 list-backed intermediate and reports
    # the zero denominator only during exponent-dependent observation.
    invalid_zero_ramification = ring([0, 1], e=0)
    zero_ramification_repr = error(lambda: repr(invalid_zero_ramification))
    existing_zero_ramification = repr(ring(y, e=0))
    rational_zero_ramification = repr(ring(QQ(1) / 2, e=0))
    one_zero_ramification = repr(ring(1, e=0))
    zero_zero_ramification = repr(ring(0, e=0))
    value = 1 + y ** (QQ(1) / 2)
    third = value.shift(QQ(1) / 3)
    half = value.shift(QQ(1) / 2)
    finite_monomial = y.add_bigoh(2)
    powered = finite_monomial ** (QQ(2) / 3)
    indexed = (y ** (QQ(1) / 2) + 2 * y ** (QQ(2) / 3)).add_bigoh(QQ(5) / 4)
    comparison = y ** (QQ(1) / 2) + y ** (QQ(1) / 3)
    approximation = comparison.add_bigoh(QQ(1) / 2)
    return {
        "original": repr(value),
        "thirdShift": repr(third),
        "thirdShiftIdentity": third == value,
        "thirdShiftRamification": int(third.ramification_index()),
        "halfShift": repr(half),
        "halfShiftRamification": int(half.ramification_index()),
        "positiveRationalPower": repr(powered),
        "positiveRationalPowerPrecision": str(powered.prec()),
        "negativeFiniteRationalPower": error(
            lambda: finite_monomial ** (-QQ(2) / 3)
        ),
        "rationalIndexHalf": repr(indexed[QQ(1) / 2]),
        "rationalIndexTwoThirds": repr(indexed[QQ(2) / 3]),
        "approximationEqualsSource": bool(approximation == comparison),
        "approximationEqualsReducedRamification": bool(
            approximation == y ** (QQ(1) / 3)
        ),
        "approximationDifferenceIsZero": bool(
            (approximation - y ** (QQ(1) / 3)).is_zero()
        ),
        "zeroRamificationIndex": int(invalid_zero_ramification.ramification_index()),
        "zeroRamificationLaurent": repr(invalid_zero_ramification.laurent_part()),
        "zeroRamificationList": repr(invalid_zero_ramification.list()),
        "zeroRamificationRepr": zero_ramification_repr,
        "existingPuiseuxZeroRamification": existing_zero_ramification,
        "rationalZeroRamification": rational_zero_ramification,
        "oneZeroRamification": one_zero_ramification,
        "zeroZeroRamification": zero_zero_ramification,
        "negativeRamification": repr(ring([0, 1], e=-1)),
    }


CASES = {
    "parent-surface": parent_surface,
    "coefficient-changes": coefficient_changes,
    "finite-field-and-sparse": finite_field_and_sparse,
    "rational-exponents": rational_exponents,
    "element-lattice-and-construction": element_lattice_and_construction,
}


def main():
    case = os.environ.get("SAGEJS_PUISEUX_CASE", "")
    if case not in CASES:
        raise SystemExit("SAGEJS_PUISEUX_CASE must select a declared case")
    print(json.dumps(CASES[case](), sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
