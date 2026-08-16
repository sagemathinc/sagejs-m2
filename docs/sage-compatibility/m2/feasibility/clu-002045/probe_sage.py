#!/usr/bin/env python3
"""Isolated Sage 10.9 semantic probes for ``clu-002045``."""

from __future__ import annotations

import json
import resource
import sys


def exception(callable_):
    try:
        callable_()
    except Exception as error:  # Sage behavior is the observation here.
        return {"type": type(error).__name__, "message": str(error)}
    return None


def interval(interval_value):
    return {
        "repr": repr(interval_value),
        "lower": repr(interval_value.lower()),
        "upper": repr(interval_value.upper()),
    }


def complex_box(value):
    return {
        "repr": repr(value),
        "real": interval(value.real()),
        "imag": interval(value.imag()),
        "parent": repr(value.parent()),
    }


def factory_and_class():
    from sage.rings.complex_interval_field import (
        ComplexIntervalField,
        ComplexIntervalField_class,
    )

    first = ComplexIntervalField()
    same = ComplexIntervalField(53)
    named = ComplexIntervalField(53, names="ignored")
    direct = ComplexIntervalField_class(53)
    element = first(1, 2)
    return {
        "defaultRepr": repr(first),
        "classModule": type(first).__module__,
        "className": type(first).__name__,
        "isInstance": isinstance(first, ComplexIntervalField_class),
        "cacheIdentity": first is same,
        "namesIgnoredIdentity": first is named,
        "directConstructorEqual": direct == first,
        "directConstructorIdentity": direct is first,
        "equalHashes": hash(direct) == hash(first),
        "elementAttributeModule": first.Element.__module__,
        "elementAttributeName": first.Element.__name__,
        "elementInstance": isinstance(element, first.Element),
    }


def field_properties():
    from sage.rings.complex_interval_field import ComplexIntervalField

    field = ComplexIntervalField(80)
    return {
        "repr": repr(field),
        "prec": field.prec(),
        "precision": field.precision(),
        "isExact": field.is_exact(),
        "isFieldDefault": field.is_field(),
        "isFieldNoProof": field.is_field(False),
        "characteristic": int(field.characteristic()),
        "ngens": field.ngens(),
        "to53Repr": repr(field.to_prec(53)),
        "to80Identity": field.to_prec(80) is field,
        "to125Precision": field.to_prec(125).precision(),
    }


def construction_and_middle():
    from sage.rings.complex_interval_field import ComplexIntervalField

    field = ComplexIntervalField(91)
    functor, base = field.construction()
    middle = field.middle_field()
    return {
        "functorRepr": repr(functor),
        "baseRepr": repr(base),
        "basePrecision": base.precision(),
        "reconstructs": functor(base) == field,
        "middleRepr": repr(middle),
        "middlePrecision": middle.precision(),
        "middleCached": field.middle_field() is middle,
    }


def generator_and_element():
    from sage.rings.complex_interval_field import ComplexIntervalField

    field = ComplexIntervalField(67)
    generator = field.gen()
    return {
        "generator": complex_box(generator),
        "explicitZeroSame": field.gen(0) == generator,
        "parentIdentity": generator.parent() is field,
        "square": complex_box(generator**2),
        "invalidGenerator": exception(lambda: field.gen(1)),
    }


def constants():
    from sage.rings.complex_interval_field import ComplexIntervalField

    field = ComplexIntervalField(100)
    return {
        "pi": complex_box(field.pi()),
        "zeta1": complex_box(field.zeta(1)),
        "zeta2": complex_box(field.zeta(2)),
        "zeta5": complex_box(field.zeta(5)),
        "zeta0": exception(lambda: field.zeta(0)),
        "zetaNegative": exception(lambda: field.zeta(-3)),
    }


def scientific_notation():
    from sage.rings.complex_interval_field import ComplexIntervalField

    field = ComplexIntervalField(53)
    field.scientific_notation(False)
    ordinary = repr(field((0.025, 2)))
    before = field.scientific_notation()
    set_result = field.scientific_notation(True)
    scientific = repr(field((0.025, 2)))
    after = field.scientific_notation()
    field.scientific_notation(False)
    restored = repr(field((0.025, 2)))
    return {
        "ordinary": ordinary,
        "before": before,
        "setterResult": set_result,
        "scientific": scientific,
        "after": after,
        "restored": restored,
    }


def random_elements():
    from sage.misc.randstate import set_random_seed
    from sage.rings.complex_interval_field import ComplexIntervalField

    field = ComplexIntervalField(53)
    set_random_seed(2045)
    bounded = field.random_element(10, 20)
    set_random_seed(2045)
    repeated = field.random_element(10, 20)
    real = bounded.real()
    imag = bounded.imag()
    return {
        "value": complex_box(bounded),
        "seedRepeat": bounded == repeated,
        "parentIdentity": bounded.parent() is field,
        "realWithinBounds": bool(real >= 10 and real <= 20),
        "imagWithinBounds": bool(imag >= 10 and imag <= 20),
    }


def rectangular_semantics():
    from sage.rings.complex_interval_field import ComplexIntervalField
    from sage.rings.real_mpfi import RealIntervalField

    field = ComplexIntervalField(53)
    real_field = RealIntervalField(53)
    box = field(real_field(-2, 2), real_field(3, 4))
    denominator = field(real_field(-1, 1), real_field(-1, 1))
    return {
        "box": complex_box(box),
        "boxEndpoints": [repr(value) for value in box.endpoints()],
        "boxContainsCorners": all(
            field(real, imag) in box for real in (-2, 2) for imag in (3, 4)
        ),
        "zeroInDenominator": bool(denominator.contains_zero()),
        "divisionByZeroBox": complex_box(field(1) / denominator),
        "overlapSelf": bool(box.overlaps(box)),
    }


def precision_enclosures():
    from sage.rings.complex_interval_field import ComplexIntervalField
    from sage.rings.rational_field import QQ

    observations = []
    for precision in (10, 53, 100, 256):
        value = ComplexIntervalField(precision)(QQ(1) / 3)
        real = value.real()
        observations.append(
            {
                "precision": precision,
                "box": complex_box(value),
                "containsExactThird": bool(QQ(1) / 3 in real),
                "diameter": repr(real.absolute_diameter()),
            }
        )
    return {"observations": observations}


CASES = {
    "factory-and-class": factory_and_class,
    "field-properties": field_properties,
    "construction-and-middle": construction_and_middle,
    "generator-and-element": generator_and_element,
    "constants": constants,
    "scientific-notation": scientific_notation,
    "random-elements": random_elements,
    "rectangular-semantics": rectangular_semantics,
    "precision-enclosures": precision_enclosures,
}


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in CASES:
        raise SystemExit(f"usage: {sys.argv[0]} CASE; cases={sorted(CASES)}")
    observation = CASES[sys.argv[1]]()
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print(
        json.dumps(
            {
                "observation": observation,
                "resource": {"maxRssKilobytes": usage.ru_maxrss},
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
