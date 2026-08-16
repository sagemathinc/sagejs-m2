# M2 bounded feasibility: `clu-003679`

Disposition candidate: **`bounded-feasibility`**, pending independent review.

This is not an implementation receipt. It binds all 15 frozen operations and
111 occurrences in `sage.quadratic_forms.ternary`, measures the complete pinned
Sage 10.9 helper layer, and turns the remaining compatibility gap into seven
finite packages.

## Result

The Sage algorithms are fast and structurally portable:

- the exact pinned module passes all 111 doctests in 0.06 seconds after test
  startup;
- five isolated semantic/certificate groups pass, with the slowest taking
  15.8 ms and the largest process RSS about 219 MiB;
- modular-zero enumeration scales from a 0.71 ms median at `p=101` to 16.9 ms
  at `p=5003`, returning exactly `p+1` normalized zeros;
- all 15 selected bodies occupy 970 nonblank lines in one 1,153-line Cython
  file. They use 38 scalar `cdef` declarations and four typed `long long`
  signatures, but no `cimport`, external-C declaration, pointer, or typed
  memoryview.

The exact static corpus contains no historical or focused provider clue. The
profiler-free ELF trace refines that negative static evidence: reduction,
scalar/vector helpers, mod-2 zeros, odd-zero expansion, form enumeration, and
p-neighbor construction record zero case-phase calls to covered PARI, GAP, or
Singular symbols. Only `pseudorandom_primitive_zero_mod_p` crosses PARI: one
`Zn_issquare` query and six CyPari clone/reference calls. The same seven calls
appear transitively through `_find_zeros_mod_p`. Maxima is outside the
collector frame, so it has no numeric zero claim.

The provider replacement is small—Euler's criterion or the existing Sage.js
finite-field square test. The larger blocker is current public semantics:
Sage.js has exact `xgcd`, `inverse_mod`, and matrix determinant support, but no
`TernaryQF`, no `sage.quadratic_forms.ternary` module, and none of the 15
selected bodies. The frozen occurrences construct, call, print, reduce, inspect
level/discriminant, and compare ternary forms and transformation matrices. A
port of the helper bodies alone would therefore be incomplete.

[`assessment.json`](assessment.json) closes that gap with seven packages:

1. selected `TernaryQF` value and independent certificate contract;
2. six exact scalar/vector/extension helpers;
3. certified Eisenstein reduction;
4. provider-free complete projective conic-zero enumeration;
5. exact-bounded level/discriminant form enumeration;
6. certified p-neighbor construction; and
7. public imports plus Linux x64/arm64, macOS arm64, and native Windows x64
   acceptance.

Every selected operation and occurrence is assigned exactly once. The package
graph is closed and acyclic. Each package has fixed benchmark axes, oracle and
certificate requirements, elapsed/RAM/disk/receipt caps, and a mandatory
ordinary CPython-parseable fallback. No handwritten native mathematical code
or architecture exception is planned. The estimated total is 26–46
implementer-days plus 8–17 integration-days; the critical path is 22–38 days.

## Evidence and reproduction

- [`scope.json`](scope.json) binds the exact M1 cluster, operations,
  occurrences, input shards, source, workflow, trace, and empty clue frames.
- [`measurement.json`](measurement.json) contains the Sage semantic,
  certificate, benchmark, resource, and 111-doctest receipts.
- [`provider-measurement.json`](provider-measurement.json) contains exact
  per-operation/group ELF provider functions, callers, offsets, and counts.
- [`source-analysis.json`](source-analysis.json) binds each selected source
  slice, call graph, scalar Cython declarations, and arithmetic hazards.
- [`sagejs-measurement.json`](sagejs-measurement.json) proves the current
  surface is absent and fails closed while core prerequisites pass.
- [`assessment-source.json`](assessment-source.json),
  [`generate_assessment.py`](generate_assessment.py), and
  [`assessment.schema.json`](assessment.schema.json) deterministically produce
  and constrain the final assessment.

Run the local deterministic gates:

```sh
python3 docs/sage-compatibility/m2/feasibility/clu-003679/generate_scope.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-003679/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/feasibility/clu-003679/test_feasibility.py
node docs/sage-compatibility/m2/feasibility/clu-003679/measure_sagejs.cjs /tmp/clu-003679-sagejs.json
```

Reproduce the retained Linux measurements on the provisioned VM:

```sh
/home/user/opt/sage-10.9/bin/python \
  docs/sage-compatibility/m2/feasibility/clu-003679/run_measurements.py \
  --repo-root . --sage-prefix /home/user/opt/sage-10.9 \
  --sage-source /home/user/repos/sage-10.9/src/sage/quadratic_forms/ternary.pyx \
  --output /home/user/artifacts/clu-003679/measurement.json

/home/user/opt/sage-10.9/bin/python \
  docs/sage-compatibility/m2/feasibility/clu-003679/run_provider_probes.py \
  --repo-root . --sage-prefix /home/user/opt/sage-10.9 \
  --temp-root /home/user/tmp \
  --output /home/user/artifacts/clu-003679/provider-measurement.json
```

The dedicated VM is ample for these Linux workloads (about 5.4 GB installed
Sage, 292 MB pinned source, and 553 MB remote worktree; roughly 495 GB was free
after measurement). It has no backups, so the bounded evidence and milestones
are pushed to GitHub. Native Windows and other target receipts require their
respective CI runners.
