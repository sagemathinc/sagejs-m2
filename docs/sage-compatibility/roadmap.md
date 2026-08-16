# Execution roadmap

## The shape of the problem

Sage is a decades-long system built by hundreds of contributors. The frozen
10.9 source has 78 reference areas, 2,361 documented module targets, 2,999
Python/Cython implementation files, and 455,260 `sage:` prompt lines across
the tracked source frame. A flat function list would obscure both the enormous
parallel surface and a small number of hard dependencies.

The unusually favorable part of this program is that mathematical work is
observable. The goal of a cluster can be expressed by functions, examples,
identities, certificates, doctests, and publications. Performance can be
measured on a size ladder. Most mathematical clusters avoid UI and
distributed-system state. Sessions, mutable parents, caches, randomness, and
network data remain explicit secondary state contracts. Agents can read the
complete open-source implementation and literature, then compare outputs
against the pinned Sage release and independent providers.

The program should exploit that advantage by making each stable capability
cluster independently claimable. More agents help only after shared semantic
and representation contracts stop moving.

## Global serial contracts

These are the global critical path. They need one integration owner and small,
adversarial review groups; assigning many overlapping implementers will slow
the program.

| Blocker | Why it is serial | Exit contract |
|---|---|---|
| Parent/Element/Category/Map/Homset/Action and coercion | Every domain needs object identity, construction, conversion, and generic behavior | Versioned interfaces, cross-domain coercion matrix, mutation/hash/identity tests, lazy extension API |
| Lazy namespaces and provider registry | Parallel lanes otherwise edit the same bootstrap and registries | Generated registration, no monolithic public-file edits, capability discovery and fail-closed loading |
| Serialization and worker transfer | Native resources, browser workers, CAS engines, caching, and reproducible results meet here | Versioned canonical scalar/container/domain schemas, ownership rules, compatibility tests |

## Parallel domain critical paths

The following contracts are serial only inside their domain. They should run
concurrently after the minimal global spine exists:

| Domain contract | What it unlocks | Exit contract |
|---|---|---|
| Generic polynomial/ideal/module/term-order contracts | Number fields, commutative algebra, schemes, and coding | Provider-neutral parents/elements, sparse terms, orders, ideals, modules, maps, certificates |
| Stable sparse exact matrix and module contracts | Homology, modular forms, matroids, representations, and exact algorithms | Domain-neutral sparse storage, morphisms, normal forms, packed transfer, performance families |
| Expression and assumption semantics | Calculus, special functions, manifolds, plotting, and symbolic consumers | Canonical expression DAG, assumptions, branch/precision policy, substitution and serialization |
| Packed permutation/group/map contracts | Group algorithms, actions, coding, and combinatorial symmetry | Stable permutations, BSGS, actions, homomorphisms, canonical transfer |
| Polyhedron H/V contract | Discrete geometry, lattice algorithms, fans, and optimization | Exact provider-neutral H/V values, faces, conversions, and certificates |

A Sage.js-owned worker/task protocol supports parallelism, cancellation, and
portable execution, but it is not a bridge to another computer-algebra system.
No capability may select PARI, Singular, GAP, or Maxima as its runtime,
fallback, optional provider, distribution dependency, or required test
dependency.

The four deepest algorithmic long poles start immediately behind those
contracts:

1. general number fields, ideals, local fields, class and unit groups;
2. Groebner bases, modules, syzygies, resolutions, and algebraic geometry;
3. permutation, finitely presented, polycyclic, matrix, and character groups;
4. symbolic expressions, assumptions, simplification, and calculus.

PARI, Singular, GAP, and Maxima remain pinned offline oracles, benchmark
competitors, and readable sources only. Their historical seams define concrete
replacement programs: class groups and Galois groups, Groebner and module
algorithms, broad finite-group algorithms, and symbolic calculus rules must be
supplied by Sage.js-owned implementations or eligible focused libraries over
unified Sage.js-owned representations. A strong library implementation is a
solution; a bridge to a second complete computer-algebra system is not.

This rule permits ambitious maintenance choices. A focused eclib fork that
removes its PARI dependency is a valid candidate, as is contributing missing
functionality upstream. Cortex Compute Engine should be evaluated
algorithm-by-algorithm for symbolic integration and related expression
clusters before those algorithms are reimplemented. FLINT, igraph, msolve,
numpy-ts, and similar focused C/C++ or JavaScript libraries remain eligible
when their complete transitive dependency graph, Windows support, ownership
boundary, correctness, and performance satisfy the provider contract.

## Work that can run in parallel

Once the first interface contracts are frozen, roughly 60–75% of the portfolio
is leaf work that can proceed independently. Another 15–25% can proceed in
parallel behind one or two shared prerequisites. The remaining 10–15% is the
serial critical path above. These are initial planning ranges to recalibrate
from accepted work, not measured facts.

Recommended lanes are deliberately narrower than the portfolio records:

1. **Ledger and inventory:** Sphinx/module/symbol/doctest import, drift reports,
   current Sage.js mapping, and coverage views.
2. **Backend attribution:** the completed M1 static census identifies lexical
   historical-system and focused-library clues; M2 instrumented Sage
   executions attribute actual algorithms, optional packages, and data use per
   representative workflow and refine broad-CAS clues into replacement work.
3. **Semantic spine:** parent/coercion/map/category contracts and cross-domain
   integration, owned by one lane.
4. **Representations:** sparse exact matrix, polynomial/ideal, graph,
   expression, permutation, polyhedron, and serialization contracts, each with
   one owner and consumer fixtures.
5. **Long-pole laboratories:** one program each for number fields,
   commutative algebra, groups, and symbolics; within each, separate
   representation, provider, algorithm, oracle, and benchmark cells.
6. **Breadth factory:** bounded clusters in combinatorics, graphs, matrices,
   modular forms, topology, coding, statistics, plotting, elementary
   arithmetic, and educational domains after their dependencies stabilize.
7. **Library and platform cells:** focused C/C++ and JavaScript libraries such
   as FLINT, igraph, msolve, cddlib, Normaliz, HiGHS, and numpy-ts, with narrow
   API, ownership, license, build, Windows, portable, size, and performance
   dossiers. Historical broad CAS systems are oracle inputs, never candidates.
8. **Independent audit:** sample ledger records, rerun differential oracles,
   review provenance, and calibrate effort/performance claims.

A healthy leaf lane is 0.5–3 reviewed agent-days and owns ordinary Python,
focused tests, benchmark workloads, and the relevant ledger records. Shared
registries, package manifests, compiler primitives, serialization, and CI are
integration-lane changes. A risky mathematical lane ideally uses three roles:
implementer, adversarial mathematical reviewer, and differential/performance
validator.

### First parallel work packages

These are separate worktrees and contracts, not one giant implementation
branch. The first six can start concurrently; the domain-contract rows start
as soon as the minimal object/serialization interfaces they consume are
versioned.

| Work package | Start gate | Output | What it blocks |
|---|---|---|---|
| Sage 10.9 inventory generator | None | Deterministic manuals/modules/symbols/doctests/packages JSONL and drift tool | Trustworthy denominator and all scheduling |
| Current Sage.js mapper | None | Public symbols/tests/providers/platforms mapped to generated Sage facts | Honest current-state and gap views |
| Human ledger viewer | Seed JSON | Searchable/filterable capability, library/oracle, readiness, and dependency views derived directly from JSON | Review and prioritization by humans |
| Workflow corpus and priority evidence | None | Representative research/teaching workflows with privacy-reviewed usage evidence | User-value scores and release milestones |
| Static backend clue census | Pinned Sage tree and Sphinx frame | Content-hashed lexical clues, exact historical-reference lower bounds, provider summaries, and typed replacement queue | M2 trace targets and provider-risk review |
| Dynamic Sage historical-backend tracer | Exact Sage 10.9 environment | Method-level backend/data/algorithm traces mapped to sources, publications, representations, certificates, benchmarks, and replacement tasks | Long-pole algorithm DAGs |
| Object/coercion contract | None | Versioned minimal Parent/Element/Map/Homset/Action/coercion interfaces and cross-domain fixtures | Most domain implementation lanes |
| Serialization/worker contract | Minimal scalar/domain vocabulary | Canonical Sage.js values, lifecycle, limits, cancellation, hashes, and capability discovery | Native tasks, browser workers, focused kernels, and data portability |
| Polynomial/ideal contract | Object contract v0 | Coefficient domains, sparse terms, term orders, ideals/modules/certificates | Commutative algebra, fields, schemes |
| Sparse matrix/module contract | Object contract v0 | Domain-neutral sparse storage, maps, normal forms, transfer, benchmark families | Homology, modular forms, matroids, representations |
| Expression/assumption contract | Object contract v0 | Canonical DAG, assumptions, branches, substitution, serialization | Calculus, special functions, manifolds |
| Permutation/group/map contract | Object contract v0 | Packed permutations, BSGS, actions, maps, transfer | Group, coding, and symmetry lanes |
| Graph and polyhedron contracts | Serialization plus exact rings | Packed graphs and exact provider-neutral H/V polyhedra | Graph breadth, matroids, discrete/toric geometry |
| Long-pole algorithm laboratories | Relevant domain contract plus historical traces | Owned algorithm implementations or bounded research records with source/publication provenance, certificates, and size-ladder benchmarks | Only their explicit mathematical prerequisites |
| Breadth pilot cells | One stable consuming contract | 30–50 accepted or bounded-feasibility clusters with calibrated receipts | Forecast calibration, not shared semantics |

Before shared contracts stabilize, 6–10 useful survey/contract/risk lanes are
plausible. After they stabilize and integration automation is measured, 10–18
implementation/review lanes are a reasonable initial operating range. Larger
agent counts should expand independent cluster coverage and independent review,
not create multiple owners for the same semantic spine.

### M1 dependency and parallelization result

M1 reviewed 5,893 clusters and one concrete representative for 27 of the 28
portfolio dependency seeds. The remaining interfaces/distribution to
language/runtime seed was explicitly omitted because no single reviewed
runtime cluster and provider expressed it honestly. The emitted graph has 7
semantic, 6 representation, and 14 algorithm edges over 39 endpoint clusters.
Tarjan analysis yields 5,893 singleton SCCs, no cyclic serial blockers, and
three prerequisite-first layers containing 5,867, 19, and 7 clusters.

That result confirms a very broad immediately claimable survey surface, but it
does not establish that 5,867 implementation tasks are independent. The M1
graph intentionally contains reviewed representative contracts rather than an
inferred portfolio cross product. Missing edges mean “not established in M1,”
not “no dependency.” The global object/coercion, namespace/registry, and
serialization/worker contracts remain the shared serial spine. Within each
domain, the polynomial, sparse-matrix, expression, permutation/group, and
polyhedron representations are the main fan-out blockers; class/unit and
Galois-group algorithms, Groebner/module algorithms, broad finite-group
algorithms, and symbolic calculus remain the deepest algorithmic long poles.
M2 tracing and the calibrated pilot must turn this structural lower bound into
a realistic implementation DAG and measured concurrency forecast.

## Performance as a first-class contract

Each algorithm cluster receives a versioned benchmark family, not one heroic
input. A family records:

- input generators and deterministic seeds;
- the mathematical size parameters (`n`, bit size, degree, dimension,
  density, coefficient height, precision, or graph structure);
- a small-to-large ladder that exposes asymptotic behavior;
- cold start, warm execution, allocation/peak memory, and serialization
  separately;
- exact output verification, a certificate, invariant, or differential
  comparison so a fast wrong algorithm cannot pass;
- pinned Sage 10.9, Sage.js, and focused-provider versions and hardware;
- repeated samples, median/dispersion, timeout, and crossover point;
- the algorithm/provider actually selected.

Performance readiness is an explicit envelope per workload, for example
“within 2x Sage through degree 200 and does not cross to a worse observed
growth class,” not a universal speed claim. Randomized and heuristic
algorithms also record success probability and proof status. The first 30–50
pilot clusters should span trivial scalar work, high-fanout algebra, provider
crossings, sparse/dense cases, and each long pole so estimates reflect reality.

## Milestones and exit criteria

### M0 — isolated survey baseline

- Freeze Sage 10.9 and an exact Sage.js commit.
- Publish the schema, seed taxonomy, provider decisions, blocker DAG, and
  validation rules on an isolated branch.
- Preserve the release branch and release VMs untouched.

### M1 — exhaustive generated census

Status: complete and accepted, 2026-08-16. The census, reviewed cluster
partition, sparse dependency schedule, static backend attribution, drift
tooling, human viewer, and predeclared acceptance audit satisfy the M1 exit
contract. The content-addressed [`M1 closure`](m1-closure.json) binds root
manifest SHA-256
`5d1045d7a3d92ef88377db632ddb98c7034330f0af9d0259857f5e59ef50e30d`;
the closure's SHA-256 is
`43c9ba9e8ab54c37598f57444269afb0989e1f3de1876ea8c269d7d619b023f9`.

The base generator froze and content-hashed all 78 reference areas, 2,361
documented module targets, 4,180 tracked `src/sage` files, 13,549 lexical
public-symbol candidates, complete package Git-tree evidence, and the static
recursive `all.py` export graph at the pinned Sage commit. The package frame
assigns 5,761 entries to typed package roots and retains all ten entries
outside those roots separately, so all 5,771 tracked paths reconcile exactly.
Static exports have a content-hashed Linux runtime validation receipt, with
conditional platform variants kept explicit. The frozen Sage.js mapper records
its declared/candidate surface, every tracked test source, provider/build
declarations, and non-semantic joins to Sage while rejecting forbidden
whole-CAS dependencies.

The Sage-native parser reconciles 4,308 eligible Git blobs into 448,828
examples and 5,683 directives with zero extraction failures. Its coverage
frame accounts for all 455,260 Sage prompt lines. The Sphinx frame covers all
2,361 module directives and records 43,857 Python-domain object occurrences
from 42,158 registrations. That object census is runtime-scoped: 31,615 of
32,687 comparable definition sources match the pinned tree, while 29 worker
modules and 264 autodoc imports failed and remain explicit evidence.

The reviewed cluster layer covers all 492,685 Sphinx/doctest occurrences as
103,344 canonical operations in 5,893 clusters: 488,619 occurrences are
assigned to clusters, 4,066 have typed unresolved decisions, and none are
unreviewed or orphaned. Twenty-seven reviewed hard dependencies yield 5,893
singleton SCCs, zero cyclic serial blockers, and schedule layers of 5,867, 19,
and 7. These are sparse representative edges and do not prove that unlinked
clusters are implementation-independent.

Static backend attribution records 6,326 conservative lexical clues in 1,081
files—2,836 for PARI, Singular, GAP, or Maxima and 3,490 for focused
libraries—and produces 79 replacement work items. It preserves literal
reference lower bounds of 313 PARI/GP, 160 Singular, 194 GAP, and 21 Maxima
files. This is not dynamic or transitive call attribution; representative
runtime tracing is an M2 deliverable. The package decision layer covers all
437 manifests, rejects the five whole-system package records, blocks all 24
current forbidden dependency paths, and leaves every unproved license,
platform, taxonomy, and final route field visibly unresolved.

The independent
[`m1-final-002` acceptance round](generated/m1-audit-sage-10.9/m1-final-002/)
passed with 10,251 judgments—3,788 `correct` and 6,463 `explained`—and zero
critical, material, or minor defects or failures. It covers 515 census items,
3,030 statistical samples, 243 risk supplements, and 6,463 frame-difference
reviews. Six frames reconcile exactly. The doctest frame retains 6,463 typed
independent omissions, all reviewed and explained: 317 comment-only prompts,
4,660 marker-comment prompts, and 1,486 unparsed non-comment prompts. Each of
the six sampled populations had zero observed defects and a predeclared
simultaneous one-sided Clopper-Pearson upper bound of `0.009999518`, below 1%.

This is acceptance of the frozen census as a planning authority, not closure
of implementation gaps. `pinnedPublicSymbolAuthority` remains `false`, and
the 15,940 public-symbol evidence gaps remain reviewed unresolved assignments.
Representative dynamic backend tracing remains an M2 deliverable.

The [`drift self-check`](generated/m1-drift-selfcheck/manifest.json) compares
4,445,068 facts across 70 fact types under
[`m1-artifact-contracts.json`](m1-artifact-contracts.json) and the frozen
[`m1-baseline-descriptor.json`](m1-baseline-descriptor.json), with zero changes
and zero move hints. The
[`release comparison`](m1-release-comparison.json) is explicitly not
applicable until a separately pinned later Sage stable release is available;
the self-check does not substitute for that comparison.

- Classify 78/78 reference areas and connect 2,361/2,361 documented module
  targets to source records.
- Inventory 2,999/2,999 `.py`/`.pyx` files, all `sage.all` and recursive
  `all.py` exports for declared feature/platform profiles, and 437/437
  effective package manifests. Static conditional candidates and runtime
  profile differences remain separately visible.
- Enumerate every source extension, including `.pyi`, `.pxd`, `.pxi`, C/C++
  sources/headers and provider languages such as `.gp`, `.gap`, and `.g`, then
  classify each file as declaration, implementation, generated code, vendored
  provider, data, or build-only infrastructure. Native, generated, and
  vendored code must not disappear outside the Python/Cython denominator.
- Parse doctests with Sage 10.9's own parser, preserving continuations, tags,
  tolerances, exceptions, random/long markers, and feature scopes.
- Assign every documented public symbol and doctest to exactly one reviewed
  capability cluster or a visible unresolved bucket; report zero orphan
  generated facts before claiming census closure.
- Make regeneration deterministic and content-hashed. Exact independent-frame
  reconciliation plus the predeclared audit in `audit-plan.json` passed before
  the census became a planning authority; sampling alone cannot detect omitted
  records.
- Extract every package's type, source form, exact version, `math` marker,
  functional role, dependencies, feature tags, license/redistribution notes,
  platforms, and proposed Sage.js route. The 61 standard and 94 optional
  mathematical packages are reported separately rather than collapsed into a
  single dependency count.
- Ship and test deterministic drift tooling. Until a later Sage stable release
  exists, record the release comparison as not applicable; never fabricate a
  nonempty report or move the baseline silently.
- Complete the immutable independent acceptance round declared by
  `audit-plan.json`. The accepted `m1-final-002` round records exact-frame
  reconciliation, all independent sample and typed-difference judgments, zero
  critical defects, no observed defects requiring repair, and the predeclared
  simultaneous error bounds.

### M2 — six-week calibrated pilot

- Review cluster boundaries and all unknown provider edges in 30–50 diverse
  clusters.
- Instrument representative Sage calls for historical-backend and focused-
  library attribution, turning every PARI/Singular/GAP/Maxima call into an
  explicit algorithm/data replacement record.
- Execute each cluster with either accepted implementation/adversarial/oracle/
  benchmark receipts or a bounded feasibility result that measures its
  blocker without expanding the pilot into an open-ended long-pole project.
- Replace speculative effort and parallelism ranges with observed medians,
  review cycles, integration cost, model usage, platform failures, and
  uncertainty.

### M3 — foundation contracts and algorithm replacement plans

- Review and version the object model, lazy registry, serialization, sparse
  matrix, polynomial/ideal, graph, expression, permutation, and polyhedron
  interfaces.
- Resolve the highest-value dynamically traced PARI, GAP, Singular, and Maxima
  seams into owned algorithm work packages through source, publication, and
  data analysis. Each package names its representation prerequisites,
  algorithm family, certificates, reference corpus, benchmark ladder, and
  parallel subproblems.
- Select focused C/C++ or JavaScript libraries only through the library
  eligibility contract. Reject any candidate that introduces one of the four
  forbidden systems directly or transitively.
- Keep unsupported hard tails explicit; do not disguise deferral with a
  foreign-engine fallback.

### M4 — breadth factory plus long poles

- Run independent bounded lanes behind frozen contracts.
- Keep the four long-pole programs active rather than postponing them until
  the easy surface is exhausted.
- Ship useful intermediate layers and update ledger readiness dimensions; do
  not wait for an entire portfolio to become complete.

### M5 — standard capability ledger closure

- Every standard-distribution capability is reviewed and is implemented,
  deferred, unavailable, or an intentional documented delta. Deferred and
  unavailable records remain explicit compatibility gaps.
- Untagged and standard-feature doctests are connected to records and pass on
  their declared supported platforms.
- Cross-domain coercion/conversion, CLI/Jupyter workflows, external formats,
  provider round trips, and performance envelopes have receipts.
- Optional packages, datasets, network services, proprietary adapters, and
  experimental packages remain separate visible matrices and do not inflate
  the standard claim.

### M6 — standard functional compatibility

- Every in-scope standard cluster has correctness ready and its required
  oracle receipts.
- The globally required Linux x64/arm64, macOS arm64, and native Windows x64
  receipts pass, except for explicit reviewed capability fallbacks.
- Cross-domain integration and every agreed performance envelope pass.
- Deferred and unavailable standard clusters block this milestone; bounded
  intentional deltas remain visible and reviewed.

## Decisions needed after the pilot

The pilot should produce evidence for these policy choices rather than guess:

- whether the first product denominator is the Sage standard distribution,
  `sage.all`, or a reviewed high-use workflow set;
- which textual representations, exception messages, pickle formats, and
  random sequences require byte compatibility;
- which optional data ships, downloads on demand, or remains unsupported;
- what real privacy-preserving CoCalc usage data may inform priority;
- acceptable performance ratios and platform fallbacks by capability family;
- when an offline historical oracle has enough independent certificates and
  owned differential coverage to be removed from a capability's required
  development matrix.

Until then, the three queues in [`methodology.md`](methodology.md)—critical
path, breadth/value, and risk burn-down—are more honest than a single ranked
backlog.
