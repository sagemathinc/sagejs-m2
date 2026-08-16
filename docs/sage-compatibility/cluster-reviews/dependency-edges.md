# M1 dependency-edge review

This is an independent review of the 28 portfolio-level dependency seeds in
`capability-ledger.seed.json`.  A portfolio seed is a hypothesis, not a license
to connect every cluster in one portfolio to every cluster in another.  This
review emits at most one representative cluster contract for each seed and
only when operations on both endpoints make that contract concrete.

Edge direction is **dependent to prerequisite**.  The JSON overlay contains 27
hard edges: 7 `semantic_requires`, 6 `representation_requires`, and 14
`algorithm_requires`.  It contains no provider edges.  In particular, none of
the edges makes a whole mathematical system a runtime or distribution
dependency; all contracts name Sage-owned semantics, representations, or
algorithms that can be implemented directly or by an independently reviewed
library.

## Provenance

- Reviewer: `codex-cluster-dependency-review`
- Review revision: `c7ebc850/23e12e2a`
- Final fragment commit read by this review: `27d07a3c`
- Target: Sage 10.9 at `686dc1a8d420c2e0aabadd4f602d9a0aa4690c50`
  and Sage.js at `950f0134dd51ca66776dc3d6290a5807cf3fd77f`
- Reviewed cluster frame: 5,893 clusters from all six final fragments

The exact fragment SHA-256 digests read were:

| Fragment | SHA-256 |
|---|---|
| `review-00.json` | `14074ba88aaccae88df0d6240610c6ab9d58822f975df768862f1ecace09f23d` |
| `review-01.json` | `b01bef3cd03ef496ac1a4229f2618ee7f5ecef3acfc8b6340785e7ce4cde5d29` |
| `review-02.json` | `35680ca4a43620791fc083ab9b629408d28ebcea5522d50dff26c5135a349e17` |
| `review-03.json` | `9aa7ae513ae97a616fb6420eb7c7e068b689205d45b8cc27e1fee6c270ff3261` |
| `review-04.json` | `df551e47753dca0ec30b3881883bc3908c01830e1215e7e7836228a2844d6dd6` |
| `review-05.json` | `51a2269e3e463f2a4f5dc4c2e63a448206c7c2a586aac845bd1e29ff2063c176` |

## Portfolio-seed coverage

The operation names below are evidence for the selected contract, not a claim
that the edge covers every cluster in either portfolio.

| # | Portfolio seed | Reviewed representative | Evidence and contract |
|---:|---|---|---|
| 1 | algebraic-structures -> object-model | `clu-000382 -> clu-000151` (`semantic_requires`) | Ring-extension coercion and homsets consume canonical element coercion and binary dispatch. |
| 2 | exact-arithmetic -> object-model | `clu-001163 -> clu-000151` (`semantic_requires`) | Finite-ring elements and integer-mod conversion maps consume parent identity and element coercion. |
| 3 | polynomials-series -> object-model | `clu-000042 -> clu-000151` (`semantic_requires`) | Laurent-series element construction, coercion, and change of ring consume canonical parent selection. |
| 4 | polynomials-series -> exact-arithmetic | `clu-001083 -> clu-000116` (`algorithm_requires`) | Integer polynomial gcd, factorization, pseudo-division, content, and discriminant consume exact integer arithmetic. |
| 5 | linear-algebra -> object-model | `clu-000869 -> clu-001136` (`semantic_requires`) | Free-module homspaces consume domain/codomain/category and endomorphism-set identity. |
| 6 | linear-algebra -> exact-arithmetic | `clu-000411 -> clu-000116` (`algorithm_requires`) | Exact matrix spaces consume integer-ring characteristic, conversion, and divisibility semantics. |
| 7 | commutative-algebra -> polynomials-series | `clu-001729 -> clu-002103` (`representation_requires`) | Groebner operations consume backend-independent multivariate coefficients, exponent tuples, term order, and monomial reduction. |
| 8 | commutative-algebra -> linear-algebra | `clu-004743 -> clu-000108` (`algorithm_requires`) | Free resolutions consume ranked free modules, ordered bases, coordinates, submodules, and module maps. |
| 9 | fields-valuations -> polynomials-series | `clu-000621 -> clu-001083` (`representation_requires`) | A number field consumes a stable defining-polynomial parent, coefficients, degree, and quotient-ring handoff. |
| 10 | fields-valuations -> linear-algebra | `clu-000565 -> clu-000108` (`algorithm_requires`) | Relative number-field vector-space conversion consumes an exact free-module basis and coordinate convention. |
| 11 | groups-representations -> object-model | `clu-000001 -> clu-000095` (`semantic_requires`) | Permutation-group actions consume actor/domain identity, side convention, invocation, and underlying-set semantics. |
| 12 | combinatorics -> object-model | `clu-000188 -> clu-001189` (`semantic_requires`) | Permutation families consume finite-enumerated iteration, membership, cardinality, rank, and unrank. |
| 13 | graphs-matroids -> linear-algebra | `clu-000952 -> clu-000411` (`algorithm_requires`) | Represented matroids consume coefficient matrices, rank, row spaces, and submatrices. |
| 14 | polyhedra-discrete-geometry -> linear-algebra | `clu-001755 -> clu-000411` (`representation_requires`) | Polyhedral constraints expose an `A` matrix and `b` vector with fixed orientation and coefficient ring. |
| 15 | topology-homology-knots -> linear-algebra | `clu-000530 -> clu-003110` (`algorithm_requires`) | Integral chain-complex rank, Betti, and torsion operations consume exact boundary matrices and Smith form. |
| 16 | analytic-number-theory -> fields-valuations | `clu-001085 -> clu-000409` (`algorithm_requires`) | Local genus symbols consume prime-adic valuation, unit decomposition, roots, and precision semantics. |
| 17 | arithmetic-geometry -> commutative-algebra | `clu-000212 -> clu-001063` (`representation_requires`) | Affine morphism indeterminacy loci, images, and Jacobians consume multivariate rings, ideals, reduction, and Groebner access. |
| 18 | arithmetic-geometry -> fields-valuations | `clu-000171 -> clu-000930` (`algorithm_requires`) | Elliptic-curve local data and conductors consume prime-ideal factorization, residue, norm, and ramification data. |
| 19 | modular-forms -> linear-algebra | `clu-001279 -> clu-000329` (`algorithm_requires`) | Modular-symbol relation and period matrices consume exact sparse-matrix construction and transformation. |
| 20 | modular-forms -> fields-valuations | `clu-003723 -> clu-000409` (`algorithm_requires`) | Overconvergent distributions and p-adic L-series consume valuation, precision propagation, lifting, and change of ring. |
| 21 | symbolics-calculus -> object-model | `clu-000260 -> clu-000151` (`semantic_requires`) | Symbolic expressions consume element parent identity, coercion, and operator dispatch. |
| 22 | numerical-scientific -> linear-algebra | `clu-003206 -> clu-000411` (`representation_requires`) | Numerical matrix backends consume dense matrix dimensions, indexing, coefficient conversion, and construction. |
| 23 | manifolds-tensors -> symbolics-calculus | `clu-000566 -> clu-000260` (`algorithm_requires`) | Coordinate functions and Jacobians consume symbolic variables, substitution, differentiation, and simplification. |
| 24 | manifolds-tensors -> linear-algebra | `clu-001090 -> clu-000438` (`representation_requires`) | Differential forms and tangent maps consume finite-rank modules, frames, duals, exterior powers, and tensors. |
| 25 | coding-crypto-games -> exact-arithmetic | `clu-000115 -> clu-001163` (`algorithm_requires`) | Linear-code words, generators, and duals consume exact arithmetic in their finite alphabet. |
| 26 | coding-crypto-games -> linear-algebra | `clu-000115 -> clu-000411` (`algorithm_requires`) | Generator and parity matrices consume row-space, rank/kernel, and base-ring-aware matrix operations. |
| 27 | plotting -> symbolics-calculus | `clu-001307 -> clu-000260` (`algorithm_requires`) | Grid-evaluation setup consumes symbolic variable discovery, callable conversion, substitution, and numerical evaluation. |
| 28 | interfaces-distribution -> language-runtime | **Omitted** | The seed describes infrastructure policy spanning capability registration, installers, and packaging. No single reviewed runtime cluster and provider form an honest representative contract. Encoding it as `distribution_requires` would also require inventing a provider relationship. Reassess at M2's architecture/distribution layer. |

Coverage is therefore 27 emitted representatives and one explicit omission.
There is no inferred cross product and no nonblocking provider edge.

## Graph review

Every endpoint exists in the six-fragment frame and its `portfolioId` matches
the corresponding side of the portfolio seed.  Every edge has a distinct
`(from, to, type)` key, a named contract, a direct operation-based rationale,
and reviewer provenance.  The 27-edge hard graph has 39 referenced endpoint
clusters.

Across all 5,893 reviewed clusters, Tarjan analysis yields 5,893 singleton
strongly connected components, zero cyclic components, and therefore zero
serial blockers caused by cycles.  With prerequisites scheduled first, the
layers are:

| Layer | Cluster count | Meaning |
|---:|---:|---|
| 0 | 5,867 | 13 referenced prerequisite endpoints plus 5,854 clusters intentionally left independent by this sparse representative review. |
| 1 | 19 | Direct dependents whose selected prerequisite endpoints are in layer 0. |
| 2 | 7 | `clu-000115`, `clu-000566`, `clu-000621`, `clu-000952`, `clu-001307`, `clu-001755`, and `clu-003206`. |

The maximum reviewed dependency depth is two.  An unlinked cluster is not a
claim of mathematical independence; it means M1 lacks a directly reviewed
cluster contract for it.  Adding portfolio-wide edges merely to make this
schedule denser would turn advisory seeds into unsupported cross-product
inference.
