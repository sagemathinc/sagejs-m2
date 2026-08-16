# M2 bounded feasibility: `clu-003290`

This directory proposes `bounded-feasibility` for the 15-operation local-frame
cluster. The exact operation, occurrence, selection, and workflow frame is in
`scope.json`; `assessment.json` binds the measured blockers and assigns every
operation exactly once to a finite implementation package.

The 180-second M2 trace timeout was caused by the tracer, not by LocalFrame.
On compute-vm, three fresh Sage 10.9 processes completed the frozen
five-statement workflow in 0.275--0.290 seconds after `sage.all` initialization.
A count-only profiler saw about 174,600 Python calls but only 17 calls in the
selected source module. The production profiler completed no statement within
a 20-second OS cap and had processed 250,000 events at 17.79 seconds because it
normalizes caller and callee paths before rejecting irrelevant modules. A
prefiltered control retained all 17 selected calls in 16 edge kinds and
completed in 2.96--3.02 seconds.

The actual implementation blocker is the absent representation stack: Sage.js
has none of the four selected owner families. The directly selected module has
1,489 physical lines and depends on topological manifold domains, vector
bundles/fibers/trivializations, finite-rank modules, bases/dual bases,
components, changes of basis, restriction identity, and point-evaluation
caches. This is dependency breadth, not exhaustion of the measured host; peak
sampled RSS was about 254 MiB. Reproduction is not disk-free: the measured Sage
10.9 environment is 5.41 GB, its source checkout is 292 MB, and the Sage.js
worktree is 1.09 GB. The plan reserves 2--6 GB scratch and up to 100 MiB
persistent evidence in addition to those separately measured inputs.

The finite follow-up is estimated at 180--420 implementer hours plus 60--140
integration hours, 14--36 CI CPU-hours, and 4--10 GiB peak RAM, with planning
uncertainty of roughly 50%. Every package carries a deterministic four-step
dimension/rank/chart/point benchmark ladder, Sage 10.9 output-equivalence
oracles, independent duality/cocycle invariants, and native
Linux/Windows/macOS policy. No new native dependency is selected; ordinary
source-transparent dynamic Python is the required fallback.

The reviewed boundary should remain separate from `clu-001090`. This cluster
owns topological vector-bundle local frames. `clu-001090` owns differentiable
scalar fields, maps, and forms. Their exact operation and occurrence sets are
disjoint; the related differentiable `VectorFrame` representation is not a
substitute for `LocalFrame`.

## Reproduction

Use the pinned Sage 10.9 environment. Each invocation is a fresh process; the
current-profiler case must retain an external OS timeout because its callback
can swallow the statement alarm.

```sh
SAGE_PREFIX=/home/user/opt/sage-10.9
HERE=docs/sage-compatibility/m2/feasibility/clu-003290

"$SAGE_PREFIX/bin/python" "$HERE/probe.py" --mode baseline
"$SAGE_PREFIX/bin/python" "$HERE/probe.py" --mode count-only
"$SAGE_PREFIX/bin/python" "$HERE/probe.py" --mode prefiltered
timeout --signal=TERM --kill-after=2s 20s \
  "$SAGE_PREFIX/bin/python" -u "$HERE/probe.py" --mode current
python "$HERE/generate_scope.py" --check
python "$HERE/collect_measurement.py" --check
python "$HERE/generate_assessment.py" --check
python "$HERE/test_feasibility.py"
```

`measurement.json` contains three fresh-process repetitions for the first
three modes, the capped current-profiler run, per-statement output hashes,
source metrics, peak-RSS samples, host details, and the negative Sage.js owner
surface scan. `evidenceReceipts` binds the exact pilot selection, workflow,
trace, static-clue, disposition, and native-provider artifacts by path, byte
count, SHA-256, selected-row count, and selected-row hash. No PARI, Singular,
GAP, or Maxima clue, import term, or dynamic call was found; all remain
forbidden as Sage.js runtimes.
