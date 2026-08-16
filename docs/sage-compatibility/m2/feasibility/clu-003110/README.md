# M2 feasibility lane: `clu-003110`

This lane binds the frozen 17-operation, 17-occurrence dense integer matrix
cluster before making any implementation claim. The checked scope also binds
all 58 module provider clues: 18 historical PARI/Singular clues and 40 focused
FLINT/fplll/GMP/LinBox/NTL clues, including the two declarations in the `.pxd`
source that are not in the `.pyx` clue frame.

Disposition candidate: **bounded feasibility, awaiting independent review**.

The pinned Sage 10.9 oracle completes all 17 selected operations. The slowest
small semantic case is the integer-valued-polynomial pair at 0.389 seconds;
peak process RSS is about 237 MiB. Exact ELF interposition records 1,049,071
FLINT, 1,447,333 NTL, 163,131 GMP, 206 fplll, 237 PARI, and 56 Singular calls
inside the seven selected-case groups. LinBox is static/template evidence: no
installed Sage extension references a symbol exported by `liblinbox.so`.

Sage.js already has the right FLINT-backed representation and nine method
names, so no second integer-matrix implementation is justified. Eight methods
are absent. Two present methods also have measured semantic gaps:
`inverse_of_unit()` returns a rational matrix, while Sage returns an integer
matrix, and `smith_form(transformation=False)` ignores the option. The exact
module import is absent as well.

[`assessment.json`](assessment.json) preserves that gap and defines seven
closed packages. Their derived total is 27--47 implementer-days; the critical
path is 16--28 implementer-days through core conformance, saturation,
integer-valued polynomials, and acceptance. Every package has certificate,
benchmark/resource, native Windows x64, and forced dynamic-fallback receipts.
PARI, Singular, whole Sage, subprocess CAS, WSL, MSYS2, and MinGW are forbidden
runtime or fallback solutions.

Regenerate or check the scope with:

```sh
python3 docs/sage-compatibility/m2/feasibility/clu-003110/generate_scope.py
python3 docs/sage-compatibility/m2/feasibility/clu-003110/generate_scope.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-003110/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/feasibility/clu-003110/test_feasibility.py
```
