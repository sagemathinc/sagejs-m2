#!/usr/bin/env node
"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

const { createSage } = require("../../../dist/tools/kernel.js");

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.keys(value)
        .sort()
        .map((key) => [key, canonical(value[key])]),
    );
  }
  return value;
}

async function main() {
  const outputIndex = process.argv.indexOf("--output");
  if (outputIndex < 0 || !process.argv[outputIndex + 1]) {
    throw new Error(
      "usage: capture-arrow-sagejs-figures.cjs --output PATH [--check]",
    );
  }
  const outputPath = path.resolve(process.argv[outputIndex + 1]);
  const check = process.argv.includes("--check");
  const expressions = {
    curve2: "arrow(path=[[(0,0),(.5,1),(1,0)]],head=2)",
    head0: "arrow((0,0),(1,1),head=0)",
    head1: "arrow((0,0),(1,1),head=1)",
    head2: "arrow((0,0),(1,1),head=2)",
    short0: "arrow((0,0),(1,1),head=2,arrowshorten=0)",
    short10: "arrow((0,0),(1,1),head=2,arrowshorten=10)",
  };
  const figures = {};
  const session = await createSage();
  try {
    for (const [name, expression] of Object.entries(expressions)) {
      const result = await session.evaluate(expression);
      if (result.display?.mime !== "application/vnd.plotly.v1+json") {
        throw new Error(`${name} did not produce a Plotly figure`);
      }
      figures[name] = result.display.data;
    }
  } finally {
    await session.close();
  }
  const canonicalFigures = canonical(figures);
  const figuresJson = JSON.stringify(canonicalFigures);
  const artifact = {
    schemaVersion: 1,
    artifactKind: "sagejs-m2-arrow-plotly-figures",
    clusterId: "clu-000876",
    expressions,
    figures: canonicalFigures,
    figuresSha256: crypto.createHash("sha256").update(figuresJson).digest("hex"),
  };
  const encoded = `${JSON.stringify(artifact, null, 2)}\n`;
  if (check) {
    if (!fs.existsSync(outputPath) || fs.readFileSync(outputPath, "utf8") !== encoded) {
      throw new Error(`Sage.js Arrow figure artifact differs: ${outputPath}`);
    }
    process.stdout.write(`Sage.js Arrow figures are current: ${outputPath}\n`);
  } else {
    fs.mkdirSync(path.dirname(outputPath), { recursive: true });
    fs.writeFileSync(outputPath, encoded);
    process.stdout.write(`Sage.js Arrow figures written to ${outputPath}\n`);
  }
}

main().catch((error) => {
  process.stderr.write(`${error.stack || error}\n`);
  process.exitCode = 1;
});
