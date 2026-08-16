# `clu-002493`: design-theory bounded feasibility

This lane preserves the current compatibility gap and turns it into seven finite,
fail-closed implementation packages. It does **not** claim that any of the 29
selected Sage APIs are implemented in Sage.js.

## Result

- Exact frozen scope: 29 public symbols, 29 occurrences, 12 Sage source files.
- The pilot passed only the neighboring `BIBD_201_6_1` workflow; it exercised
  none of the selected surface.
- All 58 historical GAP clues are selected-module neighbors and lie outside the
  selected definitions.
- Five fresh Sage 10.9 processes reproduced stable results for every selected
  call and two four-size benchmark ladders. The installed authority cannot
  construct `HigmanSimsDesign`: its optional GAP `design` package is absent, so
  the exact failure is retained and a future positive authority is mandatory.
- Five repetitions per selected call under Linux tracing observed stable semantic
  hashes and stable GMP, GAP, NTL, PARI, and Singular provider/function presence.
  Exact allocator-sensitive call counts are retained as diagnostic ranges: they
  are not reproducibility gates or approved Sage.js dependencies.
- Five fresh Sage.js processes show finite-field and matrix prerequisites work,
  while all 12 selected modules and all 29 selected symbols are absent.
- Estimated implementation effort is 86–150 implementer-days, with a derived
  critical path of 62–108 days. Each package has explicit resource, four-platform,
  same-source fallback, provider, benchmark, and certificate contracts.

No cross-runtime speed ratio is inferred because Sage.js cannot run the selected
workloads yet.

## Reproduce the bounded assessment

```bash
python3 docs/sage-compatibility/m2/feasibility/clu-002493/generate_scope.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-002493/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/feasibility/clu-002493/test_feasibility.py
```

Heavy authority reproduction belongs on `compute-vm` using the pinned Sage 10.9
installation and source checkout recorded in the JSON receipts. `run_sage_probes.py`,
`run_provider_probes.py`, and `run_sagejs_probe.py` each fail closed and require
five fresh-process runs where applicable.

## Non-blocking human review

The human-play surface is currently empty: there is no accepted design-theory API
to try in Sage.js. A reviewer can inspect `assessment.json`, especially
`compatibilityGap`, `authorityQualification`, `measuredFacts`, and `workPackages`,
and append observations to the M2 human-review ledger without blocking this lane.
Future implementation packages must add concrete `./bin/sagejs` examples there
only after their full selected operation set and platform/fallback receipts pass.

The bounded assessment at candidate commit
`2c91fea9fa392047cac6393035ec0b6e7566c058` received an independent read-only
approval after a fresh 5×29 provider reproduction. `review-receipt.json` records
the exact verdict and the earlier blocked single-count model it supersedes.
