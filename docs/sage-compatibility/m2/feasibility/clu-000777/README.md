# M2 `clu-000777`: matrix polynomial dense

## Result

This lane preserves the compatibility gap and proposes a **bounded-feasibility** disposition. It does not claim a partial implementation.

The frozen cluster contains one dense polynomial-matrix class and fourteen methods. Exact scope reconstruction binds all 15 operations and all 15 occurrences. The pilot workflow passed, but it runs only the neighboring `is_constant` doctest; it exercises none of the selected surface.

Five fresh pinned Sage 10.9 processes execute every selected operation with positive, negative, row/column, shifted, empty, transformation, annihilation, determinant, and remainder observations. All normalized result hashes are stable. The same evidence includes a matrix-size structural benchmark ladder and representative reduction/interpolation/relation timings. Peak Sage resident memory was about 234 MiB on `compute-vm`.

Five fresh Sage.js processes reproduce the actual blocker:

- finite fields and univariate polynomial arithmetic work;
- `sage.matrix.matrix_polynomial_dense` is absent;
- all three tested polynomial-matrix construction routes fail;
- without a polynomial matrix, all fourteen selected methods are unreachable.

The selected operations are coupled. The source dependency record shows that the advanced bases require polynomial-matrix construction and arithmetic, shifted degree/leading primitives, weak-Popov/Popov reduction, Hermite/kernel machinery, approximant bases, and quotient/remainder support. Implementing only the easy structural methods would not complete the frozen cluster.

## Closed implementation plan

The assessment partitions the complete surface into six finite work packages:

1. unified polynomial-matrix representation and constructor routing;
2. structural degree/coefficient/leading primitives;
3. Popov and minimal-kernel predicates;
4. weak-Popov and reduced-form transformations;
5. minimal interpolant and relation bases;
6. complete oracle, resource, fallback, provider, and four-platform closure.

The derived total is 33–59 implementer-days, with a 28–50 day critical path. These are planning bounds, not elapsed-time promises. Every package carries the same deterministic benchmark dimensions, per-case resource envelope, four-platform requirements, forced dynamic fallback, normalized output equivalence, and independent certificate requirements.

The intended architecture is ordinary CPython-parseable mathematics over the unified `Matrix` representation. Source-transparent native lowering is eligible only after measurement. PARI, Singular, whole Sage, and subprocess CAS routes are forbidden at runtime and as fallbacks.

## Evidence boundaries

The Sage implementation is Cython. Python profiling cannot observe its internal C frames, so the provider result is deliberately narrow: across five selected-surface runs there are zero Python-profile-visible provider calls and zero provider import deltas; the frozen inventory has zero provider clues; and the exact selected source boundaries contain no runtime provider edge. The six lexical whole-CAS-name hits are recorded verbatim: two are PARI doctest requirement tags in an unselected method and four are ordinary mathematical uses of “singular.”

The exact source, probes, runners, measurements, work-package plan, generated assessment, and exact closed schema are receipt-bound. An independent read-only reviewer approved candidate commit `85b22fa3e67c90c3214df6dadc4b9bdca4de8e14` after reproducing the Sage oracle and Sage.js blocker. The verdict and detailed checks are bound in `review-receipt.json`.

Run the focused audit with:

```bash
python3 docs/sage-compatibility/m2/feasibility/clu-000777/test_feasibility.py
```

Regenerate the derived assessment with:

```bash
python3 docs/sage-compatibility/m2/feasibility/clu-000777/generate_assessment.py
```
