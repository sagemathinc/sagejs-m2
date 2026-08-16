# M1 public-symbol gap review

This directory contains the independent, fail-closed review of all 15,940
typed public-symbol accounting gaps. The review does not turn any gap into a
public symbol, claim pinned-source authority, or mark any compatibility gap as
resolved.

For the 12,242 runtime-occurrence gaps, the exact same `occ-symbol-*`
occurrence's reviewed cluster and portfolio are retained as context only. No
gap receives a primary cluster. All indirect module-majority proposals are
rejected as too coarse, so every gap has the `unresolved-evidence-gap`
disposition.

Run the validator from the repository root:

```sh
python3 docs/sage-compatibility/public-symbol-gap-review/review.py
```

Use `--write` only to regenerate the deterministic reviewed artifact after an
intentional review update. The tool is bound to the exact reviewed accounting
manifest and fails if any source receipt, population, reason taxonomy,
occurrence mapping, or reviewed cluster evidence changes.
