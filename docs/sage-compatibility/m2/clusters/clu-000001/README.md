# clu-000001 permutation-group feasibility

This fail-closed result covers the reviewed cluster's exact 29 operations and
207 occurrences across `permgroup` and `permgroup_named`. The cluster title is
broader than `TransitiveGroupsOfDegree`: it also freezes generic permutation
group construction, action, coercion, comparison, iteration, historical
GAP/HAP-facing APIs,
and Magma serialization operations. `scope.json` is regenerated from the
reviewed M1 authority and rejects any ID or occurrence drift.

The Sage 10.9 oracle binds both source files by byte length and SHA-256 and
records generic, action, direct-product, conjugacy, and transitive-database
witnesses. Independent checks cover known transitive-group counts, degree-four
orders, cyclic closure, product order, orbit partitions, and parent retention.

The two authoritative historical-clue artifacts contain exactly 66 GAP clues
for this cluster: 53 module-level observations and 13 unresolved source-module
clues. `historical-gap-clue-account.json` binds both compressed artifacts by
SHA-256, records every exact clue ID and JSONL row, and qualifies every clue as
offline replacement evidence only. The phase-separated Sage trace observes a
GAP sysinfo child during Sage's selected provider initialization but cannot
instrument individual in-process calls. Neither that observation nor the
static clues authorize a Sage.js runtime, fallback, optional provider, package,
or distribution dependency.

Future implementation must use Sage.js-owned ordinary-Python algorithms and
deterministic repository-owned data. A selected capability whose algorithm or
data is not yet owned must fail deterministically without probing, importing,
starting, downloading, or suggesting GAP, libgap, or HAP. `_magma_init_` remains
serialization only and does not authorize invoking Magma.

The bounded compute-vm ladder measures a first method-cache miss and six cache
hits on already-constructed parents at degrees 4, 8, 10, and 12. Degree 4 also
includes lazy GAP initialization in the observed Sage process; later rows reuse
that initialized Sage state. The checked-in
runner enforces a 120-second/16-GiB process envelope, records peak RSS, and makes
no claim beyond degree 12. Only Linux x64 is measured by
this feasibility lane; all four native platform receipts remain implementation
gates.

Sage.js currently has no permutation element/group parent, action, owned group
algorithm/data layer, package graph registration, or ownership for this
surface. The exact work is partitioned into seven finite packages in
`assessment.json`; implementing a partial transitive-group catalog without
those contracts is rejected.

Run `python3 test_feasibility.py` to verify all evidence and partition gates.
