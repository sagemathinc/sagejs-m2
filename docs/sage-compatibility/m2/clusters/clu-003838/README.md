# M2 cluster `clu-003838`

Disposition candidate: **`bounded-feasibility`**, awaiting independent
re-review. This is not an implementation or reviewed acceptance receipt.

This cluster contains one doctest-block operation with seven statements:
`SageObject._test_not_implemented_methods`. The deterministic assessment binds
all seven authoritative occurrence IDs and all 17 static provider clues. It
requires no native dependency and must not load GAP, Maxima, PARI, Singular, or
any whole-CAS runtime.

The frozen Sage 10.9 oracle records both the selected example and adversarial
cases. In particular, Sage scans names
alphabetically, ignores ordinary
attribute failures, and reports only a `NotImplementedError` whose message
contains the case-sensitive text `abstract method`. This is a text test rather
than an `AbstractMethod` type test, so the fixture intentionally preserves the
upstream false-positive behavior for an unrelated matching message. A custom
tester whose `fail` method returns observes every missing method. Warning
filters are restored even when `KeyboardInterrupt` propagates; the oracle
records the warning-filter list before and after that exit.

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
selected method, in unrelated conversion helpers. The completed selected
workflow made zero Python boundary calls and zero interposed GAP, PARI, or
Singular calls. The trace separately records 11 PARI and four Singular calls
during shared Sage initialization; none is attributed to this operation. The
ELF symbol frame does not cover Maxima, so Maxima is recorded as unmeasured,
not as a dynamic zero. Each clue has its own generated provider, path, line,
kind, owning conversion method, allowed `unreachable` disposition, reason, and
trace qualifier. Accessing those ordinary methods produces bound attributes;
the selected operation never calls their bodies. These qualified facts and
their compressed-artifact hashes are generated into the assessment.

## Finite implementation plan

The closed acyclic package graph contains five packages:

- distinct post-bootstrap `sage.structure.sage_object.SageObject` publication;
- `InstanceTester` and the complete `_tester(**options)` boundary;
- the `abstract_method` descriptor;
- the `lazy_attribute` descriptor;
- the selected method after all four prerequisites.

The derived forecast is 3.5--7 total person-days and a 2.5--5 person-day
critical path. Every package specifies an oracle, deterministic size ladder,
output-equivalence-before-timing rule, four-platform/fallback policy, resource
envelope, and exit criteria. The current implementation benchmark requirement
is explicitly false: this correctness helper has no performance-motivated
native path, though the future package retains an attribute-count regression
ceiling.

The implementation receipt is explicit rather than implied: comparative
benchmark and fallback executions are `not-run-no-implementation`; Linux x64
has feasibility evidence only, and all four implementation-platform receipts
remain pending. The required future path is the same ordinary dynamic Python
source everywhere, with no native capability or provider fallback.

[`assessment.source.json`](assessment.source.json) contains the human-reviewed
analysis. [`generate_assessment.py`](generate_assessment.py) binds it to the
frozen scope, Sage oracle, workflow result, provider/process traces, source-mode
proof, and [`review-receipt.json`](review-receipt.json), then generates both the
closed [`assessment.schema.json`](assessment.schema.json) and
[`assessment.json`](assessment.json). All evidence gates are derived; the
reviewed-disposition gate remains false until an independent reviewer accepts
the exact tip.

Reproduce the pinned oracle on the pilot VM with:

```sh
/home/user/opt/sage-10.9/bin/python \
  docs/sage-compatibility/m2/clusters/clu-003838/capture-sage-10.9.py
```

Validate the bounded result with:

```sh
python3 docs/sage-compatibility/m2/clusters/clu-003838/generate_assessment.py \
  --check
python3 -m unittest \
  docs/sage-compatibility/m2/clusters/clu-003838/test_feasibility.py
node --test docs/sage-compatibility/m2/clusters/clu-003838/validate.cjs
pnpm architecture:check
pnpm test:portable
pnpm test:baselib:strict
```

No Sage.js source implementation is included. Linux x64, Linux arm64, native
Windows x64, and macOS arm64 implementation receipts are therefore pending,
not inferred from portable-looking source. Reproduction needs the measured
5.41 GB Sage environment and 2.53 GB built worktree on the compute VM; the
small committed evidence does not make those external requirements negligible.
