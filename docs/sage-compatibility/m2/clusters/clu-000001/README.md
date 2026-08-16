# clu-000001 permutation-group feasibility

This fail-closed result covers the reviewed cluster's exact 29 operations and
207 occurrences across `permgroup` and `permgroup_named`. The cluster title is
broader than `TransitiveGroupsOfDegree`: it also freezes generic permutation
group construction, action, coercion, comparison, iteration, GAP/HAP bridges,
and Magma serialization operations. `scope.json` is regenerated from the
reviewed M1 authority and rejects any ID or occurrence drift.

The Sage 10.9 oracle binds both source files by byte length and SHA-256 and
records generic, action, direct-product, conjugacy, and transitive-database
witnesses. Independent checks cover known transitive-group counts, degree-four
orders, cyclic closure, product order, orbit partitions, and parent retention.

GAP/libgap is an explicit required provider for selected operations, not an
optional acceleration. The phase-separated provider trace observes GAP's
sysinfo child during selected provider initialization and binds source clues
for transitive counts, direct products, and HAP loading. It does not instrument
individual in-process libgap calls. HAP remains an optional GAP package for its
two selected bridge operations; `_magma_init_` only serializes a Magma command
and does not call Magma.

The bounded compute-vm ladder measures a first method-cache miss and six cache
hits on already-constructed parents at degrees 4, 8, 10, and 12. Degree 4 also
includes lazy GAP initialization; later rows reuse that provider. The checked-in
runner enforces a 120-second/16-GiB process envelope, records peak RSS, and makes
no claim beyond degree 12. Only Linux x64 is measured by
this feasibility lane; all four native platform receipts remain implementation
gates.

Sage.js currently has no permutation element/group parent, action, libgap
capability boundary, package graph registration, or ownership for this surface.
The exact work is partitioned into seven finite packages in `assessment.json`;
implementing a partial transitive-group catalog without those contracts is
rejected.

Run `python3 test_feasibility.py` to verify all evidence and partition gates.
