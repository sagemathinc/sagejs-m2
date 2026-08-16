"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");

const oracle = require("../docs/sage-compatibility/m2/implementations/clu-001307/sage-10.9-oracle.json");
const { createSage } = require("../dist/tools/kernel.js");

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

test("Sage-compatible plot misc utilities", async () => {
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

    await session.evaluate(
      [
        "x,y,z=var('x y z')",
        "f(x,y)=x+y-z",
        "g(x,y)=x+y",
        "h(y)=-y",
      ].join("\n"),
    );
    const unifySources = {
      "callable-and-free": "(f,g,h)",
      "callable-only": "(g,h)",
      "callable-plus-symbol": "(f,z)",
      "plain-expressions": "(x+y,x-y)",
      "single-expression": "x+y",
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
