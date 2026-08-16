# `clu-003390`: lazy-species arithmetic product

This directory is the deterministic M2 bounded-feasibility candidate for the
frozen cluster `clu-003390`. The authority contains exactly one operation and
seven occurrences: the doctest group for
`LazyCombinatorialSpeciesElement.arithmetic_product` in Sage 10.9.

The candidate does not implement the method. Sage.js has exact rational and
integer arithmetic plus a useful finite permutation-group surface, but it has
none of the public lazy-species parent, molecular `PolynomialSpecies` value,
coefficient-stream, set/cycle/restriction, or arithmetic-product
representations. The pinned workflow also proves that the selected coefficient
path is not provider-free: it records 148,832 GAP calls and explicitly reaches
`DirectProduct`, `Cartesian`, `ActionHomomorphism`, and `Image`. Hard-coding the
three degree-six strings would therefore be a false implementation of a lazy,
parented mathematical operation.

The resulting six-package DAG forecasts 33–57 person-days, with a 23–40 day
critical path. It requires ordinary CPython-parseable Python on Linux x64,
Linux arm64, native Windows x64, and macOS arm64. GAP, PARI, and Singular are
forbidden as runtime or fallback dependencies; the finite group-action path is
an explicit portable replacement package.

Regenerate and validate the evidence with:

```sh
python docs/sage-compatibility/m2/feasibility/clu-003390/generate_scope.py --check
python docs/sage-compatibility/m2/feasibility/clu-003390/generate_provider_evidence.py --check
python docs/sage-compatibility/m2/feasibility/clu-003390/generate_assessment.py --check
python docs/sage-compatibility/m2/feasibility/clu-003390/test_feasibility.py
```

`capture_sage_10_9.py` runs `probe_sage_10_9.py` in fresh processes against
the pinned Sage commit. `measure_sagejs.cjs` uses a fresh kernel for every
positive and fail-closed probe so a failed import cannot contaminate baseline
capability evidence. `review-receipt.json` records the independent review of
the immutable candidate commit, including its two non-blocking qualifications.
