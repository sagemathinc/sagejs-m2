# M2 bounded feasibility: `clu-002045`

Disposition candidate: **`bounded-feasibility`**, independently approved and awaiting integration review.

This is not an implementation receipt. It preserves the full compatibility gap
for all 16 selected `ComplexIntervalField` operations and all 16 authoritative
public-symbol occurrences.

## Result

All nine isolated Sage 10.9 semantic groups pass on `compute-vm`. Together they
cover parent caching and identity, the field protocol, construction and middle
fields, the `Element` attribute, generator validation, `pi`, roots of unity,
random pass-through, scientific notation, rectangular boxes, and precision
enclosures. The nine fresh processes take about 3.2 seconds total after process
startup and peak at about 111 MiB RSS. Exact conversion of `1/3` is confirmed
to remain enclosed at 10, 53, 100, and 256 bits.

The selected Python parent methods are not a leaf implementation boundary.
Sage's `ComplexIntervalFieldElement` stores an axis-aligned product of two MPFI
endpoint intervals. Its extension directly needs MPFI, MPFR, GMP, and FLINT and
has 54 undefined arithmetic symbols in those families (33 MPFI, 20 MPFR, one
GMP). Sage.js has no Sage-compatible interval parent API, but it ships
source-owned `mpmath.iv` 1.3.0 with directed endpoint rounding and rectangular
complex boxes. Sage.js execution encloses `1/3`, pi, and fifth-root components
at 10/53/100/256 bits and handles zero-containing division. This is a viable
portable fallback foundation, though the measured 10,000-step 53-bit chain
takes about 10 seconds and Sage parent/coercion/printing semantics remain open.

Bundled FLINT already contains Arb/ACB, but an Arb midpoint-radius ball is not
silently interchangeable with Sage's rectangular complex interval. A reviewed
box conversion and precision contract would be required. MPFI is also a
focused numerical library rather than a forbidden whole CAS, but a new MPFI
runtime route would still need native Windows packaging and a tested fallback.
No Sage, MPFI, PARI, Singular, GAP, or Maxima fallback is introduced here.

[`assessment.json`](assessment.json) partitions the missing work into seven
finite, acyclic packages: real interval/directed rounding, rectangular complex
elements, parent protocol, certified constants, random/formatting behavior,
differential validation, and cross-platform integration. The measured plan is
27--44 implementer-days total with a 20--33 implementer-day critical path. Each
package has an oracle, benchmark ladder, native Windows/fallback policy, and
bounded CPU/RAM/disk/time envelope.
Linux x64, Linux arm64, native Windows x64, and macOS arm64 each have an
explicit build/fallback/resource/validation plan.

## Reproduction

Deterministic local gates:

```sh
python3 docs/sage-compatibility/m2/feasibility/clu-002045/generate_scope.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-002045/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/feasibility/clu-002045/test_feasibility.py
```

Pinned Sage measurements on the provisioned worker:

```sh
python3 docs/sage-compatibility/m2/feasibility/clu-002045/run_measurements.py \
  --sage-prefix /home/user/opt/sage-10.9 \
  --output /home/user/artifacts/clu-002045/measurement.json
python3 docs/sage-compatibility/m2/feasibility/clu-002045/collect_boundary.py \
  --repo-root . --sage-prefix /home/user/opt/sage-10.9 \
  --output /home/user/artifacts/clu-002045/boundary.json
```
