# M1 static historical-backend attribution

This census records conservative lexical evidence for historical Sage calls and
imports involving PARI, Singular, GAP/libgap, and Maxima. It also records a
small set of focused-library namespaces whose ownership is unambiguous. It is
not a dynamic or transitive call graph.

The four complete CAS runtimes are evidence sources only. Every replacement
work item leaves the runtime implementation selection unresolved, requires a
Sage.js-owned representation and algorithm boundary, and explicitly prohibits
all four historical providers as runtime routes. Candidate seam descriptions
are low-confidence module-name heuristics marked `unreviewed-heuristic-do-not-schedule`;
they are navigation aids, not reviewed algorithm classifications. `providers.json`
is checked before generation and generation fails closed if that policy changes.

Source is read from Git tree/blob objects at the frozen Sage 10.9 commit, so a
working-tree checkout is neither trusted nor required. The Sphinx input and its
compressed and uncompressed artifact hashes are verified before source-scope
ownership is attached. Comments and strings are masked before matching.

Regenerate and test with:

```sh
python3 docs/sage-compatibility/backend-attribution/test_extract.py
python3 docs/sage-compatibility/backend-attribution/extract.py \
  --sage-repository /home/user/sage-upstream-10.9-survey
```

By default the generated evidence is written into the frozen snapshot at
`docs/sage-compatibility/generated/sage-10.9/backend-attribution`. Use
`--output PATH` only for an isolated reproducibility check.

The `backend-files` artifact retains the exact literal-reference lower-bound
frame independently from filtered clues. That frame must remain 313 PARI/GP,
160 Singular, 194 GAP, and 21 Maxima files under the frozen `.py`/`.pyx`/`.pxd`
rules. References found only in comments or strings can therefore remain in the
frame without becoming call/import clues.
