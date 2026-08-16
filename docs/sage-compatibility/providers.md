# Provider strategy

Sage.js must be one composable mathematical system, not an orchestration layer
over several complete computer-algebra systems. PARI, Singular, GAP, and
Maxima are therefore forbidden as runtime, distribution, optional-provider,
fallback, or required-test dependencies. This is machine-checked in
[`validate.mjs`](validate.mjs), not merely a preference in prose.

The prohibition addresses whole systems with independent object models,
allocators, global state, dispatch rules, runtimes, and performance profiles.
Repeated conversions between those worlds prevent end-to-end optimization and
can combine a strong algorithm in one layer with a poor downstream kernel in
another. Sage.js instead owns its parents, elements, expressions, polynomials,
ideals, groups, matrices, maps, certificates, caches, and hot data layouts.

External **libraries** remain welcome. A focused C/C++ library such as FLINT,
igraph, msolve, M4RI, OpenBLAS, or cddlib can be an excellent component, as can
a well-designed JavaScript ecosystem package such as numpy-ts. A candidate is
eligible when:

- it is designed as a library rather than a second interactive mathematical
  universe;
- its boundary is narrow, typed, ownership-safe, and compatible with
  Sage.js-owned representations;
- it supplies a measured algorithmic advantage instead of duplicating a broad
  runtime;
- failures, cancellation, determinism, threads, and resource lifetimes can be
  controlled by Sage.js;
- native Windows, portable fallback, license, notices, and reproducible builds
  are proven; and
- a benchmark ladder shows where it wins and where a unified Sage.js pipeline
  should bypass it.

## Historical systems: source and oracle only

The four systems still matter enormously as readable implementations,
publication maps, differential oracles, and benchmark competitors. They run
only in separate development or research environments. No release, standard
test, or supported computation may require them.

| Historical system | Algorithms to inventory and reimplement | Permitted use |
|---|---|---|
| PARI/GP 2.17.1 | General number fields, ideals, class and unit groups, class fields, Galois groups, local/global arithmetic, advanced curves and L-functions | Source study, traced Sage attribution, offline differential tests, benchmark comparison |
| Singular 4.4.1 | Groebner bases, polynomial modules, syzygies, resolutions, elimination, primary decomposition, local and noncommutative algebra | Source study, offline differential/certificate tests, benchmark comparison |
| GAP 4.15.1 | Permutation, finitely presented, polycyclic and matrix groups, recognition, homomorphisms, characters, representations, packages and data | Source/package/data inventory, offline differential tests, benchmark comparison |
| Maxima 5.47.0 | Assumptions, simplification, solving, integration, limits, sums, transforms, ODEs, and special functions | Source/rule study, offline expression corpus generation, differential and benchmark comparison |

The pinned Sage source contains direct literal PARI/GP references in 313 files,
Singular references in 160, GAP references in 194, and Maxima references in 21.
Those lower bounds identify replacement work; they are not candidate runtime
seams. Dynamic tracing should map each call to an owned representation,
algorithm family, publication/source reference, certificate, benchmark family,
and prerequisite DAG node.

## Focused libraries

Keep and deepen GMP, MPFR, MPC, FLINT/Arb, OpenBLAS, M4RI, FFLAS-FFPACK, igraph,
and useful JavaScript packages such as numpy-ts. Add cddlib, Normaliz, msolve,
fplll, HiGHS, nauty, or another focused provider only after its public
representation contract and benchmark workload exist. A focused library such
as eclib is ineligible while it transitively requires a forbidden whole-system
runtime; an explicit option is to maintain a focused eclib fork that removes
PARI, alongside porting the relevant algorithms. Existing JavaScript libraries
also deserve algorithm-by-algorithm evaluation: Cortex Compute Engine may
already supply strong symbolic integration or related clusters and should be
deepened, forked, or improved upstream when it meets the semantic and
performance contract. Defer wholesale NTL, LinBox, M4RIE, GSL, SciPy, and
polymake integration unless a measured capability gap justifies their build,
distribution, licensing, and Windows cost.

One semantic discrepancy should be resolved early: Sage distinguishes
`ComplexField`, represented by two MPFR components, from `MPComplexField`,
which uses MPC. The Sage.js baseline describes `ComplexField` as MPC-backed.
The ledger must decide the public precision semantics instead of treating MPFR
and MPC as interchangeable implementation details. See Sage's
[`complex_mpfr`](https://doc.sagemath.org/html/en/reference/rings_numerical/sage/rings/complex_mpfr.html)
and
[`complex_mpc`](https://doc.sagemath.org/html/en/reference/rings_numerical/sage/rings/complex_mpc.html)
documentation.

See [`providers.json`](providers.json) for seed decisions, versions, licenses,
portability notes, and primary sources. License entries are engineering
inventory, not legal advice; every shipped binary still requires a
pin-specific notice and distribution audit.
