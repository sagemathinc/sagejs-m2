# M2 feasibility: `clu-000691` randstate

This directory closes the frozen `sage.misc.randstate` cluster as a
bounded-feasibility candidate. It does not claim an implementation.

## Exact scope and result

The authoritative scope contains 25 doctest-block operations and 150 runnable
occurrences, all from the pinned 39,542-byte Sage 10.9 `randstate.pyx` source.
The five representative operations in the pilot selection are not the whole
contract. The selected surface owns a canonical GMP state, a cached Python
`Random`, global and nested context routing, and synchronization with NTL,
PARI, GP, GAP, libGAP, and libc.

Five fresh Sage 10.9 processes on `compute-vm` reproduced every deterministic
core and provider result. The receipts cover zero, positive, negative, and
coerced seeds; the portable 31-bit stream; double and 128-bit child draws;
Python `Random` caching; nested normal and exceptional context restoration;
and real NTL, PARI, GP, GAP, and libGAP results. Benchmarks contain 25 samples
per workload. The libc stream is measured but deliberately marked
nonportable, matching Sage's documented contract.

Sage.js currently has no `sage.misc.randstate` module, state object, context
stack, or provider synchronization. Its public `random()` is a binary64 LCG
stream, whereas the selected Sage function is a GMP-backed 31-bit integer
stream. Existing matrix and other mathematical code consumes the current
Sage.js stream. Adding only a class wrapper or changing that public function
would silently split or perturb global state across the repository.

The resulting plan has eight closed packages, 36–65 total person-days and a
22–38 person-day critical path. It requires ordinary Python state ownership,
a portable GMP-compatible core, coherent migration of existing consumers,
real capability-gated provider bridges, SEA/resource accounting, and Linux
x64/arm64, macOS arm64, and native Windows x64 receipts. A partial
implementation is explicitly forbidden.

## Reproduce

```bash
python3 generate_scope.py
python3 collect_sagejs_baseline.py
python3 generate_assessment.py
python3 test_feasibility.py
```

The Sage oracle controller requires an initialized Sage 10.9 Python and an
environment in which Sage's bundled provider commands are on `PATH`:

```bash
python3 run_sage_probes.py \
  --sage-python /home/user/opt/sage-10.9/bin/python3.12 \
  --repetitions 5
```

The oracle binds the exact current `probe_case.py` bytes and SHA-256. The
focused suite fails closed if any generated document, source receipt, selected
operation or occurrence, provider result, package coverage, effort derivation,
or probe binding drifts.
