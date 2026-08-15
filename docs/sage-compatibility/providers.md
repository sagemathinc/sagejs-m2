# Provider strategy

Sage functionality is not the sum of its dependencies, but four broad systems
currently provide a disproportionate amount of its hard mathematics: PARI,
Singular, GAP, and Maxima. Pretending they can all be replaced before useful
compatibility work starts would serialize the program for years. Exposing
their internal object models would create the opposite problem: Sage.js would
inherit global state, historical implementation choices, fragile ABI
contracts, and poor Windows portability.

The recommended bridge to evaluate is a single isolated native-or-Wasm engine
protocol:

```text
Sage.js parent/element
    -> canonical versioned request
    -> isolated worker (native or Wasm)
    -> canonical value/certificate/provenance
    -> Sage.js parent/element
```

Workers provide limits, cancellation, deterministic seeding, capability
discovery, versioned data packages, and crash isolation. Raw PARI `GEN`,
Singular ring/polynomial pointers, GAP objects, Maxima expressions, allocators,
and workspaces never cross the boundary. The same wire schema can allow native
Unix providers and qualified Wasm providers on Windows without making WSL,
MSYS2, MinGW, or Cygwin part of the supported user path. Maturity differs
sharply: PARI has mature official Wasm at roughly 15% of native speed; GAP
4.15.1 has a functional but large SharedArrayBuffer-dependent prototype;
Singular-in-browser remains an experimental qualification target.

This is a delivery and oracle bridge, not a decision to stop porting. Every
method-level trace identifies whether the long-term route is:

- already covered by FLINT/Arb or another focused provider;
- ordinary Sage/Python algorithm source that can be ported directly;
- a small algorithm worth porting from the engine with exact provenance;
- a focused native library such as msolve, eclib, cddlib, or Normaliz;
- a genuinely deep engine capability that should remain isolated for now.

## Highest-leverage systems

| System | What realistically depends on it | First boundary | Long-term direction |
|---|---|---|---|
| PARI/GP 2.17.1 | General number fields, ideals, class/unit/class-field work, advanced elliptic and L-function methods | Worker-local PARI stack; immediate canonical conversion | Replace high-volume operations with FLINT/Arb and ported algorithms; retain the difficult `bnf`/`bnr` tail and explicit GP sessions until evidence supports removal |
| Singular 4.4.1 | Broad polynomial ideals/modules, syzygies, resolutions, primary decomposition, local/noncommutative algebra | Worker-local current ring and allocators; canonical sparse polynomials/orders | Own polynomial/ideal/module semantics; grow FLINT mpoly, msolve, and ported algorithms; keep the hard tail isolated |
| GAP 4.15.1 | Broad permutation/matrix/FP/polycyclic groups, recognition, homomorphisms, characters, packages/data | Rooted worker-local handles; canonical groups/maps/permutations | Own packed permutations, BSGS, maps, and common groups; port algorithms and data incrementally |
| Maxima 5.47.0 | Sage-default solve, simplify, integrate, limits, sums, transforms, ODEs, assumptions | Persistent process with canonical expression/assumption conversion | Keep the Sage.js expression tree authoritative and port rule families; use Maxima for fidelity and oracle coverage during the transition |

The pinned Sage source contains direct literal PARI/GP references in 313 files,
Singular references in 160, GAP references in 194, and Maxima references in 21.
Those are lower bounds, not a transitive call graph. Dynamic provider tracing
is required before estimating what an engine prototype unlocks.

## Focused libraries

Keep and deepen GMP, MPFR, MPC, FLINT/Arb, OpenBLAS, M4RI, FFLAS-FFPACK, and
igraph. Add cddlib, Normaliz, msolve, eclib, fplll, HiGHS, nauty, or another
focused provider only after its public representation contract and benchmark
workload exist. Defer wholesale NTL, LinBox, M4RIE, GSL, SciPy, and polymake
integration unless a measured capability gap justifies their build,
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
