# clu-002178 calculus Riemann feasibility

Disposition: **bounded-feasibility candidate** for all 15 frozen public
operations and 15 occurrences in `sage.calculus.riemann`. This is not an
implementation receipt.

Sage 10.9 implements the selected surface as a 59,262-byte Cython/Numpy module.
It combines dense complex linear solves, multidimensional array semantics,
Szegő-kernel Riemann/Ahlfors maps, numerical quadrature, splines, and Sage
graphics objects. Sage.js has no canonical `sage.calculus.riemann` boundary and
lacks the compatible quadrature, spline, dense-array, and selected plotting
contracts. A partial helper-only port would not satisfy the frozen class and
method surface, so implementation is rejected until the five finite packages
in `assessment.json` are assigned together.

The pinned compute-VM oracle exercises all 15 signatures and every selected
operation on a deterministic unit-circle map. Independent checks cover mapping
identity, forward/inverse round trips, derivative shapes, RGB range, and theta
monotonicity. The four-step `N=8,16,32,64` benchmark uses five repetitions per
size and records process RSS. It demonstrates bounded representative cost, not
worst-case behavior or multiply connected accuracy.

The focused provider observation saw no provider child process. It does not
instrument in-process calls and makes no provider-independence claim. Future
implementation requires native Windows x64, Linux x64/arm64, and macOS arm64
receipts using the mandatory ordinary-Python fallback.

Validate with:

```sh
python3 docs/sage-compatibility/m2/clusters/clu-002178/generate_scope.py --check
python3 docs/sage-compatibility/m2/clusters/clu-002178/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/clusters/clu-002178/test_feasibility.py
pnpm parallel:check
```
