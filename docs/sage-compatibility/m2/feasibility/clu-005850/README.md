# M2 `clu-005850`: generic polynomial contract

## Result

This lane preserves the compatibility gap and proposes a **bounded-feasibility** disposition. It does not claim that implementing the representative `MPolynomial_polydict.coefficient` method completes the cluster.

The exact frozen authority contains 29 operations and 29 occurrences across eight modules and several distinct representations: ordinary polynomial dictionaries, libSingular commutative polynomials and monomial-ring operations, noncommutative plural polynomials, p-adic dense polynomials, a generic constructor, NTL modular polynomials, and MPFR real polynomials. All 579 historical static clues are retained and classified. The passing pilot runs only a neighboring `MPolynomial_libsingular.__deepcopy__` doctest and exercises none of the selected surface.

Five fresh Sage 10.9 processes execute every selected operation. All 29 normalized semantic hashes are stable. The oracle also includes a five-sample coefficient ladder at 8, 32, 128, and 512 terms for both the ordinary polydict and libSingular representations. Peak Sage resident memory was approximately 226 MiB on `compute-vm`.

Exact ELF interposition isolates the selected calls from initialization and output serialization. It observes:

- one libSingular ring-change call in each of 13 selected libSingular operations;
- 130 NTL calls in `make_element`;
- 16 MPFR calls in `make_PolynomialRealDense`;
- expected GMP/MPFR base-ring arithmetic in generic symbolic-polynomial cases;
- no selected GAP or PARI calls, despite their module-level historical clues.

A fully built Sage.js runtime can construct unified QQ multivariate polynomials. However, all eight selected module paths and all 29 exact symbols are absent. Of fourteen common element/ring methods checked on the unified type, only `univariate_polynomial` exists; the other thirteen are absent. This is a feature boundary, not a missing-build artifact: the baseline binds the exact runtime commit, FLINT addon, source, probe, and five stable process results.

## Closed implementation plan

Six finite packages cover the entire frozen surface:

1. eighteen common commutative/noncommutative multivariate element operations;
2. six provider-free monomial-ring operations;
3. four p-adic/generic/NTL/MPFR constructors;
4. the `monomial_exponent` primitive;
5. provider, clue, capability, and fallback closure;
6. complete differential, benchmark, resource, and four-platform acceptance.

The derived total is 38–67 implementer-days, with a 29–51 day critical path. These are finite planning bounds, not elapsed-time promises.

An independent read-only review approved exact evidence candidate `e26297913cced99d0b69bfb39f09c75870cd6528` after fresh full Sage, provider, and Sage.js reproductions. The generated assessment binds that durable review receipt and fails closed if its decision, blocker list, or reviewed commit changes.

Common commutative operations belong on the unified Sage.js multivariate representation in ordinary CPython-parseable Python. Singular is forbidden as a runtime dependency or fallback. NTL is eligible only after an explicit native-Windows dependency decision and correct capability-off fallback. GMP and MPFR may be reused only through existing arithmetic primitives or declared focused boundaries.

Run the focused audit with:

```bash
python3 docs/sage-compatibility/m2/feasibility/clu-005850/test_feasibility.py
```
