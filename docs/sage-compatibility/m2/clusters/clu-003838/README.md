# M2 cluster `clu-003838`

This cluster contains one doctest-block operation with seven statements:
`SageObject._test_not_implemented_methods`. The implementation is ordinary,
strict Python in `src/baselib/builtins.py`; it introduces no native dependency
and does not load GAP, Maxima, PARI, Singular, or any whole-CAS runtime.

The frozen Sage 10.9 oracle records both the selected example and adversarial
cases. Focused Sage.js tests supply isolated descriptor fixtures because
`abstract_method` and `lazy_attribute` are separate compatibility surfaces,
not operations in this cluster. In particular, Sage scans names
alphabetically, ignores ordinary
attribute failures, and reports only a `NotImplementedError` whose message
contains the case-sensitive text `abstract method`. This is a text test rather
than an `AbstractMethod` type test, so the fixture intentionally preserves the
upstream false-positive behavior for an unrelated matching message. A custom
tester whose `fail` method returns observes every missing method.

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

Validate Sage.js with:

```sh
pnpm build
node --test test/sage-object-not-implemented.cjs
pnpm test:baselib:strict
```

Linux x64 implementation evidence is complete. Running the literal source
block without test-local fixtures remains gated on its two separate descriptor
dependencies. The portable implementation itself has no platform-specific
code, but Windows x64 and macOS arm64 receipts also remain integration gates.
