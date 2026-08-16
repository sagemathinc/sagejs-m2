# M2 cluster `clu-000734`: power-series polynomials

This lane implements the frozen 15-operation, 136-occurrence cluster against
Sage 10.9 source commit `686dc1a8d420c2e0aabadd4f602d9a0aa4690c50` in
`src/sage/rings/power_series_poly.pyx`. The checked-in oracle is produced by
`capture-sage-10.9.py`; its version comes from the running Sage installation,
and recapturing it twice on the pinned runtime produced identical bytes.
`generate-scope.py` independently joins the authoritative assignment,
canonical-operation, and occurrence shards into `scope.json`, which records
all 15 operation IDs, all 136 occurrence IDs, and every input-resource hash.

The implementation remains ordinary CPython-parseable dynamic Python. It uses
the series family's existing FLINT polynomial and exact-matrix boundaries,
adds no dependency, and has no platform-specific code. Reversion uses Newton
iteration rather than a dense coefficient recurrence; after one JIT warm-up,
local `n=40,50,60` measurements were 33, 23, and 22 ms. `ZZ` is now accepted in addition to `QQ`
and prime fields because the existing legacy bridge already has an integer
polynomial representation.

## Operation disposition

| Operation | Occurrences | Disposition |
|---|---:|---|
| `monomial_coefficients` | 4 | implemented |
| `_symbolic_` | 10 | bounded: exact polynomial conversion only; symbolic `Order` is unavailable |
| `truncate` | 3 | implemented |
| `_mul_` | 2 | implemented |
| `pade` | 16 | implemented for nonsingular exact systems over `ZZ`, `QQ`, and prime fields; singular rational reconstruction remains a gate |
| `_unsafe_mutate` | 11 | intentionally unavailable: Sage.js series are immutable and their native resource is frozen |
| `integral` | 13 | implemented, including Sage's strict exact-divisibility behavior over `ZZ` |
| `reverse` | 53 | implemented over `ZZ`, `QQ`, and prime fields, including nonunit `ZZ` promotion; nested coefficient rings remain a gate |
| `_sub_` | 3 | implemented |
| `truncate_powerseries` | 3 | implemented |
| `_rmul_` | 3 | implemented |
| `polynomial` | 3 | implemented |
| `list` | 3 | implemented |
| `degree` | 4 | implemented |
| `valuation` | 5 | implemented, returning the canonical runtime `Infinity` for exact zero |

The cluster therefore has the pilot-valid `bounded-feasibility` disposition,
not an accepted full-compatibility claim. Its remaining gates are explicit,
finite packages: mutable native series state, symbolic big-O representation,
nested coefficient rings, 60 singular Padé cube cases, and the non-Linux
platform matrix. The focused tests bind implemented behavior to Sage 10.9,
including an exhaustive 243-case Padé fixture, and assert deliberate bounds
rather than silently dropping information.

`receipt.json` binds every follow-up package to the canonical occurrence map
in `scope.json` by operation ID, count, and a deterministic selection hash.
The four feature packages form independent DAG roots; the remaining-platform
package depends on all four, so the bounded work has a closed finite plan. Each
package records its oracle, benchmark policy, Windows fallback, resource
envelope, effort envelope, and exit criterion. The local bounded-surface
measurement repeats mutation rejection, finite symbolic rejection, and exact
symbolic conversion 100 times rather than treating either unsupported path as
an unmeasured assertion.

## Reproduction

```sh
/path/to/sage-10.9/bin/python capture-sage-10.9.py \
  --check sage-10.9-oracle.json
/path/to/sage-10.9/bin/python capture-pade-cube-sage-10.9.py \
  --check pade-cube-sage-10.9.json
python generate-scope.py --check scope.json
pnpm build
node --test test/series.cjs
node benchmark-reverse.cjs
node measure-bounds.cjs
pnpm test:baselib:strict
pnpm test:native
```
