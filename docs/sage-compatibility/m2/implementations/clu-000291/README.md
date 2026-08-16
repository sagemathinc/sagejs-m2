# M2 cluster `clu-000291`: Gaussian-mixture distributions

This lane proposes a `bounded-feasibility` candidate for the frozen 15 public
symbols and 15 occurrences in `sage.stats.hmm.distributions` and
`sage.stats.hmm.util`. It does not add a partial runtime class.

`generate-scope.py` joins the authoritative assignment, canonical-operation,
and input-occurrence shards and records all 100 input-resource hashes. The
result is exactly 15 operations, each bound to one unique occurrence. The Sage
authority is tag 10.9, commit
`686dc1a8d420c2e0aabadd4f602d9a0aa4690c50`; the fixture binds the exact
distribution, utility, TimeSeries, IntList, randstate, and plotting sources.

## What the evidence establishes

The density and normalization core is small, direct, and portable. A Gaussian
mixture clamps negative weights, replaces nonpositive standard deviations,
normalizes its weights (or makes an all-zero vector uniform), evaluates the
weighted Gaussian sum, and stores mutable fixed flags. The selected TimeSeries
normalizer clips a half-open slice in place and rescales it. The apparently
concrete `DiscreteDistribution` and `GaussianDistribution` classes are only
skeletal subclasses whose inherited `sample` and `prob` methods raise
`NotImplementedError`.

The full cluster is not a safe leaf implementation:

- Sage sampling consumes GMP `gmp_randstate_t` bit draws and polar Box–Muller.
  Sage.js has a different shared seeded stream. The checked seed-20260816 probe
  demonstrates the mismatch; substituting the existing RNG would not be exact
  seeded Sage behavior.
- The selected `sage.stats.hmm` module surface is absent, and the current lane
  registry has no numerical-statistics implementation owner. Exposing it
  requires an integration-owned module/lane decision.
- Sage's selected unpickler accepts raw native cache objects. Sage.js requires
  a validated, endian-independent SagePack codec and must not execute legacy
  pickle reducers.
- A candidate must pass native Windows x64, Linux arm64, and macOS arm64
  receipts. Only Linux x64 feasibility evidence exists today.

Sage 10.9 also has two `noexcept` defects: invalid `prob_m` and an invalid
underweighted sampling path print ignored exceptions and return `0.0`. The
future implementation package must explicitly choose exact defect reproduction
or a documented correction to real `IndexError`/`RuntimeError`; this lane does
not silently invent either policy.

## Certificates and resources

The seeded oracle is byte-identical across repeated captures. It includes exact
density/component tables, constructor and mutation states, direct unpickling,
TimeSeries normalization, three short seeded streams, and a 50,000-sample
certificate. The analytic mean, variance, and fourth central moment derive a
joint Chebyshev failure bound below `0.02`; the observed mean and true-centered
second moment pass their fixed tolerances. Plot evidence binds a seeded
adaptive `Graphics`/`Line` trace.

The compute-vm Sage reference benchmark uses one warm-up and five repetitions
at 1,000 through 1,000,000 elements and records min/median/max dispersion. At
one million operations, median sample, density, and normalization times were
approximately 0.101 s, 0.088 s, and 0.0016 s. The benchmark process peaked at
334,164 KiB because the largest density ladder materializes one million input
points.

`receipt.json` closes the remaining work into five packages: portable core,
RNG authority, plotting, safe serialization, and terminal platform receipts.
Every package has exact operation/occurrence bindings, independent oracles and
invariants, a benchmark ladder, native-Windows fallback policy, resource cap,
effort range, and an unproduced acceptance receipt. Total estimated effort is
9–15 implementer-days; the critical path is 6–10 days.

## Reproduction

```sh
python3 generate-scope.py --check scope.json
/path/to/sage-10.9/bin/python capture-sage-10.9.py \
  --source-root /path/to/sage-10.9 --check sage-10.9-oracle.json
/path/to/sage-10.9/bin/python benchmark-sage-10.9.py
node probe-sagejs.cjs --check
python3 generate_assessment.py --check
node --test ../../../../../test/statistics-hmm.cjs
```
