# Survey methodology

## Scope and compatibility target

The target is the mathematical functionality documented by Sage 10.9. Public
syntax, signatures, parents, coercions, results, exceptions, precision,
printing, mutability, determinism, and documented external formats are part of
the target. Private implementation choices and the identity of a historical
backend are not. Explicit documented backend interfaces such as `pari`,
`libgap`, `gap`, `gp`, `singular`, and `maxima` are independently inventoried
public capabilities even though a hidden backend selected by an ordinary Sage
operation remains replaceable.

The survey classifies every documented capability into one of four scope
decisions:

- `include`: required for functional Sage compatibility;
- `infrastructure`: required to exercise or distribute included mathematics;
- `optional-data`: a separately installable database or large data corpus;
- `exclude`: deliberately outside the product, with a written and reviewed
  reason.

An exclusion is visible in the denominator. “Not yet classified” is never an
exclusion.

Scope is orthogonal to upstream availability. Each census record separately
stores whether the source capability is `base`, `standard`, `optional`,
`experimental`, `external`, or `proprietary`; whether it is unconditional,
feature-detected, dynamically selected, network-backed, or user-installed;
and whether it is mathematics, a library, executable, Python package, data,
UI, or build/test infrastructure. Data delivery distinguishes bundled local,
downloadable/cacheable, and network services.

The basic work unit is a **capability cluster**, normally 5–30 related public
operations that share a representation, semantic contract, dependency set,
provider route, oracle family, and performance workload. Files, packages,
commits, and test counts are evidence, not work units.

## Generated facts and reviewed judgments

The ledger keeps two layers separate.

Generated facts are reproducible from a pinned source tree:

- reference-manual areas and documented module targets;
- public symbols and signatures;
- doctest identifiers, prompts, tags, and source hashes;
- source locations, static imports, package metadata, and license texts;
- static provider clues and reason-coded unknowns; representative dynamic
  provider traces are controlled pilot evidence rather than an exhaustive
  generated frame;
- Sage.js symbols, DocSpec entries, tests, benchmarks, and platform receipts.

Reviewed judgments include:

- semantic clustering and inclusion decisions;
- the canonical Sage.js representation;
- whether to implement or port an algorithm, bind a focused kernel library, or
  defer the capability while its prerequisites are built;
- dependency edges, representative workloads, effort, uncertainty, and risk;
- what constitutes an acceptable intentional incompatibility.

Generated records carry a generator version and content hash. Reviewed fields
carry a reviewer and decision revision. Regeneration may invalidate a judgment
but must never silently rewrite one.

## Status, readiness, and evidence

Implementation state and readiness are independent.

Implementation state is one of:

- `absent`: no usable implementation;
- `stub`: public shape exists but substantial documented behavior does not;
- `partial`: a bounded, useful subset works;
- `implemented`: the cluster's declared behavior is present.

Planning disposition is separate: `active`, `deferred`, `unavailable`,
`intentional-delta`, `complete`, or `excluded`. Deferred and unavailable
capabilities remain visible compatibility gaps. Intentional deltas require a
bounded behavior statement, rationale, and reviewed decision revision.

Lifecycle is one of `inventoried`, `contracted`, `implemented`, or `reviewed`.
Readiness is a vector, not a single “done” flag:

- semantic correctness;
- oracle strength;
- performance;
- portability and fallback;
- serialization and worker transfer;
- documentation;
- provenance and licensing.

Each readiness dimension uses `unknown`, `missing`, `partial`, or `ready`.
In an exhaustive capability record, evidence is attached to the exact claim.
The coarse portfolio seed instead records `bestObservedEvidenceGrade`, which
means the strongest observed slice and must never be read as certification of
the whole portfolio. Evidence grades describe what is actually proved:

| Grade | Meaning |
|---|---|
| `E0` | No implementation evidence. |
| `E1` | Declared or manually observed; no focused automated test. |
| `E2` | Demonstrated by focused examples or a prototype receipt. |
| `E3` | Tested with focused regressions and representative invariants. |
| `E4` | Certified by pinned upstream differential/corpus oracles, adversarial tests, and native lifecycle/performance receipts where relevant. |

Every status assertion names a Sage.js commit, evidence reference, platform,
backend, and observation date. Confidence is `low`, `medium`, or `high` and
describes the survey judgment, not implementation quality.

## Exhaustive census procedure

The portfolio seed is expanded in six repeatable passes:

1. Enumerate the 78 Sage 10.9 reference areas and their documented module
   targets from Sphinx source. Inventory all public-looking symbols and exact
   doctest locations from the pinned source commit.
2. Preserve static provider/interface/data clues and explicit unknowns. Run
   representative doctests under instrumented Sage during M2 to record lazy
   imports, library calls, database access, optional packages, and object types
   actually reached. Neither static imports nor representative traces are
   treated as an exhaustive call graph.
3. Inventory the corresponding Sage.js public surface, documentation, tests,
   provider calls, native boundaries, benchmarks, and supported platforms at a
   pinned commit.
4. Cluster generated symbols into reviewed capability units. Record all
   semantics that can make a superficially matching answer incompatible,
   including coercion, precision, exception, ordering, and serialization.
5. Add typed dependency edges and provider decision records. Collapse cycles
   of hard dependencies into strongly connected components before scheduling.
6. Reconcile every generated population against an independent frame, then
   apply the predeclared independent sample in `audit-plan.json`; publish exact
   confidence bounds, failed receipts, and unresolved counts alongside coverage.

The initial Sage 10.9 scan found 2,361 unique documented module targets, 2,999
`.py`/`.pyx` files, and 437 effective package manifests. These establish scale;
they are not a compatibility percentage.

## Dependency edge semantics

The ledger admits six edge types:

- `semantic_requires`: the target behavior cannot be specified correctly
  without the dependency;
- `representation_requires`: the canonical representation or serialization
  contract depends on it;
- `algorithm_requires`: the planned correct algorithm needs it;
- `accelerates_with`: an optional provider or kernel;
- `oracle_uses`: used only to validate behavior;
- `distribution_requires`: required to package a selected provider.

Edges are written **from the dependent capability to its prerequisite**. Only
the first three block scheduling in the exhaustive capability DAG. The coarse
portfolio-seed edges are explicitly advisory because a broad portfolio often
contains independent subclusters. An accelerator can be developed in
parallel with a correct fallback. Oracle and distribution work must still be
planned, but they do not create false mathematical dependencies.

## Provider decision procedure

For each implementation seam, decide in this order:

1. ordinary CPython-parseable typed Python;
2. source-transparent `@native` compilation of the same algorithm;
3. a mature, focused library through generated resource or packed FFI;
4. a port of a well-proven algorithm with exact source and literature
   provenance;
5. an explicit deferral with a bounded blocker and a replacement research
   program when no owned implementation is yet credible.

PARI, Singular, GAP, and Maxima are not eligible runtime or distribution
providers. They may be used in isolated development environments as pinned
historical source, differential oracles, and benchmark competitors. Their
processes, runtimes, memory models, workspaces, packages, and serialized objects
must never be required by a Sage.js installation or compatibility receipt.
Public semantics and hot data remain in Sage.js-owned representations so that
algorithms can compose without conversion cliffs and be optimized end to end.
A tested correct implementation or an explicit unavailable capability is
required on native Windows x64; a foreign-engine fallback does not satisfy it.

Each decision records algorithm provenance, license, representation and
prerequisite contracts, relevant focused libraries, benchmark families,
certificates, determinism, portability, and oracle value. Foreign-engine
Windows or WebAssembly builds are relevant only to development-oracle
reproducibility. WSL, MSYS2, and MinGW are not supported user paths.

## Prioritization without a misleading master score

Work is selected from three queues:

1. **critical path**: serial semantic or representation prerequisites;
2. **breadth/value**: high user value and fanout per reviewed agent-day behind
   stable contracts;
3. **risk burn-down**: provider, licensing, performance, portability, or
   algorithmic questions whose uncertainty threatens the roadmap.

Each census cluster has one primary queue, explicit blockers, a score revision,
and p50/p90 effort in reviewed agent-days. It scores 0–5 for user value,
dependency fanout, oracle quality,
effort, native risk, license risk, distribution cost, parallelizability, and
uncertainty. Scores rank work only within a queue. The optional breadth ranking
is:

```text
4*user_value + 3*fanout + 2*oracle_quality + parallelizability
- 3*effort - 2*native_risk - license_risk - distribution_cost
```

The formula is versioned and sensitivity-tested. It never overrides a hard
dependency, and it is not a percentage complete. Portfolio-seed queue lists
and scores are hypotheses only; they are not a schedulable backlog.

## Honest reporting rules

- Never report a Sage-compatibility percentage without the exact ledger
  version, target commit, denominator, exclusions, weighting, and evidence
  cutoff.
- Report unresolved inventory and low-confidence judgments next to coverage.
- Separate name/signature coverage, semantic correctness, performance, and
  platform readiness.
- Record exact doctest/workflow counts, not a prose claim copied from an older
  audit. Current Sage.js tutorial prose already contains stale contradictory
  counts; the fixture and executable expectations are the authority.
- A provider import or callable name is not mathematical coverage.
- A successful native build is not a portable fallback receipt.
- Progress is accepted reviewed capability clusters and user workflows, not
  lines of code, commits, or generated hashes.
