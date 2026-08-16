# Sage compatibility survey

Status: M1 complete and accepted as a planning authority, 2026-08-16

This directory defines how Sage.js will measure and plan functional
compatibility with Sage. It is deliberately isolated from the Sage.js 0.2.0
release work. The survey branch changes only this directory and its parallel
project contract.

The reference target is the stable SageMath 10.9 source release:

- annotated tag object: `04d12b14b6439193a942b92ccaff5e02347e3bf8`;
- source commit: `686dc1a8d420c2e0aabadd4f602d9a0aa4690c50`;
- release date in the tag: 2026-05-04;
- official [reference manual](https://doc.sagemath.org/html/en/reference/)
  and [source repository](https://github.com/sagemath/sage/tree/10.9).

The Sage.js comparison snapshot is `950f0134dd51ca66776dc3d6290a5807cf3fd77f`,
the `origin/main` commit from which this survey worktree was created. Later
measurements must name their own Sage.js commit; they do not silently update
this baseline.

## Deliverables

The survey consists of:

- [`methodology.md`](methodology.md): scope, evidence model, capability unit,
  census procedure, and honest progress rules;
- [`baseline.json`](baseline.json): pinned, reproducible census facts for Sage
  and the starting Sage.js tree;
- [`taxonomy.json`](taxonomy.json): complete unique primary mapping of all 78
  Sage 10.9 reference areas into the portfolio seed. Ledger records may cite
  additional cross-cutting areas without changing that denominator;
- [`capability-ledger.schema.json`](capability-ledger.schema.json): the
  machine-readable contract for exhaustive capability records;
- [`capability-ledger.seed.json`](capability-ledger.seed.json): a reviewed
  portfolio-level map used to bootstrap the method, not a claim of exhaustive
  method coverage;
- [`providers.json`](providers.json) and [`providers.md`](providers.md):
  library and foreign-engine decisions, portability constraints, and questions
  that require prototypes;
- [`roadmap.md`](roadmap.md): dependency critical path, three prioritization
  queues, parallel work lanes, milestones, and phase exit criteria;
- [`audit-plan.json`](audit-plan.json): predeclared exact-frame reconciliation,
  independent sampling, error thresholds, adjudication, and immutable failure
  rules for closing M1;
- [`m1-audit/`](m1-audit/): deterministic sample planning, immutable review
  receipts, exact statistical bounds, and synthetic tests for the final M1
  acceptance audit;
- [`m1-closure.json`](m1-closure.json): the content-addressed M1 acceptance
  closure, binding the frozen census, independent audit, public-symbol scope,
  and drift evidence;
- [`m1-baseline-descriptor.json`](m1-baseline-descriptor.json),
  [`m1-artifact-contracts.json`](m1-artifact-contracts.json), and
  [`m1-release-comparison.json`](m1-release-comparison.json): the immutable
  drift baseline, fact identities/change classes, and later-release comparison
  status;
- [`index.html`](index.html): the dependency-free seed-ledger viewer, and
  [`m1-viewer.html`](m1-viewer.html): the searchable, paginated human viewer
  over generated manifests and sharded census data;
- [`cluster-m1-contract.md`](cluster-m1-contract.md): the occurrence,
  operation, reviewed-cluster, dependency-edge, and scheduling contract;
- [`backend-attribution/`](backend-attribution/): the conservative M1 static
  historical-backend and focused-library clue extractor;
- [`validate.mjs`](validate.mjs): structural and cross-reference validation for
  the committed machine-readable data.

The strategic baseline is the earlier roadmap at Sage.js commit `bb6b5440`.
This directory makes its immediate “Capability Ledger v1” deliverable
operational, updates the moving Sage beta reference to stable Sage 10.9, and
does not duplicate the release plan.

## What this survey promises

“Reproduce Sage” means reproduce documented mathematical behavior behind the
Sage.js object model. It does not mean preserving Sage's choice of PARI,
Singular, GAP, Maxima, or another backend, nor exposing those systems' internal
objects. A capability is complete only when its semantics, oracles,
performance envelope, platforms, fallback, provenance, documentation, and
serialization obligations are satisfied.

PARI, Singular, GAP, and Maxima are expressly forbidden as Sage.js runtime,
distribution, optional-provider, fallback, or required-test dependencies. They
are pinned only for source study, offline differential oracles, historical
provider tracing, and performance comparison. The validator enforces this
ratchet in both the provider registry and capability ledger.

This restriction does not reject external libraries. Focused C/C++ libraries
such as FLINT, igraph, and msolve, and well-designed JavaScript ecosystem
packages such as numpy-ts, are eligible when they expose a narrow library API,
compose with Sage.js-owned representations, have measurable value, and meet
license, provenance, native Windows, portable fallback, and lifecycle tests.

The seed ledger is intentionally coarse. M1 expands it into a generated census
of documented modules, public symbols, signatures, and doctests, then groups
those facts into reviewed clusters, normally containing roughly 5–30 related
operations. No compatibility percentage should be reported until the ledger
version, denominator, weighting policy, exclusions, and evidence cutoff are
named.

The seed uses 23 portfolios rather than forcing an approximate 15–20 target.
That small increase keeps user-visible plotting, optional data, distribution,
generic algebra, and the four long-pole domains from sharing incompatible
scope, representation, provider, or oracle policies. Scheduling occurs at the
smaller capability-cluster level, so portfolio count is not a concurrency cap.

## M1 generated census and reviewed schedule

The frozen M1 artifacts are committed under
[`generated/sage-10.9`](generated/sage-10.9/). The base snapshot is regenerated
only from a clean checkout at the exact pinned Sage commit:

```sh
node docs/sage-compatibility/generate-m1.mjs \
  --sage-source /path/to/sage-at-686dc1a8d420c2e0aabadd4f602d9a0aa4690c50
node docs/sage-compatibility/generate-m1.mjs \
  --sage-source /path/to/sage-at-686dc1a8d420c2e0aabadd4f602d9a0aa4690c50 \
  --check
```

[`manifest.json`](generated/sage-10.9/manifest.json) records the root census
boundary and content receipts; the Sphinx, native-doctest, cluster, and static
backend-attribution directories carry their own content-hashed manifests. The
base frame covers all 78
reference areas, 2,361 documented module targets, 4,180 tracked `src/sage`
files, 13,549 lexical public-symbol candidates, 437 package manifests with all
5,771 tracked package-tree entries, and a static graph of 171 `all.py` modules.
That graph follows 125 star-import edges in source order, accounts for 85
explicit deletions, and yields 1,875 `sage.all` public-name candidates through
117 reachable `all.py` modules. All five star imports into non-`all.py` modules
are resolved with per-name provenance. An independent Sage runtime check matches
all 170 locally importable `all.py` modules exactly; the unavailable eclib wheel
component remains explicit.

Package evidence now includes all 38 symlinks and 410 typed dependency
declarations. Of the 5,771 tracked entries, 5,761 belong to the 437 directories
that contain a `type` manifest; the separate
[`package-unassigned-tree-entries.jsonl`](generated/sage-10.9/package-unassigned-tree-entries.jsonl)
artifact preserves the remaining ten legacy distro-map entries under
`_python3.12`, `palettable`, and `pint`. The generator reconciles both sets so
every tracked entry is serialized exactly once. Raw role, description,
license, feature, artifact, and platform evidence remains separate from
reviewed SPDX, redistribution, support, and Sage.js-route decisions. The one
unrecognized dependency token and all 24 packages with a path to a forbidden
whole-CAS provider are visible.

The frozen Sage.js mapper inventories 2,245 declared and candidate surface
records, 1,450 evidence records, 1,506 provider/platform records, and 1,152
candidate links to Sage. It classifies all 247 tracked test sources and checks
4,282 dependency identities across npm, FFI, and native build surfaces. No
PARI, Singular, GAP, or Maxima runtime dependency is present. Exact-name links
remain candidates and never become semantic compatibility claims.

The Sage-native parser corpus reads 4,308 regular blobs directly from the
pinned Git tree, records 448,828 unique examples, preserves all 31 Python
prompts, and partitions all 455,260 Sage prompt lines into examples,
directives, comments, or explicit parser exclusions. Its 23 deterministic gzip
shards are content-hashed in compressed and uncompressed form, and extraction
has zero failures.

The Sphinx frame covers all 2,361 module directives and records 43,857
Python-domain object occurrences from 42,158 registrations. This object frame
is authoritative for the recorded Sage 10.9.post1/Sphinx 9.1.0 runtime, not an
unqualified claim about the pinned source: 31,615 of 32,687 comparable
definition sources match the pinned commit, 29 worker modules failed, and 264
autodoc import failures are preserved as evidence. The pinned lexical module
frame remains complete despite those runtime limitations.

The reviewed cluster layer partitions all 492,685 input occurrences—43,857
documented-symbol occurrences and 448,828 doctest occurrences—into 103,344
canonical operations and 5,893 reviewed clusters. It assigns 488,619
occurrences to clusters and sends the other 4,066 to typed unresolved records,
with zero unreviewed occurrences and zero orphans. Its 27 reviewed hard edges
produce 5,893 singleton strongly connected components, no cyclic serial
blocker, and schedule layers of 5,867, 19, and 7 clusters. This is a sparse
representative dependency review, not proof that every unlinked cluster is
mathematically independent.

M1 static backend attribution records 6,326 conservative lexical clues in
1,081 source files: 2,836 clues for the four forbidden historical systems and
3,490 for focused libraries, summarized into 79 replacement work items. It
also retains the exact literal-reference lower bounds of 313 PARI/GP, 160
Singular, 194 GAP, and 21 Maxima files. These clues do not prove runtime call
paths: dynamic dispatch, provider selection, generated code, and transitive
execution require the representative instrumented tracing scheduled for M2.

Package decisions cover all 437 manifests and make every unresolved policy
field visible. The five whole-system package records are rejected, and all 24
packages whose current dependency graph reaches a forbidden system are
blocked until removal is evidenced. This includes an explicit investigation
of a focused eclib fork with its PARI dependency removed.

The generated frames, native parser corpus, public-export validation, frozen
Sage.js mapper, package decision layer, reviewed clustering, dependency SCCs,
static backend clues, drift tooling, and human viewer are complete. The
independent [`m1-final-002` acceptance round](generated/m1-audit-sage-10.9/m1-final-002/)
passed with 10,251 judgments: 3,788 `correct` and 6,463 `explained`, with zero
critical, material, or minor defects and an empty failure ledger. It reviewed
515 census items, 3,030 statistical samples, 243 risk supplements, and all
6,463 typed doctest-frame differences. Six independent frames reconciled
exactly. The doctest frame's 6,463 independently observed omissions were all
reviewed and explained as 317 comment-only prompts, 4,660 marker-comment
prompts, and 1,486 unparsed non-comment prompts. For each of the six sampled
populations, zero observed defects gives the predeclared simultaneous
one-sided Clopper-Pearson upper bound `0.009999518`, below 1%.

The content-addressed [`M1 closure`](m1-closure.json) binds root census
manifest SHA-256
`5d1045d7a3d92ef88377db632ddb98c7034330f0af9d0259857f5e59ef50e30d`
and has SHA-256
`43c9ba9e8ab54c37598f57444269afb0989e1f3de1876ea8c269d7d619b023f9`.
The committed [`drift self-check`](generated/m1-drift-selfcheck/manifest.json)
compares 4,445,068 facts across 70 fact types and reports zero changes and zero
move hints under the contracts in
[`m1-artifact-contracts.json`](m1-artifact-contracts.json) and frozen
[`m1-baseline-descriptor.json`](m1-baseline-descriptor.json). A later stable
release comparison is explicitly
[`not applicable`](m1-release-comparison.json) until a separately pinned later
Sage stable release exists; the self-check is not such a comparison.

Acceptance makes this frozen M1 census a planning authority, not a claim of
functional compatibility or pinned-source public-symbol semantic
completeness. `pinnedPublicSymbolAuthority` remains explicitly `false`; all
15,940 public-symbol evidence gaps are reviewed unresolved records, not
resolved capabilities. Static backend clues also remain non-transitive; M2
must dynamically trace representative workflows before they become algorithm
replacement DAGs.

## Validate

From the repository root:

```sh
node docs/sage-compatibility/validate.mjs
pnpm parallel:check
```

To browse the human view locally:

```sh
python3 -m http.server --directory docs/sage-compatibility 8000
```

Then open `http://localhost:8000/m1-viewer.html`. The M1 viewer loads manifests
at startup and reads selected JSON or gzip-compressed JSONL artifacts directly;
it contains no copied census data. Open `http://localhost:8000/` for the smaller
seed-ledger and provider viewer.

The validator performs manual structural and cross-reference checks over the
committed seed, including unique identities, taxonomy ownership, dependency
and provider references, evidence-grade consistency, pinned snapshot totals,
and the size, row count, and digest of every generated M1 artifact.
The JSON Schemas remain the contract for generated census records. Structural
validation and deterministic regeneration do not prove mathematical
compatibility. The accepted independent M1 audit establishes the stated census
and planning bounds; later executable mathematical evidence must establish
capability correctness, performance, and platform support.
