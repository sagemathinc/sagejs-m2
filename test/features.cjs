"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const zlib = require("node:zlib");

const oracle = require("../docs/sage-compatibility/m2/interface-feature/sage-10.9.json");
const { createSage } = require("../dist/tools/kernel.js");

async function repr(session, source) {
  return (await session.evaluate(source)).repr;
}

test("Feature and PythonModule match the Sage 10.9 cache and mask protocol", async () => {
  const session = await createSage({ mode: "python" });
  try {
    assert.equal(
      await repr(session, "PythonModule('sys').is_present()"),
      oracle.facts.pythonModule.presentRepr,
    );
    assert.equal(
      await repr(session, "PythonModule('sys').is_present().reason"),
      reprString(oracle.facts.pythonModule.presentReason),
    );
    assert.equal(
      await repr(
        session,
        "PythonModule('m2_feature_module_that_does_not_exist').is_present()",
      ),
      oracle.facts.pythonModule.missingRepr,
    );
    assert.equal(
      await repr(
        session,
        "PythonModule('m2_feature_module_that_does_not_exist').is_present().reason",
      ),
      reprString(oracle.facts.pythonModule.missingReason),
    );
    assert.equal(
      await repr(
        session,
        "PythonModule('m2_missing_parent.m2_missing_child').is_present().reason",
      ),
      reprString(oracle.facts.pythonModule.dottedMissingReason),
    );
    assert.equal(
      await repr(session, "PythonModule('sys') is PythonModule('sys')"),
      "True",
    );
    assert.equal(
      await repr(session, "PythonModule('sys') is PythonModule(name='sys')"),
      "False",
    );

    await session.evaluate(
      [
        "class M2CountingFeature(Feature):",
        "    calls = 0",
        "    def __new__(cls, name):",
        "        return Feature.__new__(cls, name)",
        "    def _is_present(self):",
        "        M2CountingFeature.calls += 1",
        "        return 7",
        "m2_counting = M2CountingFeature('m2_counting_feature')",
        "m2_first = m2_counting.is_present()",
        "m2_second = m2_counting.is_present()",
      ].join("\n"),
    );
    assert.equal(
      await repr(session, "m2_first"),
      oracle.facts.cacheAndHide.rawValueRepr,
    );
    assert.equal(await repr(session, "m2_first is m2_second"), "True");
    assert.equal(await repr(session, "M2CountingFeature.calls"), "1");

    await session.evaluate(
      "m2_counting.hide(); m2_hidden_first=m2_counting.is_present(); " +
        "m2_hidden_second=m2_counting.is_present()",
    );
    assert.equal(
      await repr(session, "m2_hidden_first"),
      oracle.facts.cacheAndHide.hiddenRepr,
    );
    assert.equal(
      await repr(session, "m2_hidden_first.reason"),
      reprString(oracle.facts.cacheAndHide.hiddenReason),
    );
    assert.equal(
      await repr(session, "m2_hidden_first is m2_hidden_second"),
      "False",
    );
    assert.equal(
      await repr(session, "m2_counting.resolution()"),
      reprString(oracle.facts.cacheAndHide.hiddenResolution),
    );
    assert.equal(await repr(session, "m2_counting.is_hidden()"), "True");
    assert.equal(
      await repr(session, "M2CountingFeature.calls"),
      String(oracle.facts.cacheAndHide.callsAfterCachedAndIsHidden),
    );
    assert.equal(
      await repr(
        session,
        "m2_counting.unhide(); m2_counting.is_present() is m2_first",
      ),
      "True",
    );

    await session.evaluate(
      [
        "class M2RequiredFeature(Feature):",
        "    def _is_present(self):",
        "        return FeatureTestResult(self, False, reason='oracle reason', resolution='oracle resolution')",
        "m2_required = M2RequiredFeature('m2_required')",
        "try:",
        "    m2_required.require()",
        "except FeatureNotPresentError as m2_error:",
        "    m2_error_text = str(m2_error)",
        "    m2_error_args = repr(m2_error.args)",
      ].join("\n"),
    );
    assert.equal(
      await repr(session, "m2_error_text"),
      reprString(oracle.facts.requireError),
    );
    assert.equal(
      await repr(session, "m2_error_args"),
      reprString(oracle.facts.requireErrorArgs),
    );
  } finally {
    await session.close();
  }
});

test("InterfaceFeature probes synthetic modules and caches the callable", async () => {
  const session = await createSage({ mode: "python" });
  try {
    await session.evaluate(
      [
        "import sys, types",
        "m2_feature_oracle = types.ModuleType('m2_feature_oracle')",
        "m2_probe_calls = []",
        "def m2_probe(expression):",
        "    m2_probe_calls.append(expression)",
        "m2_feature_oracle.probe = m2_probe",
        "class M2StableFailure:",
        "    def __call__(self, expression):",
        "        raise ValueError('bad evaluation')",
        "    def __str__(self):",
        "        return 'BAD_INTERFACE_REPR'",
        "m2_feature_oracle.bad = M2StableFailure()",
        "sys.modules['m2_feature_oracle'] = m2_feature_oracle",
      ].join("\n"),
    );

    assert.equal(
      await repr(
        session,
        "InterfaceFeature('probe', 'm2_feature_oracle') is " +
          "InterfaceFeature('probe', PythonModule('m2_feature_oracle'))",
      ),
      "True",
    );
    assert.equal(
      await repr(
        session,
        "InterfaceFeature.__classcall__(InterfaceFeature, 'probe', " +
          "'m2_feature_oracle') is InterfaceFeature('probe', " +
          "'m2_feature_oracle')",
      ),
      "True",
    );
    assert.equal(
      await repr(
        session,
        "type(InterfaceFeature('probe', 'm2_feature_oracle').module).__name__",
      ),
      reprString(oracle.facts.interface.moduleType),
    );
    await session.evaluate(
      "m2_interface=InterfaceFeature('probe','m2_feature_oracle'); " +
        "m2_interface_first=m2_interface.is_present(); " +
        "m2_interface_second=m2_interface.is_present()",
    );
    assert.equal(
      await repr(session, "m2_interface_first"),
      oracle.facts.interface.functionalRepr,
    );
    assert.equal(
      await repr(session, "m2_interface_first is m2_interface_second"),
      "True",
    );
    assert.equal(await repr(session, "m2_probe_calls"), "['2+3']");

    assert.equal(
      await repr(
        session,
        "InterfaceFeature('absent','m2_feature_oracle').is_present()",
      ),
      oracle.facts.interface.noAttributeRepr,
    );
    assert.equal(
      await repr(
        session,
        "InterfaceFeature('absent','m2_feature_oracle').is_present().reason",
      ),
      reprString(oracle.facts.interface.noAttributeReason),
    );
    assert.equal(
      await repr(
        session,
        "InterfaceFeature('bad','m2_feature_oracle').is_present().reason",
      ),
      reprString(oracle.facts.interface.brokenReason),
    );
    await session.evaluate(
      "m=InterfaceFeature('missing','m2_feature_module_that_does_not_exist'); " +
        "r=m.is_present()",
    );
    assert.equal(await repr(session, "r"), oracle.facts.interface.missingRepr);
    assert.equal(await repr(session, "r.feature is m.module"), "True");
  } finally {
    await session.close();
  }
});

test("named interface features and Regina join match the complete M2 oracle", async () => {
  const session = await createSage({ mode: "python" });
  try {
    assert.equal(
      await repr(session, "[f.name for f in all_features()]"),
      reprList(oracle.facts.allFeatures.names),
    );
    assert.equal(
      await repr(session, "all_features()"),
      oracle.facts.allFeatures.repr,
    );
    assert.equal(
      await repr(
        session,
        "[a is b for a,b in zip(all_features(), all_features())]",
      ),
      "[True, True, True, True, True, True, True, True, True]",
    );
    assert.equal(await repr(session, "Magma() is Magma()"), "True");
    assert.equal(
      await repr(session, "Regina().module.name"),
      reprString(oracle.facts.allFeatures.reginaModuleName),
    );
    assert.equal(
      await repr(
        session,
        "[f.name for f in Regina().module.joined_features()]",
      ),
      reprList(oracle.facts.allFeatures.reginaJoinedNames),
    );

    await session.evaluate(
      "m2_regina=Regina(); m2_regina.module.hide(); " +
        "m2_regina_hidden=m2_regina.module.is_present()",
    );
    assert.equal(await repr(session, "bool(m2_regina_hidden)"), "False");
    assert.equal(
      await repr(session, "m2_regina_hidden.reason"),
      "'Feature `sage.interfaces.regina` is hidden.'",
    );
    assert.equal(
      await repr(session, "m2_regina.module.resolution()"),
      "'Use method `unhide` to make it available again.'",
    );
    assert.equal(
      await repr(
        session,
        "m2_regina.module.unhide(); m2_regina.module._hidden",
      ),
      "False",
    );
  } finally {
    await session.close();
  }
});

test("JoinFeature inherits unambiguous metadata and rejects ambiguity", async () => {
  const session = await createSage({ mode: "python" });
  try {
    await session.evaluate(
      [
        "m2_join_inherited = JoinFeature('m2_join_inherited', (Feature('m2_join_child', spkg='m2-spkg', url='https://example.invalid/m2-join'),))",
        "m2_join_same = JoinFeature('m2_join_same_metadata', (Feature('m2_join_same_a', spkg='same-spkg', url='same-url'), Feature('m2_join_same_b', spkg='same-spkg', url='same-url')))",
        "try:",
        "    JoinFeature('m2_join_conflicting_spkg', (Feature('m2_join_spkg_a', spkg='spkg-a'), Feature('m2_join_spkg_b', spkg='spkg-b')))",
        "except ValueError as error:",
        "    m2_join_spkg_error = str(error)",
        "try:",
        "    JoinFeature('m2_join_conflicting_url', (Feature('m2_join_url_a', url='url-a'), Feature('m2_join_url_b', url='url-b')))",
        "except ValueError as error:",
        "    m2_join_url_error = str(error)",
        "m2_join_explicit = JoinFeature('m2_join_explicit', (Feature('m2_join_explicit_a', spkg='spkg-a', url='url-a'), Feature('m2_join_explicit_b', spkg='spkg-b', url='url-b')), spkg='join-spkg', url='join-url')",
      ].join("\n"),
    );

    const facts = oracle.facts.joinMetadata;
    assert.equal(await repr(session, "m2_join_inherited.spkg"), reprString(facts.inheritedSpkg));
    assert.equal(await repr(session, "m2_join_inherited.url"), reprString(facts.inheritedUrl));
    assert.equal(await repr(session, "m2_join_same.spkg"), reprString(facts.sameSpkg));
    assert.equal(await repr(session, "m2_join_same.url"), reprString(facts.sameUrl));
    assert.equal(await repr(session, "m2_join_spkg_error"), reprString(facts.conflictingSpkgError));
    assert.equal(await repr(session, "m2_join_url_error"), reprString(facts.conflictingUrlError));
    assert.equal(await repr(session, "m2_join_explicit.spkg"), reprString(facts.explicitSpkg));
    assert.equal(await repr(session, "m2_join_explicit.url"), reprString(facts.explicitUrl));
  } finally {
    await session.close();
  }
});

test("oracle binds exactly all selected operations and occurrences", () => {
  assert.equal(oracle.clusterId, "clu-003998");
  assert.equal(oracle.oracle.sageVersion, "10.9");
  assert.equal(oracle.coverage.operationIds.length, 15);
  assert.equal(new Set(oracle.coverage.operationIds).size, 15);
  assert.equal(oracle.coverage.occurrenceIds.length, 43);
  assert.equal(new Set(oracle.coverage.occurrenceIds).size, 43);

  const canonicalDirectory = path.join(
    __dirname,
    "../docs/sage-compatibility/generated/sage-10.9/clusters",
  );
  const selectedOperationIds = new Set(oracle.coverage.operationIds);
  const authoritativeOperations = [];
  for (const filename of fs
    .readdirSync(canonicalDirectory)
    .filter(
      (candidate) =>
        candidate.startsWith("canonical-operations-") &&
        candidate.endsWith(".jsonl.gz"),
    )) {
    const rows = zlib
      .gunzipSync(fs.readFileSync(path.join(canonicalDirectory, filename)))
      .toString("utf8")
      .trim()
      .split("\n");
    for (const row of rows) {
      const operation = JSON.parse(row);
      if (selectedOperationIds.has(operation.id)) {
        authoritativeOperations.push(operation);
      }
    }
  }
  assert.deepEqual(
    authoritativeOperations.map(({ id }) => id).sort(),
    [...oracle.coverage.operationIds].sort(),
  );
  assert.deepEqual(
    authoritativeOperations
      .flatMap(({ occurrenceIds }) => occurrenceIds)
      .sort(),
    [...oracle.coverage.occurrenceIds].sort(),
  );
});

test("canonical sage.features interfaces imports preserve module identity", async () => {
  const session = await createSage({ mode: "python" });
  try {
    const result = await session.evaluate(
      [
        "from sage.features.interfaces import InterfaceFeature as ImportedInterfaceFeature, Regina as ImportedRegina",
        "import sage.features as imported_features",
        "import sage.features.interfaces as imported_interfaces",
        "print(ImportedInterfaceFeature is InterfaceFeature)",
        "print(ImportedRegina is Regina)",
        "print(imported_features is imported_interfaces)",
        "print(imported_features.interfaces is imported_features)",
      ].join("\n"),
    );
    assert.equal(result.stdout.trim(), "True\nTrue\nTrue\nTrue");
  } finally {
    await session.close();
  }
});

function reprString(value) {
  if (value.includes("'") && !value.includes('"')) return JSON.stringify(value);
  return `'${value.replaceAll("\\", "\\\\").replaceAll("'", "\\'").replaceAll("\n", "\\n")}'`;
}

function reprList(values) {
  return `[${values.map(reprString).join(", ")}]`;
}
