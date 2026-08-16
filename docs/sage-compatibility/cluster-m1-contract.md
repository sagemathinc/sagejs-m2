# M1 capability-cluster contract

This layer has four deliberately separate authorities:

1. **Input occurrences** are an exact adaptation of the content-hashed Sphinx
   Python-domain and native Sage doctest frames. An occurrence is never
   deduplicated away.
2. **Canonical operations** collapse repeated documentation registrations of
   the same public symbol and collect examples from one native doctest block.
   The identity is deterministic; it is not a claim of semantic compatibility.
3. **Generated proposals** use portfolio source roots, source neighborhoods,
   owner families, object/evidence types, and portfolio decomposition affinity.
   They target 5–30 operations and mark every size exception. Proposal IDs and
   assignments always say `generated-proposal-not-reviewed`.
4. **Reviewed clusters and assignments** exist only when an explicit review
   overlay assigns operations to a stable opaque `clu-NNNNNN` identifier or
   assigns an occurrence to a typed unresolved reason. A stable cluster records
   `supersedes` and `splitFrom` even when those lists are empty.

The M1 cluster gate is closed only when both exact input frames are present and
every documented-symbol and native-doctest occurrence has exactly one reviewed
primary cluster or reviewed typed-unresolved decision. Generated proposals
prevent orphans but cannot close the review gate.

Dependency edges point from a dependent cluster to its prerequisite. Only
`semantic_requires`, `representation_requires`, and `algorithm_requires` are
hard scheduling edges. `accelerates_with`, `oracle_uses`, and
`distribution_requires` remain separately visible and do not enter Tarjan SCCs
or schedule layers. Every edge is an explicit reviewed decision with a
rationale and contract; no hard edge is inferred from imports or names.

PARI, Singular, GAP, and Maxima may appear only in historical-oracle evidence.
Every provider edge resolves fail-closed to a canonical decision in
`providers.json`; explicit aliases such as `cypari2`, `libsingular`, and
`libgap` resolve to their forbidden canonical systems. The name matcher remains
an independent defense against forbidden systems hidden in edge prose. Focused
C/C++ libraries and JavaScript packages remain eligible subject to ordinary
provider review.

`cluster-m1.mjs` verifies every upstream digest and row count before adapting
it. It accepts the version-1 Sphinx manifest and the version-1 sharded native
doctest summary. Generated JSONL is deterministically gzip-compressed in
bounded content shards (level 9, zero modification time, empty header
filename), and the manifest records both compressed and uncompressed receipts.
Run its synthetic contract tests with:

```sh
node docs/sage-compatibility/test-cluster-m1.mjs
```

For the frozen real inputs, regenerate in a temporary directory and require
every output byte to match with:

```sh
node docs/sage-compatibility/cluster-m1.mjs \
  --portfolio-ledger docs/sage-compatibility/capability-ledger.seed.json \
  --providers docs/sage-compatibility/providers.json \
  --sphinx-manifest docs/sage-compatibility/generated/sage-10.9/sphinx/sphinx-manifest.json \
  --doctest-summary docs/sage-compatibility/generated/sage-10.9/native-doctests/native-doctest-summary.json \
  --review-overlay docs/sage-compatibility/cluster-m1.review.json \
  --output docs/sage-compatibility/generated/sage-10.9/clusters \
  --check
```
