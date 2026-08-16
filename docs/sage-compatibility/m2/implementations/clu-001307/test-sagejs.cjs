"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const test = require("node:test");

const oracle = require("./sage-10.9-oracle.json");
const sageBenchmark = require("./benchmark-sage.json");
const sagejsBenchmark = require("./benchmark-sagejs.json");
const evidence = require("./evidence.json");
const { createSage } = require("../../../../../dist/tools/kernel.js");

async function repr(session, source) {
  return (await session.evaluate(source)).repr;
}

function pythonStringList(values) {
  return `[${values.map((value) => `'${value}'`).join(", ")}]`;
}

function pythonNumber(value) {
  return Number.isInteger(value) ? `${value}.0` : String(value);
}

function pythonRanges(values) {
  return `[${values.map((value) => `(${value.map(pythonNumber).join(", ")})`).join(", ")}]`;
}

function pythonLiteral(value) {
  if (value === null) return "None";
  return JSON.stringify(value);
}

function canonical(value) {
  if (Array.isArray(value)) {
    return `[${value.map(canonical).join(",")}]`;
  }
  if (value !== null && typeof value === "object") {
    return `{${Object.keys(value)
      .sort()
      .map((key) => `${JSON.stringify(key)}:${canonical(value[key])}`)
      .join(",")}}`;
  }
  return JSON.stringify(value);
}

test("Sage-compatible plot misc utilities", async () => {
  assert.equal(
    crypto
      .createHash("sha256")
      .update(`${canonical(oracle.facts)}\n`)
      .digest("hex"),
    oracle.factsSha256,
  );
  assert.deepEqual(
    sageBenchmark.results.map((result) => result.samples),
    [10, 100, 1000, 10000],
  );
  assert.deepEqual(
    sagejsBenchmark.results.map((result) => result.samples),
    [10, 100, 1000, 10000],
  );
  assert.equal("ratio" in sageBenchmark, false);
  assert.equal("ratio" in sagejsBenchmark, false);
  assert.equal(evidence.cluster.operationCount, 4);
  assert.equal(evidence.cluster.occurrenceCount, 4);
  assert.deepEqual(
    evidence.operationCoverage.map((entry) => entry.operationId).sort(),
    [
      "op-41c1352dbe32965335d7f0c9",
      "op-5f85feabb78c823f63816ed2",
      "op-c10459efe90df3aaecaf5f50",
      "op-de9dbbf6791c4b253017f93f",
    ],
  );

  const session = await createSage();
  try {
    assert.equal(
      await repr(session, "FastCallablePlotWrapper"),
      "<class 'sage.plot.misc.FastCallablePlotWrapper'>",
    );

    for (const fact of oracle.facts.styles) {
      const result = await session.evaluate(
        `get_matplotlib_linestyle(${pythonLiteral(fact.linestyle)}, ${pythonLiteral(fact.returnType)})`,
      );
      const expected =
        fact.result === null ? "" : `'${String(fact.result)}'`;
      assert.equal(result.repr, expected);
    }
    await assert.rejects(
      session.evaluate("get_matplotlib_linestyle('isthissage', 'long')"),
      new RegExp(oracle.facts.invalidStyle.message.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")),
    );
    await assert.rejects(
      session.evaluate("get_matplotlib_linestyle(3, 'short')"),
      new RegExp(oracle.facts.nonStringStyle.message.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")),
    );

    await session.evaluate(
      [
        "x,y,z=var('x y z')",
        "f(x,y)=x+y-z",
        "g(x,y)=x+y",
        "h(y)=-y",
        "class DuckCallable:",
        "    def is_callable(self): return True",
        "    def arguments(self): return (x,)",
        "    def variables(self): return (x,y)",
      ].join("\n"),
    );
    const unifySources = {
      "callable-and-free": "(f,g,h)",
      "callable-only": "(g,h)",
      "callable-plus-symbol": "(f,z)",
      "plain-expressions": "(x+y,x-y)",
      "single-expression": "x+y",
      "duck-lookalike": "DuckCallable()",
      constant: "5",
    };
    for (const fact of oracle.facts.unifyArguments) {
      assert.equal(
        await repr(
          session,
          `a,b=unify_arguments(${unifySources[fact.name]}); [str(v) for v in a]`,
        ),
        pythonStringList(fact.variables),
      );
      assert.equal(
        await repr(session, "[str(v) for v in b]"),
        pythonStringList(fact.freeVariables),
      );
    }

    await session.evaluate(
      "p,r,v=setup_for_eval_on_grid(x+y,[(x,-1,1),(y,-1,1)],plot_points=[4,9],return_vars=True)",
    );
    assert.equal(
      await repr(session, "p(float(0.25),float(0.25))"),
      String(oracle.facts.grid.explicit.valueAtQuarter),
    );
    assert.equal(
      await repr(session, "r"),
      pythonRanges(oracle.facts.grid.explicit.ranges),
    );
    assert.equal(
      await repr(session, "[str(t) for t in v]"),
      pythonStringList(oracle.facts.grid.explicit.variables),
    );

    await session.evaluate(
      "p,r,v=setup_for_eval_on_grid(x+y,[(y,1,-1),(x,-1,1)],plot_points=5,return_vars=True)",
    );
    assert.equal(
      await repr(session, "p(float(0.25),float(0.25))"),
      String(oracle.facts.grid.reversed.valueAtQuarter),
    );
    assert.equal(
      await repr(session, "r"),
      pythonRanges(oracle.facts.grid.reversed.ranges),
    );
    assert.equal(
      await repr(session, "[str(t) for t in v]"),
      pythonStringList(oracle.facts.grid.reversed.variables),
    );

    assert.equal(
      await repr(
        session,
        "setup_for_eval_on_grid(5,[(0,2)],plot_points=3)[0](float(0.25))",
      ),
      pythonNumber(oracle.facts.grid.constant.valueAtQuarter),
    );
    await session.evaluate(
      "m,mr=setup_for_eval_on_grid([lambda q:q^2,cos],[(-1,1)],plot_points=9)",
    );
    assert.equal(
      await repr(session, "[m[0](float(0.25)),m[1](float(0.25))]"),
      `[${oracle.facts.grid.mixed.valuesAtQuarter.join(", ")}]`,
    );
    assert.equal(
      await repr(session, "[callable(m[0]),type(m[1]).__name__]"),
      `[True, '${oracle.facts.grid.mixed.typeNames[1]}']`,
    );

    const errorSources = {
      plotPointsLength:
        "setup_for_eval_on_grid(x+y,[(x,-1,1),(y,-1,1)],plot_points=[4,9,10])",
      mixedRangeForms: "setup_for_eval_on_grid(x+y,[(1,-1),(y,-1,1)])",
      overlongRange:
        "setup_for_eval_on_grid(x+y,[(x,1,2),(y,0,1,0.2)])",
      duplicateVariables:
        "setup_for_eval_on_grid(x+y,[(x,1,-1),(x,-1,1)])",
      zeroRange: "setup_for_eval_on_grid(x+y,[(x,1,1),(y,-1,1)])",
    };
    for (const [name, fact] of Object.entries(oracle.facts.grid.errors)) {
      await assert.rejects(session.evaluate(errorSources[name]), (error) => {
        assert.match(error.message, new RegExp(fact.message.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
        return true;
      });
    }

    assert.equal(
      await repr(
        session,
        "w=FastCallablePlotWrapper(lambda q: complex(2,q),1e-8); w(1e-9)",
      ),
      "2.0",
    );
    assert.equal(
      await repr(
        session,
        "w=FastCallablePlotWrapper(lambda q: complex(2,q),1e-8); w(1e-7)",
      ),
      "NaN",
    );
    assert.equal(
      await repr(
        session,
        "def bad(q):\n    raise ValueError('bad')\nw=FastCallablePlotWrapper(bad,1e-8)\nw(1)",
      ),
      "NaN",
    );
  } finally {
    await session.close();
  }
});
