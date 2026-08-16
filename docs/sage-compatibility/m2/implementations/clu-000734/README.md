# M2 cluster `clu-000734`: power-series polynomials

This lane implements the frozen 15-operation, 136-occurrence cluster against
the exact Sage 10.9 source in `src/sage/rings/power_series_poly.pyx`. The
checked-in oracle is produced by `capture-sage-10.9.py`; recapturing it twice
on the pinned Sage runtime produced identical bytes.

The implementation remains ordinary CPython-parseable dynamic Python. It uses
the series family's existing FLINT polynomial boundary, adds no dependency,
and has no platform-specific code. `ZZ` is now accepted in addition to `QQ`
and prime fields because the existing legacy bridge already has an integer
polynomial representation.

## Operation disposition

| Operation | Occurrences | Disposition |
|---|---:|---|
| `monomial_coefficients` | 4 | implemented |
| `_symbolic_` | 10 | bounded: exact polynomial conversion only; symbolic `Order` is unavailable |
| `truncate` | 3 | implemented |
| `_mul_` | 2 | implemented |
| `pade` | 16 | implemented for nonsingular exact systems; degenerate rational-reconstruction normalization remains a gate |
| `_unsafe_mutate` | 11 | intentionally unavailable: Sage.js series are immutable and their native resource is frozen |
| `integral` | 13 | implemented, including `ZZ` to `QQ` promotion |
| `reverse` | 53 | implemented over `ZZ`, `QQ`, and prime fields, including nonunit `ZZ` promotion; nested coefficient rings remain a gate |
| `_sub_` | 3 | implemented |
| `truncate_powerseries` | 3 | implemented |
| `_rmul_` | 3 | implemented |
| `polynomial` | 3 | implemented |
| `list` | 3 | implemented |
| `degree` | 4 | implemented |
| `valuation` | 5 | implemented, including `+Infinity` for exact zero |

The cluster is therefore a bounded partial implementation, not an accepted
full-compatibility claim. Its remaining gates are explicit: mutable native
series state, symbolic big-O representation, nested coefficient rings, and
degenerate Padé reconstruction. The focused test binds all implemented
behavior to the Sage 10.9 fixture and asserts the two deliberate bounded
failures rather than silently dropping information.

## Reproduction

```sh
/path/to/sage-10.9/bin/python capture-sage-10.9.py \
  --check sage-10.9-oracle.json
pnpm build
node --test test/series.cjs
pnpm test:baselib:strict
pnpm test:native
```

