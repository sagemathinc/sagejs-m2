# Singular interface bounded-feasibility result

Status: lane-reviewed as `bounded-feasibility`, awaiting integration review

This lane does not add Singular to Sage.js. It binds every selected M1 fact,
measures the provider boundary on the dedicated compute worker, preserves the
compatibility gap, and partitions the remaining work into four finite,
provider-free packages.

## Conclusion

The selected cluster cannot be implemented by migrating the Sage source or by
wrapping its current runtime. Its 25 operations and 218 occurrences come from
seven Cython `.pyx`/`.pxd` files (4,402 lines, 140,596 bytes); none parses as
ordinary CPython. The four installed extension modules are 625,928 bytes. Their
ELF `DT_NEEDED` entries directly name 11 unique libraries resolving to
59,838,152 bytes on the measured Sage environment; every extension directly
needs `libSingular`. The full resolved `ldd` dependency closure contains 20
unique libraries totaling 136,775,008 bytes. That provider-backed route
violates both the M2 whole-CAS prohibition and Sage.js's ordinary-Python-first
architecture.

The checked-in pilot trace is useful but insufficient to infer a replacement.
The three-statement workflow observed five Singular calls, all to
`rChangeCurrRing`. It gives zero exact-line observations for the 298 static
clues; 218 clues have module-level boundary evidence and 80 neighboring-module
clues are explicitly unobserved. No line-level claim is manufactured from the
stripped binaries.

The semantic boundary is therefore the Sage-visible outcome, not Singular's
`poly*`, `ring*`, allocator, process-global `currRing`, option bitset, or
resource path. Four packages cover the exact operation frame once each:

- Sage.js-owned option state and scoped restoration: 2 operations, 31 occurrences;
- sparse polynomial primitives: 11 operations, 65 occurrences;
- ring identity, term order, and ownership: 11 operations, 118 occurrences;
- explicit provider-free resource capability: 1 operation, 4 occurrences.

Their combined planning envelope is 12.5 implementer-days, 13.5 compute-hours,
5 GiB peak disk, and 4 GiB peak memory. These are follow-up planning bounds,
not performance claims. Each package requires Sage 10.9 differential fixtures,
an independent invariant, a deterministic benchmark ladder, Linux x64, and
native Windows x64 validation without Singular as runtime or test dependency.
The task contract marks Windows x64 not applicable only for this documentation-
and-measurement lane, which ships no runtime code. It does not waive Sage.js's
Windows requirement: every follow-up implementation package explicitly requires
native Windows x64 evidence or a tested same-source capability fallback.

## Evidence

[`scope.json`](scope.json) contains one record for each operation, occurrence,
and historical-provider clue, plus the exact workflow and trace receipts.
[`measurement.json`](measurement.json) records the pinned Sage 10.9 source and
binary footprint, fixed-seed execution of 481 passing doctests, semantic
invariants, and a seven-repetition sparse-multiplication ladder. The healthy
oracle is evidence about Sage behavior; it is not evidence that the provider
representation is admissible.
Its maximum-RSS observation is explicitly the measurement parent's
`RUSAGE_SELF`; it excludes the four-process doctest subprocess tree and is not a
whole-tree peak-memory claim.

[`assessment.json`](assessment.json) is generated from those receipts and
validates against [`assessment.schema.json`](assessment.schema.json). Rebuild
and check the deterministic artifacts with:

```sh
python3 docs/sage-compatibility/m2/feasibility/clu-001909/generate_scope.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-001909/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/feasibility/clu-001909/test_feasibility.py
```

The cluster-local suite passes. The documentation-compat lane's broader
required checks are not green on the inherited `e8f5d5a6` base: `docs:check`
reports the shared generated API reference as stale, and after restoring every
cached native adapter `test:tutorial` passes 656 of 662 examples but retains six
unrelated `tour_rings.rst` local-variable scope failures. This lane does not
claim the shared generated reference or compiler source, so those integration
failures are preserved rather than repaired here.

Re-capture the non-deterministic timing observation only in the pinned offline
Sage environment, with an outer timeout:

```sh
timeout 180s /home/user/opt/sage-10.9/bin/python \
  docs/sage-compatibility/m2/feasibility/clu-001909/measure_sage.py \
  --sage-source /home/user/repos/sage-10.9 \
  --sage-prefix /home/user/opt/sage-10.9 \
  --output /home/user/artifacts/m2-clu-001909-measurement.json
```
