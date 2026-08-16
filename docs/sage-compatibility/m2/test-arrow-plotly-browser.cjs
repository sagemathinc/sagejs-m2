#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const { chromium } = require("playwright-core");

const repositoryRoot = path.resolve(__dirname, "../../..");
const fixturePath = path.join(
  __dirname,
  "generated/implementations/clu-000876/arrow-sagejs-plotly.json",
);
const fixture = JSON.parse(fs.readFileSync(fixturePath, "utf8"));
const browserPath = [
  process.env.SAGEJS_CHROMIUM,
  "/usr/bin/chromium",
  "/usr/bin/chromium-browser",
  "/usr/bin/google-chrome",
].find((candidate) => candidate && fs.existsSync(candidate));

if (!browserPath) {
  process.stdout.write("Arrow Plotly browser test skipped: Chromium unavailable\n");
  process.exit(0);
}

function cosine(left, right) {
  const dot = left.x * right.x + left.y * right.y;
  const leftNorm = Math.hypot(left.x, left.y);
  const rightNorm = Math.hypot(right.x, right.y);
  return dot / (leftNorm * rightNorm);
}

function subtract(left, right) {
  return { x: left.x - right.x, y: left.y - right.y };
}

function distance(left, right) {
  return Math.hypot(left.x - right.x, left.y - right.y);
}

async function main() {
  assert.equal(fixture.artifactKind, "sagejs-m2-arrow-plotly-figures");
  assert.equal(fixture.clusterId, "clu-000876");
  const browser = await chromium.launch({
    executablePath: browserPath,
    headless: true,
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
  });
  try {
    const page = await browser.newPage({ viewport: { width: 500, height: 500 } });
    await page.addScriptTag({
      path: require.resolve("plotly.js-dist-min/plotly.min.js", {
        paths: [repositoryRoot],
      }),
    });
    const rendered = {};
    for (const [name, figure] of Object.entries(fixture.figures)) {
      rendered[name] = await page.evaluate(async (candidate) => {
        document.body.innerHTML = '<div id="plot"></div>';
        const layout = {
          ...candidate.layout,
          width: 400,
          height: 400,
          xaxis: { ...(candidate.layout?.xaxis || {}), range: [-1, 2] },
          yaxis: { ...(candidate.layout?.yaxis || {}), range: [-1, 2] },
        };
        const warnings = globalThis.Plotly.validate(candidate.data, layout) || [];
        await globalThis.Plotly.newPlot("plot", candidate.data, layout, {
          staticPlot: true,
        });
        const trace = document.querySelector(".scatterlayer .trace.scatter");
        const line = trace.querySelector("path.js-line");
        const matrixPoint = (point, matrix) => {
          const transformed = new DOMPoint(point.x, point.y).matrixTransform(matrix);
          return { x: transformed.x, y: transformed.y };
        };
        const markerGeometry = [...trace.querySelectorAll(".points path.point")]
          .map((node) => {
            const values = (node.getAttribute("d")?.match(/-?\d+(?:\.\d+)?/g) || [])
              .map(Number);
            if (values.length < 6) return null;
            const matrix = node.getCTM();
            const points = [0, 2, 4].map((index) =>
              matrixPoint({ x: values[index], y: values[index + 1] }, matrix),
            );
            const midpoint = {
              x: (points[1].x + points[2].x) / 2,
              y: (points[1].y + points[2].y) / 2,
            };
            return {
              tip: points[0],
              direction: {
                x: points[0].x - midpoint.x,
                y: points[0].y - midpoint.y,
              },
            };
          })
          .filter(
            (marker) =>
              marker && Math.hypot(marker.direction.x, marker.direction.y) > 1,
          );
        const lineMatrix = line.getCTM();
        const length = line.getTotalLength();
        const linePoint = (offset) =>
          matrixPoint(line.getPointAtLength(offset), lineMatrix);
        return {
          warnings,
          lineD: line.getAttribute("d"),
          lineStart: linePoint(0),
          lineStartNext: linePoint(Math.min(1, length)),
          lineEndPrevious: linePoint(Math.max(0, length - 1)),
          lineEnd: linePoint(length),
          markers: markerGeometry,
        };
      }, figure);
      assert.deepEqual(
        rendered[name].warnings.filter(
          (warning) => !["xaxis.mirror", "yaxis.mirror"].includes(warning.astr),
        ),
        [],
        `${name} unexpected Plotly warnings`,
      );
    }

    const straightDirection = subtract(
      rendered.head1.lineEnd,
      rendered.head1.lineStart,
    );
    assert.ok(
      cosine(rendered.head0.markers[0].direction, {
        x: -straightDirection.x,
        y: -straightDirection.y,
      }) > 0.999,
    );
    assert.ok(
      cosine(rendered.head1.markers[0].direction, straightDirection) > 0.999,
    );
    assert.equal(rendered.head2.markers.length, 2);
    assert.ok(
      cosine(rendered.head2.markers[0].direction, {
        x: -straightDirection.x,
        y: -straightDirection.y,
      }) > 0.999,
    );
    assert.ok(
      cosine(rendered.head2.markers[1].direction, straightDirection) > 0.999,
    );

    const curveStartDirection = subtract(
      rendered.curve2.lineStart,
      rendered.curve2.lineStartNext,
    );
    const curveEndDirection = subtract(
      rendered.curve2.lineEnd,
      rendered.curve2.lineEndPrevious,
    );
    assert.ok(
      cosine(rendered.curve2.markers[0].direction, curveStartDirection) > 0.99,
    );
    assert.ok(
      cosine(rendered.curve2.markers[1].direction, curveEndDirection) > 0.99,
    );

    assert.equal(rendered.short0.lineD, rendered.short10.lineD);
    assert.ok(
      Math.abs(
        distance(rendered.short0.markers[0].tip, rendered.short10.markers[0].tip) -
          5,
      ) < 0.05,
    );
    assert.ok(
      Math.abs(
        distance(rendered.short0.markers[1].tip, rendered.short10.markers[1].tip) -
          5,
      ) < 0.05,
    );
    process.stdout.write(
      "Arrow Plotly browser test passed; shaft-shortening difference remains explicit\n",
    );
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  process.stderr.write(`${error.stack || error}\n`);
  process.exitCode = 1;
});
