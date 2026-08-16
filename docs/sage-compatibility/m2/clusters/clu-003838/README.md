# M2 cluster `clu-003838`

This cluster contains one doctest-block operation with seven statements:
`SageObject._test_not_implemented_methods`. Its result is bounded feasibility,
not an accepted implementation. It requires no native dependency and does not
load GAP, Maxima, PARI, Singular, or any whole-CAS runtime.

The frozen Sage 10.9 oracle records both the selected example and adversarial
cases. In particular, Sage scans names
alphabetically, ignores ordinary
attribute failures, and reports only a `NotImplementedError` whose message
contains the case-sensitive text `abstract method`. This is a text test rather
than an `AbstractMethod` type test, so the fixture intentionally preserves the
upstream false-positive behavior for an unrelated matching message. A custom
tester whose `fail` method returns observes every missing method. Warning
filters are restored even when a `BaseException` propagates.

The architectural blocker is concrete: Sage.js currently publishes its
bootstrap class named `SageObject` as Python's `builtins.object`. Adding this
Sage-only method there changes every Python object. A prototype with that leak
passed the differential but was rejected. Creating a second class inside the
builtins bootstrap also fails before all class/type intrinsics are initialized.
The correct follow-up is a distinct `sage.structure.sage_object` type created
after bootstrap and published only through the Sage namespace. That lane must
also own the `InstanceTester` options boundary; `abstract_method` and
`lazy_attribute` remain separate compatibility dependencies.

The 17 historical provider clues are all module-neighbor clues below the
selected method, in unrelated conversion helpers. The original completed
workflow made zero provider-native calls and zero Python boundary calls. They
are therefore dispositioned as excluded module neighbors, not as dependencies
of this operation.

Reproduce the pinned oracle on the pilot VM with:

```sh
/home/user/opt/sage-10.9/bin/python \
  docs/sage-compatibility/m2/clusters/clu-003838/capture-sage-10.9.py
```

Validate the bounded result with:

```sh
node --test docs/sage-compatibility/m2/clusters/clu-003838/validate.cjs
pnpm test:baselib:strict
```

This is a reviewed bounded-feasibility result rather than a full acceptance.
No Sage.js source implementation is included, so platform implementation
receipts are deliberately pending rather than inferred from portable-looking
source.
