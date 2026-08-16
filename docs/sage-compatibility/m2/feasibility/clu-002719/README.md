# `clu-002719`: number-field elements and embeddings feasibility

## Result

This lane is a **bounded-feasibility candidate**, not an implementation. The
frozen surface contains eight public operations and eight occurrences spanning
absolute and relative composita, p-adic LLL bounds, and primitive/relative
totally-real field enumeration. All eight operations, all eight occurrences,
and all 65 historical provider clues are bound exactly.

Sage.js has a useful absolute number-field core and a p-adic parent, but it has
none of the five canonical selected modules. Its current runtime lacks relative
number-field towers, `composite_fields`, integer `LLL`, the two p-adic bound
functions, and the four totally-real enumeration/weeding functions. A leaf
port would therefore misrepresent the selected compatibility surface.

## Measured evidence

- One normalized Sage 10.9.post1 case per operation passes. Five fresh Sage
  processes retain one exact semantic hash, peak at 254,556 KiB RSS, and run
  the eight-case corpus in 2.08--3.18 seconds on the compute worker.
- Every selected case crosses the focused PARI symbol frame. The total is
  13,964 calls, ranging from 24 calls for `weed_fields` to 7,668 calls for
  `p_adic_LLL_bound`. No selected call crosses the covered GAP or Singular
  frames. This does not claim absence of Python, GMP, NTL, Arb, or FLINT work.
- Of 65 frozen static clues, 24 PARI clues lie inside selected totally-real
  definitions. The remaining 41 clues—including all seven GAP clues—are
  explicitly retained as module-neighbor evidence, not dynamic callsite proof.
- The executable oracle is SageMath 10.9.post1. Four of five measured source
  files retain the frozen Sage 10.9 file hash; `number_field.py` has a post1
  file hash, so the exact post1 selected definition is separately receipt-bound
  and this lane does not assert byte identity with the frozen file.
- Five fresh Sage.js runs retain one result hash. Absolute quadratic field
  construction works, but all eight selected imports/APIs, relative towers,
  `composite_fields`, and integer `LLL` are absent. Sage and Sage.js timings are
  not comparable because Sage.js has no selected implementation.

## Closed implementation program

Seven packages partition every selected operation, occurrence, and clue exactly
once: relative number-field foundations; provider-free exact number-field
algorithms; composita/embeddings; p-adic LLL reduction; primitive totally-real
enumeration; relative/all totally-real enumeration; and final integration.
The derived forecast is 172--310 person-days total with a 124--222 person-day
critical path.

Acceptance requires ordinary CPython-parseable fallback and receipts on Linux
x64, Linux arm64, native Windows x64, and macOS arm64. Sage, PARI, GAP,
Singular, shell, network, WSL, MSYS2, and MinGW runtime/fallback routes are
forbidden.

## Reproduce

From this worktree on the compute worker:

```bash
python3 docs/sage-compatibility/m2/feasibility/clu-002719/generate_scope.py --check
/opt/cocalc-webdev-python/bin/python \
  docs/sage-compatibility/m2/feasibility/clu-002719/capture_sage.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-002719/generate_assessment.py --check
python3 -m unittest \
  docs/sage-compatibility/m2/feasibility/clu-002719/test_feasibility.py
```

`measure_providers.py`, `run_sage_repetitions.py`, and `run_sagejs_probe.py`
regenerate the machine/resource receipts. Their checked-in inputs and outputs
are byte-bound by the assessment.

## Human review

There is no new Sage.js functionality to try in this lane. A human reviewer can
inspect the eight compact normalized outcomes in `sage-oracle.json`, the
per-operation provider totals in `assessment.json`, and the seven package
contracts. Human comments remain non-blocking unless they invalidate a
fail-closed scope, evidence, or review gate.
