"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");

const { createSage } = require("../dist/tools/kernel.js");

const oracle = JSON.parse(
  fs.readFileSync(
    path.join(
      __dirname,
      "../docs/sage-compatibility/m2/clusters/clu-003838/sage-10.9-oracle.json",
    ),
    "utf8",
  ),
);

// The selected operation is the SageObject test method.  These local oracle
// descriptors isolate that method from the separate abstract_method and
// lazy_attribute compatibility surfaces.
const descriptorFixtures = [
  "class OracleAbstractMethod:",
  "    def __init__(self, method, optional=False):",
  "        self.name = method.__name__",
  "        self.optional = optional",
  "    def __get__(self, instance, owner):",
  "        if instance is None:",
  "            return self",
  "        if self.optional:",
  "            return NotImplemented",
  "        raise NotImplementedError('abstract method ' + self.name)",
  "    def is_optional(self):",
  "        return self.optional",
  "def abstract_method(method=None, optional=False):",
  "    if method is None:",
  "        return lambda value: OracleAbstractMethod(value, optional)",
  "    return OracleAbstractMethod(method, optional)",
  "lazy_attribute = property",
].join("\n");

function expectedLine(label, observation) {
  if (observation.status === "passed") return `${label} passed`;
  return `${label} raised ${observation.type} ${observation.message}`;
}

test("SageObject abstract-method self-test matches Sage 10.9", async (t) => {
  const session = await createSage();
  t.after(() => session.close());

  const result = await session.evaluate(
    [
      descriptorFixtures,
      "def report(label, value):",
      "    try:",
      "        value._test_not_implemented_methods()",
      "    except BaseException as error:",
      "        print(label, 'raised', type(error).__name__, str(error))",
      "    else:",
      "        print(label, 'passed')",
      "class Abstract(SageObject):",
      "    @abstract_method",
      "    def required(self):",
      "        \"A required operation.\"",
      "class Concrete(Abstract):",
      "    def required(self):",
      "        return 1",
      "class Incomplete(Abstract):",
      "    pass",
      "class OptionalOnly(SageObject):",
      "    @abstract_method(optional=True)",
      "    def optional(self):",
      "        pass",
      "class OrdinaryNotImplemented(SageObject):",
      "    @lazy_attribute",
      "    def value(self):",
      "        raise NotImplementedError('not implemented')",
      "class MisleadingMessage(SageObject):",
      "    @property",
      "    def value(self):",
      "        raise NotImplementedError('unrelated abstract method marker')",
      "class CaseSensitiveMessage(SageObject):",
      "    @property",
      "    def value(self):",
      "        raise NotImplementedError('Abstract method marker')",
      "class OtherException(SageObject):",
      "    @property",
      "    def value(self):",
      "        raise RuntimeError('unrelated failure')",
      "class MultipleIncomplete(SageObject):",
      "    @abstract_method",
      "    def zeta(self):",
      "        pass",
      "    @abstract_method",
      "    def alpha(self):",
      "        pass",
      "class RecordingTester:",
      "    def __init__(self, instance):",
      "        self._instance = instance",
      "        self.messages = []",
      "    def fail(self, message):",
      "        self.messages.append(message)",
      "report('concrete', Concrete())",
      "report('incomplete', Incomplete())",
      "report('optional', OptionalOnly())",
      "report('ordinaryNotImplemented', OrdinaryNotImplemented())",
      "report('misleadingSubstring', MisleadingMessage())",
      "report('caseSensitiveSubstring', CaseSensitiveMessage())",
      "report('otherException', OtherException())",
      "report('firstFailureIsAlphabetical', MultipleIncomplete())",
      "multiple = MultipleIncomplete()",
      "tester = RecordingTester(multiple)",
      "multiple._test_not_implemented_methods(tester=tester)",
      "print('nonRaisingTester', tester.messages)",
      "print('optionalValue', OptionalOnly().optional is NotImplemented)",
      "print('descriptorRequired', Abstract.required.is_optional())",
      "print('descriptorOptional', OptionalOnly.optional.is_optional())",
    ].join("\n"),
  );

  const cases = oracle.cases;
  assert.equal(
    result.stdout.trim(),
    [
      expectedLine("concrete", cases.concrete),
      expectedLine("incomplete", cases.incomplete),
      expectedLine("optional", cases.optional),
      expectedLine("ordinaryNotImplemented", cases.ordinaryNotImplemented),
      expectedLine("misleadingSubstring", cases.misleadingSubstring),
      expectedLine("caseSensitiveSubstring", cases.caseSensitiveSubstring),
      expectedLine("otherException", cases.otherException),
      expectedLine(
        "firstFailureIsAlphabetical",
        cases.firstFailureIsAlphabetical,
      ),
      `nonRaisingTester [${cases.nonRaisingTester.messages
        .map((message) => `'${message}'`)
        .join(", ")}]`,
      "optionalValue True",
      "descriptorRequired False",
      "descriptorOptional True",
    ].join("\n"),
  );
});

test("selected seven-statement Sage doctest executes with its dependencies", async (t) => {
  const session = await createSage();
  t.after(() => session.close());

  const definitions = await session.evaluate(
    [
      descriptorFixtures,
      "class Abstract(SageObject):",
      "    @abstract_method",
      "    def bla(self):",
      "        \"returns bla\"",
      "class Concrete(Abstract):",
      "    def bla(self):",
      "        return 1",
      "class IncompleteConcrete(Abstract):",
      "    pass",
      "Concrete()._test_not_implemented_methods()",
    ].join("\n"),
  );
  assert.equal(definitions.stdout, "");
  await assert.rejects(
    session.evaluate("IncompleteConcrete()._test_not_implemented_methods()"),
    /AssertionError: Not implemented method: bla/,
  );

  const ordinary = await session.evaluate(
    [
      "class NotAbstract(SageObject):",
      "    @lazy_attribute",
      "    def bla(self):",
      "        raise NotImplementedError('not implemented')",
      "NotAbstract()._test_not_implemented_methods()",
    ].join("\n"),
  );
  assert.equal(ordinary.stdout, "");
});
