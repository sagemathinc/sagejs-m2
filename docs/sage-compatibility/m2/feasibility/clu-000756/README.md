# Benchmark capability `clu-000756`

This directory closes the exact frozen 28-operation/82-occurrence
`sage.tests.benchmark` cluster as bounded feasibility. It does not publish a
partial benchmark module or pretend that unrelated Sage.js modules named
`magma` and `maple` are Sage's external-CAS interfaces.

The frozen scope and pinned Sage source bind every selected definition and all
ten historical provider clues. Five fresh Sage 10.9 processes consistently hit
the current Maxima-library import limitation, while the earlier import-only
workflow succeeded and its native trace saw PARI and Singular initialization.
That trace is explicitly qualified: it is not selected-method coverage.

Five fresh Sage.js processes find none of the 28 selected names or nine
provider modules. Five mathematical prerequisites already work (integer,
polynomial, finite-field, and elliptic-curve operations); CPU/wall timers,
alarms, and the benchmark/provider surfaces remain absent. The generated
assessment partitions all operations into a closed seven-package DAG estimated
at 62–110 person-days. It requires deterministic unavailable-capability results
for absent optional providers on Linux x64/arm64, Windows x64, and macOS arm64.
The four optional external providers include three proprietary systems (Magma,
Maple, and Mathematica) and the open-source Macaulay2 system.

Run `python3 test_feasibility.py` to check the exact authorities, generated
assessment, package partition, estimates, and fail-closed gates.
