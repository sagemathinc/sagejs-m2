# `clu-000260`: Expression operations (part 1)

M2 resolves this reviewed cluster as **bounded feasibility**, not as an accepted
Sage.js implementation. The exact scope is 27 public `Expression` methods and
27 occurrences. Sage.js at base commit
`b5629189bf2082d955358fdb7ff551cabad96176` has a useful Cortex-backed symbolic
core, but only `Expression.simplify` has the same method name; 26 selected
method names and the canonical `sage.symbolic.expression` publication are absent.
Name presence is not counted as compatibility: the pinned selected case returns
`cos(x)^2 + sin(x)^2` in Sage 10.9 and `1` in Sage.js.
Same-name global `log`, `solve`, and `tanh` helpers are explicitly not counted
as method compatibility.

## What the evidence establishes

- `scope.json` binds every operation, occurrence, assignment, source module,
  pilot-selection row, workflow, trace, provider callsite, and process event to
  the frozen Sage 10.9 corpus. It records that the original passing workflow is
  a neighboring `_complex_double_` doctest, not a semantic test of these methods.
- `sage-10.9-oracle.json` records one exact successful case per selected method,
  including input source, output type and representation, runtime, timing, and
  peak RSS from the dedicated compute VM.
- `sagejs-prerequisite-observation.json` replays the only same-name selected
  method and records its semantic mismatch rather than promoting an AST name
  intersection into a compatibility claim.
- `source-provenance.json` binds all public names to exact `expression.pyx`
  source spans. It exposes the `rational_simplify`,
  `hypergeometric_simplify`, and `nintegrate` aliases and preserves lexical
  provider names as clues only.
- `provider-measurement.json` runs the same semantic oracle under the M2 ELF
  interposer and `execve` tracing. The selected cases make zero covered
  GAP/PARI/Singular calls. This is deliberately qualified: Pynac/GiNaC and
  Python-level providers are outside that native collector.
- `benchmark-sage-10.9.json` records five four-step ladders with five measured
  repetitions after warmup, exact output stability, CPU/wall time, and RSS.
  The measured peak was under 290 MiB on x86-64 Linux; these are planning
  baselines, not Sage.js performance claims.

## Conclusion and implementation boundary

A leaf implementation in this docs-only lane would be unsound. Complete
compatibility needs a shared Expression/publication contract and six finite
implementation/acceptance packages covering elementary branches, relational
introspection, exact rational/polynomial bridges, normal forms, solve/numerical/
plot adapters, and integration. The closed DAG forecasts **115–201 person-days**
total and a **93–163 person-day critical path**. Every package requires ordinary
CPython-parseable semantics and the same fallback on Linux x64, Linux arm64,
native Windows x64, and macOS arm64; whole-CAS and subprocess fallbacks are not
an acceptance route.

The assessment remains fail-closed until `review-receipt.json` binds an
independent reviewer to the exact candidate commit and all reviewed file hashes.

## Reproduce

From the repository root:

```bash
python docs/sage-compatibility/m2/feasibility/clu-000260/generate_scope.py --check
python docs/sage-compatibility/m2/feasibility/clu-000260/audit_prerequisites.py --check
python docs/sage-compatibility/m2/feasibility/clu-000260/generate_assessment.py --check
python docs/sage-compatibility/m2/feasibility/clu-000260/test_feasibility.py
pnpm parallel:check
```

The pinned Sage probe and benchmark were run on `compute-vm` with
`/home/user/opt/sage-10.9/bin/python`. `capture_sage_10_9.py --check` compares
semantic fields only; timings remain informational.
