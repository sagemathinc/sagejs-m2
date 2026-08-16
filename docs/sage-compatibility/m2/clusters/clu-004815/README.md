# M2 cluster `clu-004815`: doctest forker runner

Disposition: **independently reviewed `bounded-feasibility`**. This is not an implementation receipt.

The frozen authority is exactly 15 operations and 15 occurrences in
`sage.doctest.forker`, bound to the 112,357-byte Sage 10.9 source with SHA-256
`a6fcfedb58c01342b7094728c6a0514b2716947fc2be3427bd40b6b0b45e3829`.

The selected surface is not a safe portable leaf. It includes `SageSpoofInOut`
descriptor redirection and native-output capture, `TestResults`, warning
tracebacks, and the stateful `SageDocTestRunner` compilation, digest, reporting,
summary, exception, and aggregate-result protocols. The source also participates
in fork-worker coordination, signals, terminal process groups, and descriptor
control. Sage.js has no selected names or equivalent doctest runner foundation.

The pinned Linux x64 Sage 10.9 probe demonstrates incremental native descriptor
capture, idempotent start/stop, tuple and warning contracts, selected runner
signatures, and import-boundary provider deltas. Nine benchmark samples follow
two discarded warmups; median and peak RSS are receipt-bound. Linux arm64 and
native Windows x64 were probed separately. Windows Python has `os.dup2` but lacks
`os.fork` and `os.tcsetpgrp`; macOS arm64 remains unmeasured. Therefore no
complete four-platform implementation is claimed.

Five finite acyclic work packages exactly partition the selected operations.
Total effort is 59--108 person-days and the critical path is 56--102 days.

Validate with:

```sh
python3 docs/sage-compatibility/m2/clusters/clu-004815/generate_scope.py --check
python3 docs/sage-compatibility/m2/clusters/clu-004815/audit_prerequisites.py --check
python3 docs/sage-compatibility/m2/clusters/clu-004815/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/clusters/clu-004815/test_feasibility.py
pnpm parallel:check
```
