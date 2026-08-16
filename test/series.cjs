#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { spawnSync } = require("node:child_process");
const { resolve } = require("node:path");
const test = require("node:test");

const root = resolve(__dirname, "..");
const oracle = JSON.parse(
  readFileSync(
    resolve(
      root,
      "docs/sage-compatibility/m2/implementations/clu-000734/sage-10.9-oracle.json",
    ),
    "utf8",
  ),
);

function pythonString(value) {
  return JSON.stringify(value);
}

function run(source) {
  const result = spawnSync(
    process.execPath,
    [resolve(root, "bin", "sagejs"), "--python"],
    {
      cwd: root,
      encoding: "utf8",
      input: `${source}\n`,
      timeout: 120_000,
    },
  );
  if (result.error) throw result.error;
  assert.equal(result.status, 0, result.stderr || result.stdout);
  assert.equal(result.stderr.trim(), "", result.stderr || result.stdout);
  return result.stdout.trim().split("\n").at(-1);
}

test("clu-000734 matches the exact Sage 10.9 power-series oracle", () => {
  const expected = oracle.facts;
  const source = [
    'R = PowerSeriesRing(QQ, "t", default_prec=20)',
    "t = R.gen()",
    "finite = 1 - 5*t**3 + t**5 + O(t**7)",
    `assert str(finite.polynomial()) == ${pythonString(expected.polynomial)}`,
    `assert str(finite.valuation()) == ${pythonString(expected.valuation)}`,
    `assert str(R(0).valuation()) == ${pythonString(expected.zeroValuation)}`,
    `assert ${expected.zeroValuationIsInfinity ? "True" : "False"}`,
    "assert R(0).valuation() == Infinity",
    `assert str(O(t**7).valuation()) == ${pythonString(expected.bigOhValuation)}`,
    `assert finite.degree() == ${expected.degree}`,
    `assert O(t**7).degree() == ${expected.zeroDegree}`,
    `assert [str(value) for value in finite.list()] == ${JSON.stringify(expected.list)}`,
    `assert str(finite.monomial_coefficients()) == ${pythonString(expected.monomialCoefficients)}`,
    `assert str(finite.dict()) == ${pythonString(expected.monomialCoefficients)}`,
    `assert str(finite.truncate(4)) == ${pythonString(expected.truncate)}`,
    `assert str(finite.truncate_powerseries(4)) == ${pythonString(expected.truncatePowerSeries)}`,
    `assert str(finite.integral()) == ${pythonString(expected.integral)}`,
    'Z = PowerSeriesRing(ZZ, "x")',
    "x = Z.gen()",
    "integral_integer = (1 + 2*x + 3*x**2 + O(x**4)).integral()",
    `assert str(integral_integer) == ${pythonString(expected.integralInteger)}`,
    `assert str(integral_integer.parent()) == ${pythonString(expected.integralIntegerParent)}`,
    "try:",
    "    (1 + x + O(x**3)).integral()",
    "except TypeError as error:",
    `    assert str(error) == ${pythonString(expected.integralNonintegralError.message)}`,
    "else:",
    '    raise AssertionError("nonintegral ZZ antiderivative succeeded")',
    "left = t**4 + O(t**5)",
    "right = t**2 + O(t**3)",
    `assert str(left - right) == ${pythonString(expected.subtraction)}`,
    `assert str((1 + 17*t + 15*t**3 + O(t**5)) * (19*t**10 + O(t**12))) == ${pythonString(expected.multiplication)}`,
    'F = PowerSeriesRing(GF(7), "u")',
    "u = F.gen()",
    `assert str((u + 3*u**4 + O(u**11))._rmul_(GF(7)(3))) == ${pythonString(expected.rightScalarMultiplication)}`,
    "reverse_source = 2*t + 3*t**2 - t**4 + O(t**5)",
    `assert str(reverse_source.reverse()) == ${pythonString(expected.reverse)}`,
    `assert str(reverse_source.reverse(3)) == ${pythonString(expected.reversePrecision3)}`,
    `assert str(reverse_source.reverse(0)) == ${pythonString(expected.reversePrecision0)}`,
    "try:",
    "    reverse_source.reverse(1)",
    "except IndexError as error:",
    `    assert str(error) == ${pythonString(expected.reversePrecision1Error.message)}`,
    "else:",
    '    raise AssertionError("reverse accepted precision one")',
    "try:",
    "    reverse_source.reverse(-1)",
    "except ValueError as error:",
    `    assert str(error) == ${pythonString(expected.reverseNegativePrecisionError.message)}`,
    "else:",
    '    raise AssertionError("reverse accepted negative precision")',
    `assert str((t - t**2).reverse(8)) == ${pythonString(expected.catalanReverse8)}`,
    `assert str((x - x**2 - 2*x**4 + x**5 + O(x**6)).reverse()) == ${pythonString(expected.integerReverse)}`,
    `assert str((2*x - 4*x**2 + x**4 - x**5 + O(x**6)).reverse()) == ${pythonString(expected.nonunitIntegerReverse)}`,
    "try:",
    "    (1 + t).reverse()",
    "except ValueError as error:",
    `    assert str(error) == ${pythonString(expected.reverseValuationError.message)}`,
    "else:",
    '    raise AssertionError("reverse accepted valuation zero")',
    "exp_series = R([1, 1, QQ(1)/2, QQ(1)/6, QQ(1)/24, QQ(1)/120, QQ(1)/720, QQ(1)/5040]).add_bigoh(8)",
    `assert str(exp_series.pade(3, 3)) == ${pythonString(expected.pade33)}`,
    "integer_pade = (1 + 2*x + x**2 + O(x**3)).pade(1, 1)",
    `assert str(integer_pade) == ${pythonString(expected.padeInteger11)}`,
    `assert str(integer_pade.parent()) == ${pythonString(expected.padeInteger11Parent)}`,
    `assert str((1 + x + x**2 + O(x**3)).pade(1, 1)) == ${pythonString(expected.padeIntegerUnit11)}`,
    "try:",
    "    (t + O(t**6)).pade(4, 4)",
    "except ValueError as error:",
    `    assert str(error) == ${pythonString(expected.padeLowPrecisionError.message)}`,
    "else:",
    '    raise AssertionError("pade accepted insufficient precision")',
    "symbolic_polynomial = R([1, 2, 3, 4, 5])",
    "symbolic_result = symbolic_polynomial._symbolic_(SR)",
    "assert symbolic_result == SR(symbolic_polynomial.polynomial())",
    `assert [str(value) for value in symbolic_polynomial.polynomial().list()] == ${JSON.stringify(expected.symbolicPolynomialCoefficients)}`,
    'print("clu-000734-oracle-ok")',
  ].join("\n");
  assert.equal(run(source), "clu-000734-oracle-ok");
});

test("clu-000734 records bounded unsupported mutability and symbolic big-O", () => {
  const source = [
    'R = PowerSeriesRing(QQ, "t")',
    "t = R.gen()",
    "finite = 1 + t + O(t**5)",
    "try:",
    "    finite._unsafe_mutate(2, 1)",
    "except AttributeError:",
    "    pass",
    "else:",
    '    raise AssertionError("immutable series unexpectedly exposed unsafe mutation")',
    "try:",
    "    finite._symbolic_(SR)",
    "except NotImplementedError as error:",
    '    assert str(error) == "symbolic big-O terms are not yet represented by Sage.js"',
    "else:",
    '    raise AssertionError("finite symbolic series lost its big-O term")',
    'print("clu-000734-bounds-ok")',
  ].join("\n");
  assert.equal(run(source), "clu-000734-bounds-ok");
});
