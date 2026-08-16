"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");

const { createSage } = require("../dist/tools/kernel.js");
const {
  createKernelEvaluatorAsync,
} = require("../dist/tools/kernel-evaluator.js");
const oracle = require("../docs/sage-compatibility/m2/clusters/clu-000073/sage-measurement.json");

const dataPath = path.join(
  __dirname,
  "../src/lib/conway_polynomials/CPimport.txt",
);

async function repr(session, source) {
  return (await session.evaluate(source)).repr;
}

test("complete bundled Conway data retains pinned preferred source", () => {
  const data = fs.readFileSync(dataPath);
  assert.equal(data.length, 1_328_858);
  assert.equal(
    crypto.createHash("sha256").update(data).digest("hex"),
    "fb8938b43c1a988c70ed1638a31bb86f571a7af363852513e839b4f172b2f108",
  );
  for (const [filename, expected] of [
    ["COPYING", "c35c4803a28e23c137940749e5a90626796dd83b48e0956a0d2e8b3208b248c5"],
    ["LICENSE", "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986"],
  ]) {
    const value = fs.readFileSync(path.join(path.dirname(dataPath), filename));
    assert.equal(crypto.createHash("sha256").update(value).digest("hex"), expected);
  }
});

test("ConwayPolynomials matches Sage 10.9 API and mapping semantics", async () => {
  const session = await createSage({ mode: "python" });
  const facts = oracle.cases.find(({ id }) => id === "cold-load").result;
  try {
    await session.evaluate(
      [
        "import conway_polynomials",
        "from sage.databases.conway import ConwayPolynomials, DictInMapping",
        "from pickle import dumps, loads",
        "c = ConwayPolynomials()",
      ].join("\n"),
    );
    assert.equal(await repr(session, "c"), facts.representative.repr);
    assert.equal(await repr(session, "len(c)"), "47090");
    assert.equal(await repr(session, "bool(c)"), "True");
    assert.equal(await repr(session, "next(iter(c))"), "(2, 1)");
    assert.equal(
      await repr(session, "c.polynomial(3, 21)"),
      `(${facts.representative.p3n21.join(", ")})`,
    );
    assert.equal(await repr(session, "c[60869, 3]"), "(60867, 2, 0, 1)");
    assert.equal(await repr(session, "c.degrees(60821)"), "[1, 2, 3, 4]");
    assert.equal(await repr(session, "c.degrees(10000019)"), "[]");
    assert.equal(await repr(session, "c.has_polynomial(97, 12)"), "True");
    assert.equal(await repr(session, "c.has_polynomial(60821, 5)"), "False");
    assert.equal(await repr(session, "2 in c.primes()"), "True");
    assert.equal(await repr(session, "10000019 in c.primes()"), "False");
    assert.equal(
      await repr(session, "c[60859]"),
      "{1: (60856, 1), 2: (3, 60854, 1), 3: (60856, 8, 0, 1), 4: (3, 32881, 3, 0, 1)}",
    );
    assert.equal(
      await repr(session, "conway_polynomials.database() is conway_polynomials.database()"),
      "True",
    );
    assert.equal(await repr(session, "loads(dumps(c)) == c"), "True");
    assert.equal(await repr(session, "type(c.keys()).__name__"), "'KeysView'");
    assert.equal(
      await repr(session, "repr(c.keys())"),
      '"KeysView(Frank Lübeck\'s database of Conway polynomials)"',
    );
    assert.equal(await repr(session, "type(c.items()).__name__"), "'ItemsView'");
    assert.equal(await repr(session, "type(c.values()).__name__"), "'ValuesView'");
    assert.equal(await repr(session, "c.get((60869, 3))"), "(60867, 2, 0, 1)");
    assert.equal(await repr(session, "c.get((97, 128), 'x')"), "'x'");
    assert.equal(await repr(session, "c == {}"), "False");

    await session.evaluate(
      [
        "errors = {}",
        "for name, expression in [('prime', lambda: c[10000019]), ('pair', lambda: c[97, 128]), ('polynomial', lambda: c.polynomial(97, 128))]:",
        "    try:",
        "        expression()",
        "    except Exception as error:",
        "        errors[name] = (type(error).__name__, str(error), repr(error.args))",
      ].join("\n"),
    );
    assert.equal(
      await repr(session, "errors['prime']"),
      '("KeyError", "10000019", "(10000019,)")'.replaceAll('"', "'"),
    );
    assert.equal(
      await repr(session, "errors['pair']"),
      '("KeyError", "(97, 128)", "((97, 128),)")'.replaceAll('"', "'"),
    );
    assert.equal(await repr(session, "errors['polynomial'][0]"), "'RuntimeError'");
    assert.equal(
      await repr(session, "errors['polynomial'][1]"),
      "'Conway polynomial over F_97 of degree 128 not in database.'",
    );
    await assert.rejects(session.evaluate("c[[97, 12]]"), (error) => {
      assert.equal(error.name, "TypeError");
      assert.equal(error.message, "unhashable type: 'list'");
      return true;
    });

    await session.evaluate(
      [
        "backing = {}",
        "view = DictInMapping(backing)",
        "backing[0] = 1",
        "try:",
        "    view[2] = 3",
        "except TypeError as error:",
        "    assignment_error = str(error)",
      ].join("\n"),
    );
    assert.equal(await repr(session, "view"), "{0: 1}");
    assert.equal(await repr(session, "(len(view), next(iter(view)), view[0])"), "(1, 0, 1)");
    assert.equal(await repr(session, "(bool(view), bool(DictInMapping({})))"), "(True, False)");
    assert.equal(await repr(session, "type(view.keys()).__name__"), "'KeysView'");
    assert.equal(await repr(session, "repr(view.keys())"), "'KeysView({0: 1})'");
    assert.equal(await repr(session, "type(view.items()).__name__"), "'ItemsView'");
    assert.equal(await repr(session, "repr(view.items())"), "'ItemsView({0: 1})'");
    assert.equal(await repr(session, "type(view.values()).__name__"), "'ValuesView'");
    assert.equal(await repr(session, "repr(view.values())"), "'ValuesView({0: 1})'");
    assert.equal(await repr(session, "(view.get(0), view.get(2, 'x'))"), "(1, 'x')");
    assert.equal(await repr(session, "view == {0: 1}"), "True");
    assert.equal(await repr(session, "view.keys() == {0}"), "True");
    assert.equal(await repr(session, "view.items() == {(0, 1)}"), "True");
    assert.equal(
      await repr(session, "assignment_error"),
      '"\'DictInMapping\' object does not support item assignment"',
    );

    assert.equal(await repr(session, "original_length = len(c); original_length"), "47090");
    assert.equal(
      await repr(
        session,
        "conway_polynomials.database()[10000019] = {1: (1, 1)}; (len(c), 10000019 in c.primes())",
      ),
      "(47090, True)",
    );
  } finally {
    await session.close();
  }
});

test("Conway data access fails deterministically without filesystem capability", async () => {
  const output = [];
  const evaluator = await createKernelEvaluatorAsync({
    mode: "python",
    onOutput: (text) => output.push(text),
  });
  Reflect.deleteProperty(globalThis, "__sagejs_host__");
  try {
    evaluator.evaluate(
      [
        "from sage.databases.conway import ConwayPolynomials",
        "try:",
        "    ConwayPolynomials()",
        "except RuntimeError as error:",
        "    print(str(error))",
      ].join("\n"),
    );
    assert.equal(
      output.join("").trim(),
      "Conway polynomial database data is unavailable in this runtime.",
    );
  } finally {
    evaluator.close();
  }
});
