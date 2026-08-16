"""Capture the exact Sage 10.9 oracle for M2 cluster ``clu-000734``."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sage.all import GF, O, QQ, SR, ZZ, Infinity, PowerSeriesRing, factorial
from sage.version import version as sage_version


def raised(callable_value):
    try:
        callable_value()
    except Exception as error:
        return {"type": type(error).__name__, "message": str(error)}
    raise AssertionError("expected an exception")


def capture():
    ring = PowerSeriesRing(QQ, "t", default_prec=20)
    t = ring.gen()
    finite = 1 - 5 * t**3 + t**5 + O(t**7)
    left = t**4 + O(t**5)
    right = t**2 + O(t**3)

    reverse_source = 2 * t + 3 * t**2 - t**4 + O(t**5)
    catalan_source = t - t**2
    integer_ring = PowerSeriesRing(ZZ, "x")
    x = integer_ring.gen()
    integer_reverse_source = x - x**2 - 2 * x**4 + x**5 + O(x**6)
    nonunit_reverse_source = 2 * x - 4 * x**2 + x**4 - x**5 + O(x**6)
    integral_integer_source = 1 + 2 * x + 3 * x**2 + O(x**4)
    integral_nonintegral_source = 1 + x + O(x**3)
    integer_pade_source = 1 + 2 * x + x**2 + O(x**3)
    integer_pade_unit_source = 1 + x + x**2 + O(x**3)

    exp_series = ring([QQ(1) / factorial(index) for index in range(8)]).add_bigoh(8)

    mutable = PowerSeriesRing(GF(7), "u").gen()
    mutable_value = 3 + 6 * mutable**3 + O(mutable**5)
    mutable_value._unsafe_mutate(2, 1)
    mutable_value._unsafe_mutate(6, 1)

    symbolic_finite = ring([1, 2, 3, 4, 5]).add_bigoh(10)
    symbolic_polynomial = ring([1, 2, 3, 4, 5])
    symbolic_t = SR.var("t")

    return {
        "schemaVersion": 1,
        "clusterId": "clu-000734",
        "sageVersion": sage_version,
        "operationIds": [
            "op-0077ec6d608de83f96f102ce",
            "op-07d0a3f370efde2253cbd073",
            "op-1599685a313fae346f841725",
            "op-20ee19003d4cf79f5a8d3af6",
            "op-262beab444316e38a9cbc038",
            "op-402fba9df9bea280c3fc95bb",
            "op-5c3dc5275132fd9e9e6481cc",
            "op-71d285b6aff9f971cc27a124",
            "op-729bd5f400f3ec5291b109d9",
            "op-7fd13fc5935a28b9071e7ac5",
            "op-80a348594a38a4517ad6bdd2",
            "op-8fabb27c7119b73fd8479eaa",
            "op-9ff5bd16dd13b72aad69b432",
            "op-a35c75f5646cfe2a39c59cff",
            "op-cb65f6886fad068d83f8b63f",
        ],
        "facts": {
            "polynomial": str(finite.polynomial()),
            "valuation": str(finite.valuation()),
            "zeroValuation": str(ring(0).valuation()),
            "zeroValuationIsInfinity": ring(0).valuation() is Infinity,
            "bigOhValuation": str(O(t**7).valuation()),
            "degree": int(finite.degree()),
            "zeroDegree": int(O(t**7).degree()),
            "list": [str(value) for value in finite.list()],
            "monomialCoefficients": str(finite.monomial_coefficients()),
            "truncate": str(finite.truncate(4)),
            "truncatePowerSeries": str(finite.truncate_powerseries(4)),
            "integral": str(finite.integral()),
            "integralInteger": str(integral_integer_source.integral()),
            "integralIntegerParent": str(integral_integer_source.integral().parent()),
            "integralNonintegralError": raised(
                lambda: integral_nonintegral_source.integral()
            ),
            "subtraction": str(left - right),
            "multiplication": str(
                (1 + 17 * t + 15 * t**3 + O(t**5)) * (19 * t**10 + O(t**12))
            ),
            "rightScalarMultiplication": str(
                (mutable + 3 * mutable**4 + O(mutable**11)) * GF(7)(3)
            ),
            "reverse": str(reverse_source.reverse()),
            "reversePrecision3": str(reverse_source.reverse(precision=3)),
            "reversePrecision0": str(reverse_source.reverse(precision=0)),
            "reversePrecision1Error": raised(
                lambda: reverse_source.reverse(precision=1)
            ),
            "reverseNegativePrecisionError": raised(
                lambda: reverse_source.reverse(precision=-1)
            ),
            "catalanReverse8": str(catalan_source.reverse(precision=8)),
            "integerReverse": str(integer_reverse_source.reverse()),
            "nonunitIntegerReverse": str(nonunit_reverse_source.reverse()),
            "reverseValuationError": raised(lambda: (1 + t).reverse()),
            "pade33": str(exp_series.pade(3, 3)),
            "padeInteger11": str(integer_pade_source.pade(1, 1)),
            "padeInteger11Parent": str(integer_pade_source.pade(1, 1).parent()),
            "padeIntegerUnit11": str(integer_pade_unit_source.pade(1, 1)),
            "padeLowPrecisionError": raised(lambda: (t + O(t**6)).pade(4, 4)),
            "unsafeMutation": str(mutable_value),
            "symbolicFinite": str(SR(symbolic_finite)),
            "symbolicPolynomial": str(SR(symbolic_polynomial)),
            "symbolicPolynomialCoefficients": [
                str(SR(symbolic_polynomial).coefficient(symbolic_t, index))
                for index in range(5)
            ],
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", type=Path)
    arguments = parser.parse_args()
    payload = capture()
    encoded = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if arguments.check is not None:
        assert arguments.check.read_text() == encoded
    elif arguments.output is not None:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(encoded)
    else:
        print(encoded, end="")


if __name__ == "__main__":
    main()
