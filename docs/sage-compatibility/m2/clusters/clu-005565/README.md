# M2 cluster `clu-005565`: graded resolutions

Disposition: **independently reviewed `bounded-feasibility`**, awaiting integration.
This is not a Sage.js implementation receipt.

## Result

The frozen cluster is exactly four canonical operations and four authoritative
occurrences in `sage.homology.graded_resolution`:
`GradedFiniteFreeResolution`, `GradedFiniteFreeResolution_singular`, `betti`,
and `shifts`. The source authority is the 19,411-byte Sage 10.9 file with
SHA-256
`d9db6d799fda6f87a13b52d3b4f6450d602869d5addfc075698ea394db99e7ce`.

The pinned oracle covers all four resolution selectors, a twisted cubic, a
complete intersection, multigrading, class/MRO identity, lazy construction,
boundary indices, and exact exception behavior. Every consecutive
differential product is zero. Shifts, Betti multiplicities, Koszul ranks, and
independent Hilbert numerators agree. One subtle Sage 10.9 behavior is retained:
an all-degree multigraded `betti` query raises `TypeError: mutable vectors are
unhashable`; a query with an explicitly immutable degree succeeds.

This cluster is not a sound leaf implementation. Sage.js already has exact QQ
multivariate polynomial ideals, bounded FLINT ideal Gröbner bases, and exact
matrices. It does not have canonical free modules/morphisms, finite free
resolutions, module Gröbner bases or syzygies, graded shifts, or either
`sage.homology` module. The current FLINT boundary has no module-syzygy
operation. Adding the four selected names would therefore fabricate results
instead of computing general resolutions.

The finite follow-up graph has six packages: graded module representation,
free-resolution core, module syzygy/provider replacement, the selected graded
API, canonical integration, and oracle/platform closure. It exactly partitions
all four operations and occurrences. Its derived total and critical path are
64--123 person-days. Every package has a correctness oracle, deterministic
size ladder, resource envelope, ordinary-Python fallback, and Linux x64,
Linux arm64, native Windows x64, and macOS arm64 plan.

## Singular evidence

The frozen M2 workflow imports the module only, so its provider-zero result is
not semantic evidence. The focused probes execute the pinned source with one
isolated Sage process per case, Python line events restricted to the exact
source file, and ELF symbol interposition for covered native providers.

All 13 static Singular clue lines are observed: imports at 508/509, common
module conversion at 517, `mres` at 521, the Schreyer path at 524--526, the
standard path at 529--530, the heuristic path at 533--535, and graded result
conversion at 538. The selected phases make respectively 13, 21, 17, and 22
interposed Singular calls for `minimal`, `shreyer`, `standard`, and
`heuristic`. The collector covers GAP, PARI, and Singular. Maxima is explicitly
unmeasured, not assigned a numeric zero. No whole CAS is eligible as a runtime,
optional dependency, fallback, or test provider.

## Performance and resources

The Sage benchmark constructs quadratic monomial complete-intersection
resolutions with two through six generators. Each size uses two discarded
warmups and seven measured fresh constructions, and a timing is accepted only
after Koszul shifts, total Betti number `2^n`, length, and exact zero-product
certificates pass. At six generators the median is about 8.1 ms on the compute
VM. The largest pinned Sage process peaks at 233,912 KiB RSS.

The evidence host is an AMD EPYC 7B13 Linux x86-64 VM with 60 logical/real
CPUs, 253,325,811,712 bytes RAM, and 477,560,958,976 bytes free on the
persistent `/home/user` volume at capture time. The pinned Sage prefix is about
5.41 GB, Sage source about 292 MB, and the measured Sage.js checkout/build
about 1.62 GB. Reproduction is bounded at roughly 11 GB free disk, 4 GiB RAM,
and eight recommended CPUs; the much larger pilot VM is convenient, not
required.

## Artifacts

- [`scope.json`](scope.json) binds the M1 cluster, every operation and
  occurrence, selection, source, workflow, trace, clue, and compressed shard.
- [`sage-10.9-oracle.json`](sage-10.9-oracle.json),
  [`benchmark-sage-10.9.json`](benchmark-sage-10.9.json), and
  [`provider-measurement.json`](provider-measurement.json) retain semantic,
  invariant, benchmark, source-line, and ELF evidence.
- [`sagejs-measurement.json`](sagejs-measurement.json) and
  [`prerequisite-audit.json`](prerequisite-audit.json) preserve both the
  existing reusable assets and the measured missing stack.
- [`assessment-source.json`](assessment-source.json) is the editorial package
  contract. [`generate_assessment.py`](generate_assessment.py) receipt-binds
  all evidence, derives clue dispositions/forecast/gates, and emits the closed
  source and assessment schemas.
- [`review-receipt.json`](review-receipt.json) binds the independent approval
  to exact commit `54483a3f3b28c1995b3f06a666b6213eb2c8983e`, its reviewed evidence hashes,
  accepted limitations, and validation record.

Validate locally:

```sh
python3 docs/sage-compatibility/m2/clusters/clu-005565/generate_scope.py --check
python3 docs/sage-compatibility/m2/clusters/clu-005565/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/clusters/clu-005565/test_feasibility.py
pnpm parallel:check
```
