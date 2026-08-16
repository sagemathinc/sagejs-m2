# M2 cluster `clu-005817`: graph generators

Disposition candidate: **`bounded-feasibility`**, pending independent review. This directory does not claim a Sage.js implementation.

## Result

The frozen cluster contains exactly 28 canonical public operations and 28 occurrences across eight `sage.graphs.generators` modules. The generated scope binds every reviewed operation, occurrence, assignment, source authority, workflow row, all 127 historical GAP clues, and all 129 source-local clues (127 GAP and two SciPy).

The pinned Sage 10.9 oracle executes all 28 selected symbols. It covers ordinary graphs, tuple-valued chessboard and CFI results, all three Chang graphs, a seeded blossoming contour, finite geometries, the Africa map, and the 120/600-cell constructors. Every graph records exact vertex/edge hashes, order, size, sorted degree sequence, components, simplicity, and names. Five deterministic ladders cover Aztec diamonds, balanced trees, chessboard moves, bubble-sort graphs, and Ahrens--Szekeres geometries. The full representative oracle used about 323 MiB RSS and 1.1 seconds; the largest ladder case, Ahrens--Szekeres at `q=9`, has 729 vertices and 32,076 edges and took a median 4.58 seconds on the compute VM.

The provider evidence is deliberately qualified. Four source-local GAP clues are owned exactly by selected `AffineOrthogonalPolarGraph`, whose Sage source directly imports and calls `libgap`; the other 123 GAP clues are neighboring same-module evidence, and both SciPy clues belong to unselected `RandomUnitDiskGraph`. The focused ELF run observed 35,328 GAP, 11 PARI, and four Singular initialization calls, then zero covered calls after the selected token. That boundary result does not erase the direct source-level GAP dependency. GAP is retained only as an offline oracle; the implementation plan requires a provider-free finite quadratic-form construction. SciPy, PARI, Singular, Maxima, Sage subprocesses, and whole-CAS fallbacks are also forbidden.

Sage.js already has a capable graph core and finite-field extension arithmetic, but only one selected namespace method (`BullGraph`). It has none of the eight canonical modules, 27 selected constructors are absent, and it lacks the generator package publication, binary-tree contour protocol, Furer gadget, and Africa map data. The current lane claims documentation evidence only, so implementing the complete public surface here would violate its write boundary.

## Closed implementation bound

The finite six-package DAG covers canonical publication, 11 constructive families, ten fixed reference graphs, five algebraic geometries, two data/contour operations, and final integration. It exactly partitions all 28 operations and occurrences. The estimate is 51--84 person-days total and 28--46 person-days on the critical path. Every package provides independent oracles, deterministic size ladders, explicit CPU/RAM/disk/time envelopes, and source-identical ordinary-Python primary/fallback plans for Linux x64, Linux arm64, native Windows x64, and macOS arm64.

No implementation or non-Linux platform receipt exists. WSL, MSYS2, MinGW, network services, and provider fallback are excluded.

## Validation

```sh
python3 docs/sage-compatibility/m2/feasibility/clu-005817/generate_scope.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-005817/audit_prerequisites.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-005817/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/feasibility/clu-005817/test_feasibility.py
pnpm parallel:check
```
