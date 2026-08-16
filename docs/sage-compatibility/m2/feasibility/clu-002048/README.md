# `clu-002048` — ideal protocol bounded feasibility

This directory closes the frozen M2 disposition for the “Ideal Protocol:
Rings / Polynomial” cluster without claiming a partial runtime implementation.
The exact authority is 30 doctest-block operations, 376 runnable occurrences,
577 historical Singular clues, and four focused msolve clues.

The selected surface is not a small wrapper around Sage.js's existing
`PolynomialIdeal`. It includes the low-level libSingular multivariate element
protocol, parent/coercion and serialization semantics, noncommutative
g-algebra standard and two-sided bases, syzygies and substitution, field
guards, and Weil restriction. Current Sage.js demonstrably has useful
commutative FLINT-backed ideal/Groebner prerequisites, but both selected Sage
module paths and the noncommutative foundation are absent. Implementing only
the easy commutative subset would split protocol/provider state and fail the
frozen unit.

Evidence includes:

- exact generated operation, occurrence, workflow, trace, assessment, and
  provider-clue bindings;
- exact Sage 10.9 source bytes and SHA-256 receipts;
- a fresh 2,352-test long-doctest run over both pinned source files;
- five isolated Sage 10.9 semantic/invariant and benchmark processes covering
  every selected doctest group;
- five isolated current Sage.js processes proving the prerequisite/gap state,
  with exact source bytes, SHA-256, and git blobs;
- a row-by-row disposition for all 581 static clues that never promotes a
  lexical clue to dynamic-call proof;
- nine finite packages whose derived partition assigns every operation,
  occurrence, and clue exactly once, with provider-off, resource, benchmark,
  packaging, and four-platform acceptance contracts.

Singular or whole Sage subprocess fallback is forbidden. A narrow provider
library is eligible only when native Linux x64/arm64, native Windows x64, and
macOS arm64 receipts pass together with forced-capability-off correctness and
exception-safe state restoration. msolve remains an optional focused direct
provider: absence must fail explicitly unless the complete provider-free path
has equivalent values, parents, representations, warnings, and errors.

Validate the package with:

```bash
python3 docs/sage-compatibility/m2/feasibility/clu-002048/test_feasibility.py
```

Before independent review, the sole expected false assessment gate is
`independentlyReviewed`. The review receipt and generated assessment are sealed
in a follow-up commit after a separate read-only reviewer approves the exact
substantive candidate.
