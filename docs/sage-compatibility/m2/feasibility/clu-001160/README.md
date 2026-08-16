# M2 cluster `clu-001160`: coalgebra categories

Disposition candidate: **`bounded-feasibility`**, pending independent review. This
directory does not claim a Sage.js implementation.

## Result

The frozen cluster is exactly 15 canonical public operations and 27
authoritative occurrences in `sage.categories.coalgebras`. The pinned Sage
10.9 oracle covers the root `Coalgebras(QQ)` category; all 12 selected nested
class/attribute surfaces; nine constructed refinements; unique construction,
base-ring propagation, and super-category behavior; and generic coproduct and
counit delegation through both elements and selected realizations. All nine
independent identity, cache, category-linkage, and delegation invariants pass.

This is not a 15-name leaf implementation. The 404-line Sage source imports
nine category framework modules plus the abstract-method, cached-method, and
lazy-import descriptors. The source-derived audit finds none of the 13
canonical supporting paths in Sage.js, none of seven required category
protocol entries on the current lightweight `Category`, and no canonical
`sage.categories.coalgebras` publication. Sage.js's current helper only
provides ring membership and a narrow subcategory relation. Implementing the
selected nested classes alone would therefore create incompatible look-alikes:
it could not reproduce synthesized class identity, unique construction,
generic method injection, axiom joins, lazy refinements, or the
dual/tensor/super/filtered/realization protocols.

The finite delivery DAG has six packages and exactly partitions all 15
operations and 27 occurrences: category core and method injection; axioms and
lazy refinements; dual and tensor protocols; filtered and super protocols;
realization protocols; and canonical integration. Its derived total is 36--60
person-days, with a 26--43 person-day critical path. Every package states an
oracle and independent invariants, a deterministic size ladder, an explicit
CPU/RAM/disk/time envelope, and the same ordinary-Python primary/fallback route
for Linux x64, Linux arm64, native Windows x64, and macOS arm64.

## Measurements and providers

On the dedicated AMD EPYC 7B13 compute VM, the focused Sage oracle completes
in 13,536,210 ns and peaks at 222,672 KiB RSS. At batch size 100,000, the
medians are 53,005,289 ns for canonical root construction, 4,656,910 ns for
cached axiom refinement, and 265,511,758 ns for super-category resolution. The
whole benchmark process peaks at 245,632 KiB RSS. These results show an
object-model/integration gap, not a computational kernel that warrants native
code or an external provider.

The frozen historical and source-local static provider frames are exactly
empty. The frozen import trace passes with zero selected calls. A separate
profiler-free ELF interposition run of the full oracle records zero selected
GAP, PARI, or Singular calls; shared initialization makes 11 PARI and four
Singular calls. Maxima is outside the collector and is explicitly unmeasured,
not reported as zero. GAP, Maxima, PARI, and Singular are forbidden as runtime,
optional dependency, test provider, or fallback for this cluster.

The compute receipt records 5,412,056,587 bytes for the Sage 10.9 environment
and 555,875,797 bytes for the measured Sage.js checkout. No large generated or
build artifacts are committed.

## Evidence

- `scope.json` binds the reviewed cluster, exact operations and occurrences,
  source authority, selection, workflow, traces, clues, and compressed shards.
- `sage-10.9-oracle.json` and `benchmark-sage-10.9.json` retain semantic,
  invariant, timing, and memory measurements.
- `provider-measurement.json` gives the focused dynamic provider dispositions;
  `prerequisite-audit.json` gives the source-derived compatibility blocker.
- `assessment.source.json`, `generate_assessment.py`, and the closed Draft
  2020-12 `assessment.schema.json` produce the exact package graph, resource
  forecast, provider resolution, receipts, and fail-closed gates.
- `review-receipt.json` is intentionally pending until an independent reviewer
  binds a decision to the immutable candidate files.

Validate the committed candidate with:

```sh
python3 docs/sage-compatibility/m2/feasibility/clu-001160/generate_scope.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-001160/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/feasibility/clu-001160/test_feasibility.py
pnpm parallel:check
```
