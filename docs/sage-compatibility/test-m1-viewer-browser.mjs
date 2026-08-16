import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { extname, resolve } from "node:path";
import { promisify } from "node:util";
import { fileURLToPath } from "node:url";

const execFileAsync = promisify(execFile);
const repositoryRoot = resolve(fileURLToPath(new URL("../../", import.meta.url)));
const browser = ["/usr/bin/chromium", "/usr/local/bin/chromium-browser", "/usr/bin/google-chrome"].find(existsSync);

if (!browser) {
  console.log("m1-viewer browser test: skipped (Chromium unavailable)");
  process.exit(0);
}

const xss = "<img src=x onerror=globalThis.__m1ViewerInjected=true>";
const records = [
  {
    name: xss,
    declared: { type: "optional" },
    policyEvidence: { forbiddenProviderPackage: true, forbiddenDependencyPaths: [] },
    provenance: [{ path: "fixture/input.json", line: 1 }],
  },
  ...Array.from({ length: 60 }, (_, index) => ({
    name: `record-${String(index + 1).padStart(3, "0")}`,
    declared: { type: index % 2 ? "standard" : "optional" },
    policyEvidence: { forbiddenProviderPackage: false, forbiddenDependencyPaths: [] },
    provenance: [{ path: "fixture/input.json", line: index + 2 }],
  })),
];
const jsonl = Buffer.from(`${records.map((record) => JSON.stringify(record)).join("\n")}\n`);
const sha256 = createHash("sha256").update(jsonl).digest("hex");
const manifest = Buffer.from(JSON.stringify({
  schemaVersion: 1,
  artifacts: [{ name: "browser-records.jsonl", rows: records.length, bytes: jsonl.length, sha256 }],
}));
const requests = [];

const contentTypes = {
  ".css": "text/css; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
};

const server = createServer(async (request, response) => {
  const pathname = new URL(request.url, "http://127.0.0.1").pathname;
  requests.push(pathname);
  try {
    let body;
    if (pathname === "/fixture-manifest.json") body = manifest;
    else if (pathname === "/browser-records.jsonl") body = jsonl;
    else {
      const path = resolve(repositoryRoot, `.${decodeURIComponent(pathname)}`);
      if (!path.startsWith(`${repositoryRoot}/`)) throw new Error("path outside repository fixture server");
      body = await readFile(path);
    }
    response.writeHead(200, {
      "Content-Type": contentTypes[extname(pathname)] ?? "application/octet-stream",
      "Cache-Control": "no-store",
    });
    response.end(body);
  } catch {
    response.writeHead(404, { "Content-Type": "text/plain" });
    response.end("not found");
  }
});

await new Promise((resolveListen) => server.listen(0, "127.0.0.1", resolveListen));
const { port } = server.address();
const origin = `http://127.0.0.1:${port}`;
const params = new URLSearchParams({
  manifest: `${origin}/fixture-manifest.json`,
  dataset: "browser-records.jsonl",
  autoload: "1",
  page: "2",
  detail: "0",
});
const url = `${origin}/docs/sage-compatibility/m1-viewer.html?${params}`;
const profile = await mkdtemp(`${tmpdir()}/m1-viewer-chromium-`);

try {
  const { stdout: dom } = await execFileAsync(browser, [
    "--headless",
    "--no-sandbox",
    "--disable-gpu",
    "--disable-background-networking",
    "--disable-sync",
    `--user-data-dir=${profile}`,
    "--run-all-compositor-stages-before-draw",
    "--virtual-time-budget=6000",
    "--dump-dom",
    url,
  ], { maxBuffer: 12 * 1024 * 1024 });

  assert.ok(requests.includes("/fixture-manifest.json"), `custom manifest was not fetched over static HTTP; requests=${requests.join(",")}`);
  assert.ok(requests.includes("/browser-records.jsonl"), `selected JSONL was not fetched over static HTTP; requests=${requests.join(",")}`);
  assert.match(dom, /61 matching of 61 loaded · page 2 of 2/);
  assert.match(dom, /record-050/);
  assert.match(dom, /<dialog id="detail" open="">/);
  assert.match(dom, /Forbidden provider package/);
  assert.match(dom, /fixture\/input\.json/);
  assert.match(dom, /SHA-256 verified/);
  assert.match(dom, /&lt;img src=x onerror=globalThis\.__m1ViewerInjected=true&gt;/);
  assert.doesNotMatch(dom, /<img src=x onerror=/);
  assert.doesNotMatch(dom, /__m1ViewerInjected=true"><\/img>/);
  console.log("m1-viewer Chromium/static HTTP test: pass");
} finally {
  await new Promise((resolveClose) => server.close(resolveClose));
  await rm(profile, { recursive: true, force: true });
}
