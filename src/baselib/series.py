# Exact univariate power and Laurent series backed by FLINT polynomials.
#
# The native polynomial stores coefficients relative to ``_shift``.  A finite
# ``_precision`` is an absolute exponent, so the element is known modulo
# O(variable^precision).  This makes valuation-sensitive precision propagation
# explicit and keeps all coefficient arithmetic in FLINT.
#
# Copyright (C) 2026 Sage.js contributors
# License: GPL-3.0-only

from __future__ import annotations

from typing import Any

import sagejs as sage
import sagejs.runtime as runtime


def _series_global(name: str) -> Any:
    value = runtime.reflect.get(runtime.global_object, name)
    if value is runtime.undefined:
        raise RuntimeError(name + " is not available in this runtime")
    return value


def _minimum_precision(left: Any, right: Any) -> Any:
    if left is None:
        return right
    if right is None:
        return left
    return min(left, right)


def _native_valuation(native_value: Any) -> int:
    return int(runtime.flint_backend().polyValuation(native_value))


def _legacy_series_polynomial(polynomial: Any) -> Any:
    """Construct the series family's transitional FLINT polynomial state.

    Canonical univariate polynomial elements own packed host-independent
    coefficients. Series have not migrated yet, so this audited ingress builds
    their private legacy representation without making it observable through
    the polynomial API.
    """
    return polynomial._legacy_polynomial_oracle_input()


def _series_base_is_field(base: sage.Parent) -> bool:
    kind = getattr(base, "_kind", None)
    if kind in ["QQ", "GF", "GF_EXTENSION"]:
        return True
    if kind == "ZMOD":
        method = runtime.reflect.get(base, "is_field")
        return bool(runtime.reflect.apply(method, base, []))
    return False


def _series_base_is_integral_domain(base: sage.Parent) -> bool:
    if base is sage.ZZ or _series_base_is_field(base):
        return True
    if getattr(base, "_kind", None) == "ZMOD":
        method = runtime.reflect.get(base, "is_integral_domain")
        return bool(runtime.reflect.apply(method, base, []))
    return False


def _series_base_fraction_field(base: sage.Parent) -> sage.Parent:
    if base is sage.ZZ:
        return sage.QQ
    if _series_base_is_field(base):
        return base
    raise ValueError("must be an integral domain")


@runtime.sequence_class
@runtime.lightweight_math_class
class SeriesElement(sage.Element):
    def __init__(
        self,
        parent: SeriesRingParent,
        native_value: Any,
        shift: int,
        precision: Any,
    ) -> None:
        self._parent = parent
        self._native = native_value
        self._shift = shift
        self._precision = precision
        runtime.object.freeze(self)

    def _native_is_zero(self) -> bool:
        return _native_valuation(self._native) < 0

    def _valuation_for_product(self) -> int:
        if not self._native_is_zero():
            return self._shift
        if self._precision is not None:
            return self._precision
        return 0

    def valuation(self) -> Any:
        if self._native_is_zero():
            if self._precision is not None:
                return self._precision
            return runtime.number.POSITIVE_INFINITY
        return self._shift

    def polynomial(self) -> Any:
        """Return the finite polynomial formed by the known coefficients."""
        if self._shift < 0:
            raise ValueError(
                "a Laurent series with negative valuation is not a polynomial"
            )
        polynomial = self._parent._polynomial_ring._from_native(self._native)
        return polynomial << self._shift

    def degree(self) -> int:
        """Return the degree of the known polynomial part, or `-1` for zero."""
        return self.polynomial().degree()

    def precision_absolute(self) -> Any:
        return self._precision

    prec = precision_absolute

    def __getitem__(self, exponent: Any) -> Any:
        exponent = runtime.normalize_integer(exponent)
        if runtime.jstype(exponent) != "number" or not runtime.number.isSafeInteger(
            exponent
        ):
            raise TypeError("series exponent must be an integer")
        index = exponent - self._shift
        if index < 0:
            return self._parent.base_ring()(0)
        coefficients = self._parent._polynomial_ring._from_native(
            self._native
        ).coefficients()
        if index >= len(coefficients):
            return self._parent.base_ring()(0)
        return coefficients[index]

    def padded_list(self, length: Any = None) -> list[Any]:
        if length is None:
            if self._precision is not None:
                length = max(0, self._precision)
            else:
                coefficients = self._parent._polynomial_ring._from_native(
                    self._native
                ).coefficients()
                length = max(0, self._shift + len(coefficients))
        length = int(length)
        if length < 0:
            raise ValueError("series coefficient length must be nonnegative")
        result = [self._parent.base_ring()(0) for _index in range(length)]
        coefficients = self._parent._polynomial_ring._from_native(
            self._native
        ).coefficients()
        for index in range(len(coefficients)):
            exponent = self._shift + index
            if exponent >= 0 and exponent < length:
                result[exponent] = coefficients[index]
        return result

    def list(self) -> list[Any]:
        """Return the low-to-high coefficient list of the polynomial part."""
        return self.polynomial().list()

    def monomial_coefficients(self, copy: bool = True) -> dict[Any, Any]:
        """Return the nonzero known coefficients keyed by exponent.

        The `copy` argument is accepted for Sage compatibility.  Series are
        immutable, but a fresh dictionary is returned in either case.
        """
        dictionary_constructor = runtime.reflect.get(runtime.global_object, "ρσ_dict")
        result = runtime.reflect.apply(dictionary_constructor, runtime.undefined, [])
        zero = self._parent.base_ring()(0)
        coefficients = self.list()
        for index in range(len(coefficients)):
            coefficient = coefficients[index]
            if coefficient != zero:
                result.__setitem__(index, coefficient)
        return result

    dict = monomial_coefficients

    def truncate(self, precision: Any = None) -> Any:
        """Return the polynomial part, optionally truncated below `precision`."""
        polynomial = self.polynomial()
        if precision is None:
            return polynomial
        precision = int(precision)
        return polynomial.truncate(precision)

    def truncate_powerseries(self, precision: Any) -> SeriesElement:
        """Return this series truncated to absolute precision `precision`."""
        precision = int(precision)
        if precision < 0:
            raise ValueError("power-series precision must be nonnegative")
        target_precision = _minimum_precision(self._precision, precision)
        polynomial = self.polynomial().truncate(precision)
        return self._parent(polynomial).add_bigoh(target_precision)

    def add_bigoh(self, precision: Any) -> SeriesElement:
        precision = int(precision)
        return self._parent._from_native(
            self._native,
            self._shift,
            _minimum_precision(self._precision, precision),
        )

    def _inflate(
        self,
        factor: Any,
        precision: Any = None,
    ) -> SeriesElement:
        factor = int(factor)
        if factor <= 0:
            raise ValueError("series inflation factor must be positive")
        target_precision = precision
        if target_precision is None and self._precision is not None:
            target_precision = self._precision * factor
        return self._parent._from_native(
            runtime.flint_backend().polyInflate(
                self._native, runtime.integer_bigint(factor)
            ),
            self._shift * factor,
            target_precision,
        )

    def _add_(self, other: SeriesElement) -> SeriesElement:
        shift = min(self._shift, other._shift)
        left_native = self._native
        right_native = other._native
        if self._shift > shift:
            left_native = runtime.flint_backend().polyShiftLeft(
                left_native,
                runtime.integer_bigint(self._shift - shift),
            )
        if other._shift > shift:
            right_native = runtime.flint_backend().polyShiftLeft(
                right_native,
                runtime.integer_bigint(other._shift - shift),
            )
        return self._parent._from_native(
            runtime.flint_backend().polyAdd(left_native, right_native),
            shift,
            _minimum_precision(self._precision, other._precision),
        )

    def _sub_(self, other: SeriesElement) -> SeriesElement:
        shift = min(self._shift, other._shift)
        left_native = self._native
        right_native = other._native
        if self._shift > shift:
            left_native = runtime.flint_backend().polyShiftLeft(
                left_native,
                runtime.integer_bigint(self._shift - shift),
            )
        if other._shift > shift:
            right_native = runtime.flint_backend().polyShiftLeft(
                right_native,
                runtime.integer_bigint(other._shift - shift),
            )
        return self._parent._from_native(
            runtime.flint_backend().polySub(left_native, right_native),
            shift,
            _minimum_precision(self._precision, other._precision),
        )

    def _mul_(self, other: SeriesElement) -> SeriesElement:
        if (self._native_is_zero() and self._precision is None) or (
            other._native_is_zero() and other._precision is None
        ):
            return self._parent(0)
        left_valuation = self._valuation_for_product()
        right_valuation = other._valuation_for_product()
        precision = None
        if self._precision is not None:
            precision = self._precision + right_valuation
        if other._precision is not None:
            precision = _minimum_precision(
                precision,
                other._precision + left_valuation,
            )
        shift = self._shift + other._shift
        if precision is None:
            native_value = runtime.flint_backend().polyMul(self._native, other._native)
        else:
            length = max(0, precision - shift)
            native_value = runtime.flint_backend().polyMullow(
                self._native,
                other._native,
                runtime.integer_bigint(length),
            )
        return self._parent._from_native(native_value, shift, precision)

    def _rmul_(self, scalar: Any) -> SeriesElement:
        """Multiply by a scalar after coercing it through the series parent."""
        return self._mul_(self._parent(scalar))

    def _truediv_(self, other: SeriesElement) -> SeriesElement:
        return self._mul_(other.inverse())

    def __add__(self, other: object) -> Any:
        return runtime.coercion_model.binOp("add", self, other)

    def __sub__(self, other: object) -> Any:
        return runtime.coercion_model.binOp("sub", self, other)

    def __mul__(self, other: object) -> Any:
        return runtime.coercion_model.binOp("mul", self, other)

    def __truediv__(self, other: object) -> Any:
        return runtime.coercion_model.binOp("truediv", self, other)

    def __neg__(self) -> SeriesElement:
        return self._parent._from_native(
            runtime.flint_backend().polyNeg(self._native),
            self._shift,
            self._precision,
        )

    def __pow__(self, exponent: int) -> SeriesElement:
        exponent = runtime.integer_bigint(exponent)
        if exponent < 0:
            return self.inverse() ** (-exponent)
        if exponent == 0:
            return self._parent(1)
        numeric_exponent = runtime.number(exponent)
        if self._native_is_zero():
            if self._precision is None:
                return self._parent(0)
            return self._parent._bigoh(int(self._precision * numeric_exponent))
        shift = int(self._shift * numeric_exponent)
        precision = None
        if self._precision is not None:
            precision = int(self._precision + (numeric_exponent - 1) * self._shift)
        if precision is None:
            native_value = runtime.flint_backend().polyPow(self._native, exponent)
        else:
            native_value = runtime.flint_backend().polyPowTrunc(
                self._native,
                exponent,
                runtime.integer_bigint(max(0, precision - shift)),
            )
        return self._parent._from_native(native_value, shift, precision)

    def inverse(self) -> SeriesElement:
        if self._native_is_zero():
            raise sage.ZeroDivisionError("inverse of zero series")
        relative_precision = None
        if self._precision is not None:
            relative_precision = self._precision - self._shift
        else:
            coefficients = self._parent._polynomial_ring._from_native(
                self._native
            ).coefficients()
            if len(coefficients) == 1:
                relative_precision = 1
            else:
                relative_precision = self._parent.default_prec()
        native_value = runtime.flint_backend().polyInvSeries(
            self._native,
            runtime.integer_bigint(relative_precision),
        )
        precision = None
        if (
            self._precision is not None
            or len(
                self._parent._polynomial_ring._from_native(self._native).coefficients()
            )
            != 1
        ):
            precision = relative_precision - self._shift
        target = self._parent._laurent_ring()
        return target._from_native(native_value, -self._shift, precision)

    __invert__ = inverse

    def integral(self, variable: Any = None) -> SeriesElement:
        """Return the zero-constant formal antiderivative."""
        if variable is not None and variable != self._parent.gen():
            raise ValueError("cannot integrate with respect to " + str(variable))
        polynomial = self.polynomial().integral()
        target_parent = self._parent
        if self._parent.base_ring() is sage.ZZ:
            integer_coefficients = []
            for coefficient in polynomial.coefficients():
                if coefficient.denominator() != 1:
                    raise TypeError("no conversion of this rational to integer")
                integer_coefficients.append(sage.ZZ(coefficient.numerator()))
            polynomial = self._parent._polynomial_ring._from_coefficients(
                integer_coefficients
            )
        elif polynomial.parent().base_ring() is not self._parent.base_ring():
            target_parent = PowerSeriesRing(
                polynomial.parent().base_ring(),
                self._parent.variable_name(),
                self._parent.default_prec(),
            )
        precision = None
        if self._precision is not None:
            precision = self._precision + 1
        answer = target_parent(polynomial)
        return answer if precision is None else answer.add_bigoh(precision)

    def reverse(self, precision: Any = None) -> SeriesElement:
        """Return the compositional reverse through the requested precision."""
        if self.valuation() != 1:
            raise ValueError("Series must have valuation one for reversion.")
        if precision is None or int(precision) == 0:
            precision = (
                self._parent.default_prec()
                if self._precision is None
                else self._precision
            )
        else:
            precision = int(precision)
            if precision < 0:
                raise ValueError("prec (= " + str(precision) + ") must be nonnegative")
            if self._precision is not None:
                precision = min(precision, self._precision)
        if precision == 1:
            raise IndexError("coefficient not known")
        base = self._parent.base_ring()
        leading = self[1]
        if base is sage.ZZ:
            target = PowerSeriesRing(
                sage.QQ,
                self._parent.variable_name(),
                self._parent.default_prec(),
            )
            polynomial = target._polynomial_ring._from_coefficients(
                [sage.QQ(value) for value in self.polynomial().coefficients()]
            )
            promoted = target._from_native(
                _legacy_series_polynomial(polynomial), 0, self._precision
            )
            reversed_promoted = promoted.reverse(precision)
            if leading != 1 and leading != -1:
                return reversed_promoted
            integer_coefficients = []
            for value in reversed_promoted.polynomial().coefficients():
                if value.denominator() != 1:
                    return reversed_promoted
                integer_coefficients.append(sage.ZZ(value.numerator()))
            integer_polynomial = self._parent._polynomial_ring._from_coefficients(
                integer_coefficients
            )
            return self._parent._from_native(
                _legacy_series_polynomial(integer_polynomial), 0, precision
            )
        coefficients = [base(0), base(1) / leading]
        outer_polynomial = self.polynomial()
        outer_derivative = outer_polynomial.derivative()
        approximation = self._parent._from_native(
            _legacy_series_polynomial(
                self._parent._polynomial_ring._from_coefficients(coefficients)
            ),
            0,
            min(2, precision),
        )
        current_precision = 2
        while current_precision < precision:
            current_precision = min(2 * current_precision, precision)
            approximation = self._parent._from_native(
                _legacy_series_polynomial(approximation.polynomial()),
                0,
                current_precision,
            )
            approximation -= (outer_polynomial(approximation) - self._parent.gen()) / (
                outer_derivative(approximation)
            )
        return approximation

    def pade(self, numerator_degree: Any, denominator_degree: Any) -> Any:
        """Return the Padé approximant of index `(m, n)`."""
        numerator_degree = int(numerator_degree)
        denominator_degree = int(denominator_degree)
        if numerator_degree < 0 or denominator_degree < 0:
            raise ValueError("Padé degrees must be nonnegative")
        required = numerator_degree + denominator_degree + 1
        if self._precision is not None and self._precision < required:
            raise ValueError("the precision of the series is not large enough")
        original_base = self._parent.base_ring()
        base = sage.QQ if original_base is sage.ZZ else original_base
        zero = base(0)
        coefficients = [base(self[index]) for index in range(required)]
        denominator_tail = []
        if denominator_degree:
            rows = []
            right_hand_side = []
            for offset in range(denominator_degree):
                exponent = numerator_degree + 1 + offset
                row = []
                for column in range(1, denominator_degree + 1):
                    source = exponent - column
                    row.append(coefficients[source] if source >= 0 else zero)
                rows.append(row)
                right_hand_side.append(-coefficients[exponent])
            matrix = _series_global("matrix")(base, rows)
            vector = _series_global("vector")(base, right_hand_side)
            denominator_tail = list(matrix.solve_right(vector))
        denominator = [base(1)] + denominator_tail
        numerator = []
        for exponent in range(numerator_degree + 1):
            coefficient = zero
            maximum = min(exponent, denominator_degree)
            for index in range(maximum + 1):
                coefficient += denominator[index] * coefficients[exponent - index]
            numerator.append(coefficient)
        while len(denominator) > 1 and denominator[len(denominator) - 1] == zero:
            denominator.pop()
        if len(denominator) == 1:
            return self._parent._polynomial_ring._from_coefficients(numerator)
        normalizer = base(1) / denominator[len(denominator) - 1]
        numerator = [coefficient * normalizer for coefficient in numerator]
        denominator = [coefficient * normalizer for coefficient in denominator]
        polynomial_ring = self._parent._polynomial_ring
        if original_base is sage.ZZ:
            common_denominator = runtime.bigint(1)
            for coefficient in numerator + denominator:
                value_denominator = runtime.integer_bigint(coefficient._denominator)
                common_denominator = runtime.native_mul(
                    runtime.bigint_divexact(
                        common_denominator,
                        runtime.bigint_gcd(common_denominator, value_denominator),
                    ),
                    value_denominator,
                )
            integers = []
            for coefficient in numerator + denominator:
                integers.append(
                    runtime.bigint_divexact(
                        runtime.native_mul(
                            runtime.integer_bigint(coefficient._numerator),
                            common_denominator,
                        ),
                        runtime.integer_bigint(coefficient._denominator),
                    )
                )
            content = runtime.bigint(0)
            for value in integers:
                content = runtime.bigint_gcd(content, value)
            integers = [runtime.bigint_divexact(value, content) for value in integers]
            numerator = [sage.ZZ(value) for value in integers[: len(numerator)]]
            denominator = [sage.ZZ(value) for value in integers[len(numerator) :]]
        return polynomial_ring._from_coefficients(
            numerator
        ) / polynomial_ring._from_coefficients(denominator)

    def _symbolic_(self, ring: Any) -> Any:
        """Convert an exact polynomial series to the requested symbolic ring."""
        if self._precision is not None:
            raise NotImplementedError(
                "symbolic big-O terms are not yet represented by Sage.js"
            )
        return ring(self.polynomial())

    def _eq_(self, other: SeriesElement) -> bool:
        return self._sub_(other)._native_is_zero()

    def __eq__(self, other: object) -> bool:
        return runtime.coercion_model.equals(self, other)

    def _bigoh(self) -> SeriesElement:
        return self._parent._bigoh(self.valuation())

    def __repr__(self) -> str:
        coefficients = self._parent._polynomial_ring._from_native(
            self._native
        ).coefficients()
        variable = self._parent.variable_name()
        one = self._parent.base_ring()(1)
        pieces = []
        for index in range(len(coefficients)):
            coefficient = coefficients[index]
            if coefficient == self._parent.base_ring()(0):
                continue
            exponent = self._shift + index
            if exponent == 0:
                term = str(coefficient)
            else:
                monomial = variable
                if exponent != 1:
                    monomial += "^" + str(exponent)
                if coefficient == one:
                    term = monomial
                elif self._parent.base_ring() is sage.QQ and coefficient == -one:
                    term = "-" + monomial
                else:
                    term = str(coefficient) + "*" + monomial
            if len(pieces) == 0:
                pieces.append(term)
            elif term.startswith("-"):
                pieces.append(" - " + term[1:])
            else:
                pieces.append(" + " + term)
        text = "".join(pieces)
        if self._precision is not None:
            bigoh = "O(" + variable + "^" + str(self._precision) + ")"
            text += (" + " if text else "") + bigoh
        return text if text else "0"

    __str__ = __repr__
    toString = __repr__


@runtime.callable_instance_class
class SeriesRingParent(sage.Parent):
    def __init__(
        self,
        base: sage.Parent,
        variable: str,
        default_precision: int,
        laurent: bool,
        sparse: bool = False,
    ) -> None:
        kind = "Laurent" if laurent else "Power"
        self._name = kind + " Series Ring in " + variable + " over " + str(base)
        self._base = base
        self._variable = variable
        self._default_precision = default_precision
        self._is_laurent = laurent
        self._is_sparse = sparse
        self._kind = "LaurentSeriesRing" if laurent else "PowerSeriesRing"
        self._construction = {
            "kind": "laurent_series" if laurent else "power_series",
            "base": base,
            "variable": variable,
            "default_precision": default_precision,
            "sparse": sparse,
        }
        self._polynomial_ring = sage.PolynomialRing(base, variable)

    def base_ring(self) -> sage.Parent:
        return self._base

    def variable_name(self) -> str:
        return self._variable

    def default_prec(self) -> int:
        return self._default_precision

    def is_sparse(self) -> bool:
        return self._is_sparse

    def is_dense(self) -> bool:
        return not self._is_sparse

    def ngens(self) -> int:
        return 1

    def is_field(self, proof: Any = True) -> bool:
        del proof
        return _series_base_is_field(self._base)

    def change_ring(self, base: sage.Parent) -> SeriesRingParent:
        return _series_ring(
            base,
            self._variable,
            self._default_precision,
            self._is_laurent,
            self._is_sparse,
        )

    def base_extend(self, base: sage.Parent) -> SeriesRingParent:
        return self.change_ring(base)

    def fraction_field(self) -> SeriesRingParent:
        if self.is_field():
            return self
        if not _series_base_is_integral_domain(self._base):
            raise ValueError("must be an integral domain")
        return self.change_ring(_series_base_fraction_field(self._base))

    def residue_field(self) -> sage.Parent:
        if not self.is_field():
            raise TypeError("the base ring is not a field")
        return self._base

    def uniformizer(self) -> SeriesElement:
        if not self.is_field():
            raise TypeError("the base ring is not a field")
        return self.gen()

    def _from_native(
        self,
        native_value: Any,
        shift: int = 0,
        precision: Any = None,
    ) -> SeriesElement:
        valuation = _native_valuation(native_value)
        if valuation < 0:
            return SeriesElement(
                self,
                _legacy_series_polynomial(self._polynomial_ring(0)),
                0,
                precision,
            )
        if valuation > 0:
            native_value = runtime.flint_backend().polyShiftRight(
                native_value, runtime.integer_bigint(valuation)
            )
            shift += valuation
        if precision is not None:
            length = precision - shift
            if length <= 0:
                return SeriesElement(
                    self,
                    _legacy_series_polynomial(self._polynomial_ring(0)),
                    0,
                    precision,
                )
            native_value = runtime.flint_backend().polyTruncate(
                native_value, runtime.integer_bigint(length)
            )
            valuation = _native_valuation(native_value)
            if valuation < 0:
                return SeriesElement(
                    self,
                    _legacy_series_polynomial(self._polynomial_ring(0)),
                    0,
                    precision,
                )
            if valuation > 0:
                native_value = runtime.flint_backend().polyShiftRight(
                    native_value, runtime.integer_bigint(valuation)
                )
                shift += valuation
        target = self
        if shift < 0 and not self._is_laurent:
            target = self._laurent_ring()
        return SeriesElement(target, native_value, shift, precision)

    def _serialization_coefficients(
        self,
        value: SeriesElement,
    ) -> list[Any]:
        """Return the finite coefficient polynomial used by SagePack."""
        return self._polynomial_ring._from_native(value._native).coefficients()

    def _from_serialized_series(
        self,
        coefficients: list[Any],
        shift: Any,
        precision: Any,
    ) -> SeriesElement:
        polynomial = self._polynomial_ring._from_coefficients(coefficients)
        return self._from_native(
            _legacy_series_polynomial(polynomial), int(shift), precision
        )

    def _bigoh(self, precision: int) -> SeriesElement:
        return SeriesElement(
            self,
            _legacy_series_polynomial(self._polynomial_ring(0)),
            0,
            int(precision),
        )

    def _laurent_ring(self) -> SeriesRingParent:
        if self._is_laurent:
            return self
        return LaurentSeriesRing(
            self._base,
            self._variable,
            self._default_precision,
            None,
            self._is_sparse,
        )

    def __call__(self, value: Any = 0) -> SeriesElement:
        if isinstance(value, SeriesElement):
            if value._parent is self:
                return value
            source = value._parent
            if (
                source.base_ring() is self._base
                and source.variable_name() == self._variable
            ):
                if not self._is_laurent and value._shift < 0:
                    raise TypeError(
                        "a Laurent series does not coerce to a power series"
                    )
                return self._from_native(
                    value._native,
                    value._shift,
                    value._precision,
                )
            raise TypeError("incompatible series rings")
        polynomial = self._polynomial_ring(value)
        return self._from_native(_legacy_series_polynomial(polynomial))

    def gen(self) -> SeriesElement:
        return self._from_native(_legacy_series_polynomial(self._polynomial_ring.gen()))

    def gens(self) -> Any:
        return runtime.math_tuple([self.gen()])

    def objgen(self) -> Any:
        return runtime.math_tuple([self, self.gen()])

    def objgens(self) -> Any:
        return runtime.math_tuple([self, runtime.math_tuple([self.gen()])])

    def _first_ngens(self, count: int) -> list[SeriesElement]:
        if count != 1:
            raise ValueError("a univariate series ring has exactly one generator")
        return [self.gen()]


ρσ_series_ring_cache = runtime.map()


def _series_ring(
    base: sage.Parent,
    variable: str,
    default_prec: int,
    laurent: bool,
    sparse: bool = False,
) -> SeriesRingParent:
    if base is not sage.ZZ and base is not sage.QQ and base._kind not in ["GF", "ZMOD"]:
        raise TypeError(
            "FLINT series currently support ZZ, QQ, and prime finite fields"
        )
    if not isinstance(variable, str) or not runtime.regexp(
        r"^[A-Za-z_][A-Za-z0-9_]*$"
    ).test(variable):
        raise TypeError("the series variable must be a valid identifier")
    default_prec = int(default_prec)
    if default_prec <= 0:
        raise ValueError("default precision must be positive")
    by_variable = ρσ_series_ring_cache.get(base)
    if by_variable is runtime.undefined:
        by_variable = runtime.map()
        ρσ_series_ring_cache.set(base, by_variable)
    key = (
        variable
        + ("|laurent|" if laurent else "|power|")
        + str(default_prec)
        + ("|sparse" if sparse else "|dense")
    )
    parent = by_variable.get(key)
    if parent is runtime.undefined:
        parent = SeriesRingParent(base, variable, default_prec, laurent, sparse)
        by_variable.set(key, parent)
    return parent


def _series_variable_name(value: Any) -> str:
    if (
        isinstance(value, (list, tuple))
        and len(value) == 1
        and isinstance(value[0], str)
    ):
        return value[0]
    if not isinstance(value, str):
        raise TypeError("a series ring has exactly one variable")
    return value


def PowerSeriesRing(
    base: sage.Parent,
    variable: Any = None,
    default_prec: int = 20,
    names: Any = None,
    sparse: bool = False,
) -> SeriesRingParent:
    if (
        variable is not None
        and runtime.jstype(variable) == "object"
        and variable[runtime.kwargs_symbol]
    ):
        names = variable.names
        if hasattr(variable, "default_prec"):
            default_prec = variable.default_prec
        if hasattr(variable, "sparse"):
            sparse = variable.sparse
        variable = None
    if names is not None:
        variable = names
    if variable is None:
        raise TypeError("a power-series variable name is required")
    return _series_ring(
        base,
        _series_variable_name(variable),
        default_prec,
        False,
        sparse,
    )


def LaurentSeriesRing(
    base: sage.Parent,
    variable: Any = None,
    default_prec: int = 20,
    names: Any = None,
    sparse: bool = False,
) -> SeriesRingParent:
    if (
        variable is not None
        and runtime.jstype(variable) == "object"
        and variable[runtime.kwargs_symbol]
    ):
        names = variable.names
        if hasattr(variable, "default_prec"):
            default_prec = variable.default_prec
        if hasattr(variable, "sparse"):
            sparse = variable.sparse
        variable = None
    if names is not None:
        variable = names
    if variable is None:
        raise TypeError("a Laurent-series variable name is required")
    return _series_ring(
        base,
        _series_variable_name(variable),
        default_prec,
        True,
        sparse,
    )


_puiseux_module_cache = runtime.undefined


def _puiseux_module() -> Any:
    global _puiseux_module_cache
    if _puiseux_module_cache is runtime.undefined:
        _puiseux_module_cache = __import__(
            "sage.rings.puiseux_series_ring",
            fromlist=["puiseux_series_ring"],
        )
    return _puiseux_module_cache


def PuiseuxSeriesRing(
    base: Any,
    variable: Any = None,
    default_prec: int = 20,
    names: Any = None,
    name: Any = None,
    sparse: bool = False,
) -> Any:
    return _puiseux_module().PuiseuxSeriesRing(
        base, variable, default_prec, names, name, sparse
    )


def big_oh(value: Any) -> Any:
    parent_kind = getattr(getattr(value, "_parent", None), "_kind", None)
    if isinstance(value, SeriesElement) or parent_kind == "PuiseuxSeriesRing":
        return value._bigoh()
    raise TypeError("O(...) currently requires a power, Laurent, or Puiseux series")


runtime.reflect.set(runtime.global_object, "O", big_oh)


runtime.set_class_repr(
    SeriesElement,
    "<class 'sage.rings.power_series_poly.PowerSeries_poly'>",
)
