# M2 bounded feasibility: `clu-000075`

Disposition candidate: **`bounded-feasibility`**, lane-reviewed and awaiting
integration review.

This cluster is not an accepted implementation. It contains 20 public symbols
from `sage.calculus.calculus`, but the exact module is absent in the measured
Sage.js revision and 18 of the 20 selected names are absent from its global
surface. Existing Sage.js implementations of `limit`, `inverse_laplace`, an
expression Laplace method, and numerical integration are useful prerequisites;
they do not close the selected public API or its broader semantics.

## What the timeout means

The original 180-second trace timeout is an instrumentation failure, not a
measured slow `minpoly` call. Under the same pinned Sage 10.9 oracle, the exact
30-statement workflow completed without the Python profiler in 8.224 seconds
(4.82 sampled CPU seconds). The original profiler reached statement zero but
produced no statement result before a 30.134-second OS cap, after consuming
26.69 sampled CPU seconds. Its callback normalizes paths for every Python call,
which dominates this call-rich workflow.

That result repairs the evidence interpretation but does not make the cluster
implementable as one small change. The genuine measured blocker is the breadth
of provider replacement and public compatibility:

- twelve targeted Sage probes covered symbolic sum/product, Laplace and inverse
  Laplace, numerical integration, Maxima-string conversion, and every ordinary
  and Taylor limit-direction branch;
- every probe entered the pinned oracle's in-process
  `sage.interfaces.maxima_lib` boundary;
- no probe spawned a Maxima executable, so exec-only tracing would miss this
  provider path;
- Maxima remains an offline oracle only and is rejected as a Sage.js runtime,
  fallback, optional provider, or required test dependency.

The nine static Maxima clues are each resolved in
[`assessment.json`](assessment.json) by a forced source branch and its isolated
API measurement. These are not claimed as exact Python line-profile events.

## Finite follow-up

Every selected operation is assigned exactly once to one of eight work
packages:

1. public module and nine provider-free adapters;
2. bounded Maxima-output parser replacement;
3. source-owned Laplace transforms;
4. ordinary and Taylor limits;
5. finite/certified symbolic sums and products;
6. `nintegral`/`nintegrate` adapters over existing quadrature;
7. exact/numerical minimal-polynomial recognition with proof;
8. explicit policy for the optional online Mathematica helper.

Each package has prerequisites, a finite effort band, and an observable exit in
the machine-readable assessment. Each also binds its exact occurrences, a
deterministic benchmark ladder, independent invariant/certificate plan,
Linux/native-Windows policy, and a planning resource cap. The `minpoly` package
names two still-missing prerequisite receipt IDs rather than hiding them as
free-form assumptions. These ranges and caps are planning envelopes, not a
delivery promise or a symbolic-calculus throughput forecast.

## Evidence and reproduction

- [`scope.json`](scope.json) binds all 20 operations, 20 occurrences, nine
  clues, the frozen neighbor workflow, and the initial pending assessment.
- [`measurement.json`](measurement.json) retains the capped Sage workflow and
  provider probes, resource peaks, output hashes, and complete `execve` sets.
- [`sagejs-measurement.json`](sagejs-measurement.json) retains the dynamic
  current-surface results and the forbidden-dependency gate.
- [`assessment.schema.json`](assessment.schema.json) and
  [`test_feasibility.py`](test_feasibility.py) fail closed on stale receipts,
  unassigned operations, unresolved clues, false policy gates, or a changed
  compatibility gap.

Run deterministic local validation with:

```sh
python3 docs/sage-compatibility/m2/feasibility/clu-000075/generate_scope.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-000075/test_feasibility.py
```

Reproduce the capped Sage measurement on the provisioned compute worker with:

```sh
python3 docs/sage-compatibility/m2/feasibility/clu-000075/measure_sage.py \
  --sage-prefix /home/user/opt/sage-10.9 \
  --temp-root /home/user/tmp --jobs 8 \
  --output /home/user/artifacts/m2-clu-000075-measurement.json
```

After a clean Sage.js build, reproduce its surface measurement with:

```sh
node docs/sage-compatibility/m2/feasibility/clu-000075/measure_sagejs.cjs \
  /home/user/artifacts/m2-clu-000075-sagejs-measurement.json
```
