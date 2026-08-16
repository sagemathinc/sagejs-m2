# M2 bounded feasibility: `clu-001090`

This directory proposes `bounded-feasibility` for the 30-operation
differentiable-manifold cluster. The exact operation, occurrence, selection,
and workflow frame is in `scope.json`; `assessment.json` binds the measured
blockers and assigns every operation exactly once to a finite implementation
package.

The 180-second M2 trace timeout was caused by the tracer, not by this Sage
workflow. On compute-vm, three fresh Sage 10.9 processes completed the frozen
five-statement workflow in 0.278--0.303 seconds after `sage.all` initialization.
A count-only profiler saw about 174,000 Python calls but only seven calls in the
selected source module. The production profiler completed no statement within
a 20-second OS cap and had processed 250,000 events at 18.18 seconds because it
normalizes caller and callee paths before rejecting irrelevant modules. A
prefiltered control retained all seven selected calls and completed in
3.00--3.02 seconds.

The actual implementation blocker is the absent representation stack: Sage.js
has none of the six selected owner families, and the four directly selected
Sage modules alone contain 5,371 physical lines before manifold, chart, frame,
tensor, coercion, category, metric, and symbolic-coordinate prerequisites.
This is dependency breadth, not exhaustion of the measured host; peak sampled
RSS was about 254 MiB. Reproduction is not disk-free: the measured Sage 10.9
environment is 5.41 GB, its source checkout is 292 MB, and the Sage.js worktree
is 1.09 GB. The plan reserves 2--8 GB scratch and up to 100 MiB persistent
evidence in addition to those separately measured inputs.

The finite follow-up is estimated at 280--620 implementer hours plus 80--180
integration hours, 18--48 CI CPU-hours, and 4--12 GiB peak RAM, with planning
uncertainty of roughly 50%. Every package carries a deterministic four-step
dimension/chart/form-degree benchmark ladder, Sage 10.9 output-equivalence
oracles, independent calculus invariants, and native Linux/Windows/macOS
policy. No new native dependency is selected; ordinary source-transparent
dynamic Python is the required fallback.

The reviewed boundary should remain separate from `clu-003290`. This cluster
owns differentiable scalar fields, maps, and forms. `clu-003290` owns
topological vector-bundle local frames. Their exact operation and occurrence
sets are disjoint, although both ultimately depend on finite-rank basis and
component contracts.

## Reproduction

Use the pinned Sage 10.9 environment. Each invocation is a fresh process; the
current-profiler case must retain an external OS timeout because its callback
can swallow the statement alarm.

```sh
SAGE_PREFIX=/home/user/opt/sage-10.9
HERE=docs/sage-compatibility/m2/feasibility/clu-001090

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
