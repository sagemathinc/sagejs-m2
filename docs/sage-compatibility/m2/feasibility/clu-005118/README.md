# M2 implementation: PQ trees (`clu-005118`)

This lane implements the complete selected `sage.graphs.pq_trees` surface: 15 public symbols with 15 canonical occurrences. The implementation is ordinary CPython-parseable Python, has no native or whole-CAS dependency, and uses the same source as the dynamic fallback on every platform.

## Result

The selected classes `PQ`, `P`, and `Q` retain leaf objects and mutate their tree structure as constraints are added. P nodes represent arbitrary child permutations; Q nodes represent one order and its reversal. `set_contiguous` performs the P/Q reductions, `cardinality` and `orderings` describe the represented permutation family, and `reorder_sets` adds every ground-set constraint or raises `ValueError("Impossible")` as a constructive rejection.

The frozen M1 evidence contains no static provider clue and no workflow-phase provider call. It does contain 15 calls at 13 PARI/Singular callsites during general Sage process initialization; the scope and assessment retain every row and classify it separately. The Sage.js implementation imports only `itertools` and `typing` plus future annotations. It has no provider, subprocess, FFI, network, OS, or native branch.

Pinned Sage 10.9 supplies the source and differential oracle. All 90 upstream module doctests pass. Normalized fixtures exercise every selected operation without depending on incidental set hash/repr order. An independent brute-force oracle checks all 98 distinct families of up to four nonempty subsets of a three-element ground set: 92 are satisfiable, six are impossible, and Sage plus Sage.js agree with brute force in every case. The focused Sage.js test also checks set identity, equality-based duplicate removal, cardinality versus enumeration, interval constraints, failure behavior, flattening, simplification, and reversal.

Sage documents builtin `set` input, but its pinned implementation hashes leaves internally and raises `TypeError` for longer builtin-set families. Sage.js removes this accidental hash requirement: documented set input works and the original set objects survive successful reordering. Lists are converted to new sets, matching the documented leaf model.

## Performance and resources

The deterministic ladder uses shuffled interval families of sizes 8, 16, 32, 64, and 128, with seven retained samples per cell and an independent contiguity check on every result. The dynamic Sage.js path is slower than pinned Sage, especially at the upper cells; performance was not the motivation for this implementation, and all bounded cells pass. Any future acceleration is optional and must compile this same source transparently while retaining the dynamic fallback and differential oracles.

The integration envelope caps validation at 4 GiB RAM, 4 GiB scratch disk, five MiB of durable receipts, two to six CI compute-hours, and 120 seconds per benchmark cell. The dedicated pilot VM is far larger than these caps. The source is platform-neutral, but native Windows x64, Linux arm64, and macOS arm64 CI remain required integration gates; WSL, MSYS2, and MinGW are not supported substitutes.

## Repository validation

The focused Node suite, evidence suite, isolated and repository strict Pyright checks, compiler suite, architecture check, and documentation freshness check pass. The repository tutorial baseline executes 662 examples: 656 pass and the six existing `tour_rings.rst` examples at lines 77, 78, 81, 82, 84, and 86 fail around the pre-existing self-referential `i = CC(i)` behavior. No tutorial imports or exercises this new module. The task contract retains the strict failure plus the exact allow-failures accounting receipt instead of relabeling the baseline as a pass.

## Reproduction

After `pnpm build`, run:

```bash
node --test test/pq-trees.cjs
python docs/sage-compatibility/m2/feasibility/clu-005118/test_implementation.py
python docs/sage-compatibility/m2/feasibility/clu-005118/generate_scope.py --check
python docs/sage-compatibility/m2/feasibility/clu-005118/generate_assessment.py --check
node docs/sage-compatibility/m2/feasibility/clu-005118/measure_sagejs.cjs /tmp/pq-sagejs.json
```

Run `measure_sage.py` only with the pinned Sage 10.9 Python and exact source recorded in `sage-10.9.json`. Timings and process RSS are observations rather than deterministic gates. The assessment remains an unreviewed accepted-implementation candidate until strict registration, required native-platform CI, and independent exact-tip review complete.
