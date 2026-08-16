# Sage compatibility survey

Status: survey design and seed inventory, 2026-08-15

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

The initial survey consists of:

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
- [`index.html`](index.html): a dependency-free searchable human viewer over
  the committed ledger, provider, dependency, taxonomy, and baseline JSON;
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

The seed ledger is intentionally coarse. The first program milestone expands
it into an exhaustive, generated census of documented modules, public symbols,
signatures, and doctests, then groups those facts into reviewed clusters of
roughly 5–30 related operations. No percentage should be reported until the
ledger version, denominator, weighting policy, exclusions, and evidence cutoff
are named.

The seed uses 23 portfolios rather than forcing an approximate 15–20 target.
That small increase keeps user-visible plotting, optional data, distribution,
generic algebra, and the four long-pole domains from sharing incompatible
scope, representation, provider, or oracle policies. Scheduling occurs at the
smaller capability-cluster level, so portfolio count is not a concurrency cap.

## M1 generated census

The first M1 checkpoint is committed under
[`generated/sage-10.9`](generated/sage-10.9/). It is regenerated only from a
clean checkout at the exact pinned Sage commit:

```sh
node docs/sage-compatibility/generate-m1.mjs \
  --sage-source /path/to/sage-at-686dc1a8d420c2e0aabadd4f602d9a0aa4690c50
node docs/sage-compatibility/generate-m1.mjs \
  --sage-source /path/to/sage-at-686dc1a8d420c2e0aabadd4f602d9a0aa4690c50 \
  --check
```

[`manifest.json`](generated/sage-10.9/manifest.json) content-hashes every
JSONL artifact and records the census boundary. The checkpoint covers all 78
reference areas, 2,361 documented module targets, 4,180 tracked `src/sage`
files, 13,549 lexical public-symbol candidates, the initial 440,622-prompt
sparse doctest checkpoint, 437 package manifests with all 5,771 tracked
package-tree entries,
and a static graph of 171 `all.py` modules.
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

The Sage-native parser corpus supersedes that sparse prompt checkpoint. It
reads 4,308 regular blobs directly from the pinned Git tree, records 448,828
unique examples, preserves all 31 Python prompts, and partitions all 455,260
Sage prompt lines into examples, directives, comments, or explicit parser
exclusions. Its 23 deterministic gzip shards are content-hashed in compressed
and uncompressed form, and extraction has zero failures.

This is the start of M1, not its completion. Reviewed public visibility,
historical backend traces, capability
clustering, dependency SCCs, and the independent error sample remain explicitly
pending in the manifest.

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

Then open `http://localhost:8000/`. The viewer reads the JSON files directly;
it contains no copied capability or provider data.

The validator performs manual structural and cross-reference checks over the
committed seed, including unique identities, taxonomy ownership, dependency
and provider references, evidence-grade consistency, pinned snapshot totals,
and the size, row count, and digest of every generated M1 artifact.
The JSON Schemas remain the contract for generated census records; M1 should
wire a standards-compliant JSON Schema validator into the generated-ledger
pipeline.
It does not prove the factual judgments in the seed ledger; those require the
independent review and executable evidence described in the methodology.
