# M2 calibrated-pilot contract

The pilot frame is frozen by [`pilot-selection.json`](pilot-selection.json).
Its 50 reviewed M1 clusters cover all 23 portfolios: two per portfolio plus a
third boundary cluster in each of the four long-pole portfolios. Selection is
deterministic and evidence-stratified; implementation progress cannot replace
an inconvenient selected cluster with an easier one.

## Required cluster disposition

Each selected cluster receives exactly one reviewed final disposition:

1. `accepted-implementation`: the selected behavior is implemented and all
   required correctness, architecture, benchmark, and platform receipts pass;
2. `bounded-feasibility`: the pilot records a concrete measured blocker,
   preserves the compatibility gap, and emits finite follow-up work packages;
3. `invalid-cluster-boundary`: adversarial review demonstrates that the M1
   cluster must be split or merged before implementation. Every operation and
   occurrence remains accounted for in the replacement boundary.

`in-progress`, `unknown`, and a timeout without a measured blocker are not
final dispositions.

## Evidence required per cluster

Every cluster record must bind:

- the exact M1 cluster, operation, occurrence, source, and selection receipts;
- a reviewed semantic boundary and any corrected split/merge decision;
- representative Sage workflows and deterministic inputs;
- dynamic call traces joined to exact source locations and provider identities;
- explicit resolution of every static PARI, Singular, GAP, or Maxima clue in
  the selected source frame as observed, unobserved, unreachable, data-only,
  optional, or still unresolved;
- the Sage.js-owned representation boundary and implementation strategy;
- the ordinary CPython-parseable implementation or a bounded feasibility
  report, following the repository architecture decision order;
- differential Sage 10.9 examples and an independent invariant, certificate,
  publication, or eligible focused-library oracle where applicable;
- focused regression tests and a deterministic benchmark size ladder;
- dynamic Sage.js, compiled Sage.js when applicable, Sage 10.9, and eligible
  focused-provider measurements with output equivalence checks;
- Linux x64 evidence plus native Windows x64 support or an explicit tested
  capability fallback;
- elapsed implementer time, compute time, model/reasoning class, review cycles,
  failed approaches, integration time, and peak disk/memory observations.

Performance is an envelope, not a single timing. Randomized algorithms record
seeds, success probability, and proof/certificate status. Benchmark receipts
name CPU, OS, toolchain, cold/warm policy, repetitions, dispersion, timeout,
and the actual selected provider.

## Historical-provider rule

PARI, Singular, GAP, and Maxima exist only inside the pinned offline Sage
oracle. A trace of one of these providers creates a replacement fact with:

- caller and callee source identities;
- argument and result representation families without private user data;
- algorithm or data classification;
- publication/source provenance to investigate;
- certificate and differential-oracle requirements;
- candidate typed-Python, source-transparent native, or eligible focused-
  library route;
- explicit prerequisite and follow-up work-package IDs.

The trace is never permission to load that provider from Sage.js. Generated
artifacts and tests fail closed if any selected Sage.js runtime, package,
fallback, optional provider, or required test dependency names a forbidden
whole CAS.

## Pilot closure

M2 closes only when all 50 selected clusters have a reviewed disposition,
every selected workflow has a trace receipt, every selected static historical
clue has an explicit trace disposition, and the forecast report replaces the
roadmap's speculative ranges with observed distributions. Report medians and
dispersion separately for implementation, feasibility, review, integration,
CI/platform repair, compute, and model usage. Preserve long-pole uncertainty;
do not extrapolate breadth-cluster throughput to number fields, Groebner
bases, broad group algorithms, or symbolic calculus without a separate bound.

