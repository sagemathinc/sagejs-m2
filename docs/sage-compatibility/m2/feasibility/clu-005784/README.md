# M2 bounded feasibility: `clu-005784`

This lane concludes **bounded feasibility**, not rejection and not an implementation claim, for the selected “Quadratic Forms: Pari” cluster. The exact canonical scope is one operation (`sage.lfunctions.pari.lfun_quadratic_form`) with four occurrences. Its selected workflow constructs `QuadraticForm(ZZ, 2, [2,3,4])`, wraps the returned descriptor in `LFunction`, and obtains `L(3) = 0.377597233183583` in pinned Sage 10.9.

## What the evidence establishes

The Sage wrapper is only one line after its positivity check, but that line delegates the entire semantic result to `pari.lfunqf(qf.matrix())`. The completed workflow made 66 PARI calls at 14 workflow callsites: the three semantic calls were `lfunqf`, `qfgaussred0`, and `lfun0`; 63 more calls handled PARI precision and `GEN` representation/memory. Eleven initialization calls at ten further PARI callsites initialized the provider. The scope receipt binds every one of the 24 PARI callsite rows and all 41 static clues. The exact selected wrapper boundary was separately forced through a controlled proxy. That proxy is not a line profiler, and the other 40 same-module static clues remain only “unobserved in the completed selected workflow and exact-owner probe”; they are never called unreachable.

Pinned PARI 2.17.3 source identifies the precise historical construction: take the primitive part of the integral Gram matrix, make the matrix and scaled inverse even when needed, derive conductor/dual data, weight, gamma shifts, root number and poles, and use lattice representation numbers as theta coefficients. Pinned Sage measurements independently verify the selected coefficients by complete integer enumeration, invariance under primitive scaling and a unimodular basis change, and the first 128 coefficients of the sum-of-two-squares form by the classical divisor formula. These checks keep PARI/Sage as offline differential oracles rather than circular runtime dependencies.

Current Sage.js has none of the required `QuadraticForm`, `sage.lfunctions.pari`, `lfun_quadratic_form`, or `LFunction` surface, and its selected workflow fails closed. A wrapper-only port would therefore return an inert invented value or hide a forbidden whole-CAS dependency. The compatibility boundary requires an integral quadratic-form contract, certified lattice enumeration, provider-neutral theta L-data, and an arbitrary-precision analytic evaluator with replayable truncation/error certificates.

## Finite replacement plan

The assessment closes the work in five acyclic packages:

1. integral positive-definite quadratic-form representation and normalization;
2. certified provider-free theta coefficient enumeration;
3. dual/conductor/gamma/weight/root/pole L-data;
4. a certified Mellin or approximate-functional-equation evaluator, which owns the one selected operation and all four occurrences;
5. public-surface and cross-platform integration with a provider audit.

The combined planning envelope is 67–117 implementer-days, 15–28 integration-days, five to nine review cycles, and 250–730 compute-hours. Package caps range up to 12 GiB RAM and 20 GiB scratch disk; bounded checked-in receipts total at most about 1.2 GiB across the package maxima. The dedicated pilot VM is ample for Linux development, but it cannot discharge native Windows x64 or the other architecture CI requirements.

The dynamic evidence was collected on Linux x64, but the parallel task and every future package require native Windows x64, Linux x64/arm64, and macOS arm64. Ordinary CPython-parseable code is the normative fallback; any native acceleration is optional, differentially tested, and must pass native Windows CI without WSL, MSYS2, or MinGW. The disposition remains an unpromoted candidate until those integration gates are discharged.

## Reproduction

From the repository root:

```bash
python docs/sage-compatibility/m2/feasibility/clu-005784/generate_scope.py --check
python docs/sage-compatibility/m2/feasibility/clu-005784/generate_assessment.py --check
python docs/sage-compatibility/m2/feasibility/clu-005784/test_feasibility.py
node docs/sage-compatibility/m2/feasibility/clu-005784/measure_sagejs.cjs /tmp/clu-005784-sagejs.json
```

`measure_sage.py` must run with the pinned Sage 10.9 Python and the exact Sage/PARI sources recorded in `measurement.json`. Its timings and host resources are observations, not deterministic gates; the checked-in outputs and independent certificates are the bounded evidence. PARI, CyPari, Sage subprocesses, network oracles, and silent provider fallback are forbidden in the delivered runtime.
