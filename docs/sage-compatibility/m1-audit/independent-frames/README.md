# Independent M1 audit frames

`generate.py` builds the independent side of the M1 quantitative audit at the
pinned Sage commit. It reads Git tree objects, Sphinx runtime evidence, the
native doctest prompt scan, and explicit cluster reviews. It verifies all
nested artifact receipts and target commits before writing anything.

```bash
python3 docs/sage-compatibility/m1-audit/independent-frames/generate.py \
  --sage-source /path/to/sage-at-10.9
python3 docs/sage-compatibility/m1-audit/independent-frames/generate.py \
  --sage-source /path/to/sage-at-10.9 --check
python3 docs/sage-compatibility/m1-audit/independent-frames/test_generate.py
```

Every data artifact is canonical JSON Lines in deterministic gzip shards. The
manifest records both compressed `bytes`/`sha256` and decoded
`uncompressedBytes`/`uncompressedSha256` receipts. Audit adapters should list
each population's shard names in bytewise filename order using `artifacts`.

The directly usable row identities are:

- reference areas: `id` (78 rows);
- documented module/source links: `module`, `documentationPath`, and
  `documentationLine` (2,382 rows);
- source records: `path` (4,180 rows);
- observed public-symbol facts: `publicFactId` (43,857 rows);
- explicit public-symbol gap facts: `publicFactId` (15,940 rows);
- stable public-symbol gap subject groups: `semanticGapId` (15,548 rows,
  with multiplicities summing to 15,940 snapshot gap occurrences);
- namespace exports: `module` and `name` (5,002 rows);
- normalized public-surface facts: `publicFactId` (64,799 rows: 43,857
  runtime occurrences, 15,940 typed gaps, and 5,002 namespace exports);
- native examples reconciled to the prompt scan: `id` (448,828 rows);
- independent prompt-location union: `path`, `line`, and `language` (455,291
  rows, including 6,463 typed non-example prompt differences);
- package directories: `name` (437 rows);
- normalized occurrence-to-reviewed-assignment facts: `accountingId` (508,625
  rows: 488,619
  assigned and 20,006 reviewed unresolved).

The public frame does **not** claim complete pinned-source public-symbol
authority. Its gap shard makes the exact incompleteness visible: 12,242
runtime provenance gaps, 3,397 lexical candidates absent from the recorded
runtime object frame, 8 non-module registration-only facts, 29 worker crashes,
and 264 attributable autodoc import attempts. Those rows are
independently derived; their reviewed overlay leaves all 15,940 explicitly
unresolved and promotes none to public-symbol or pinned-source authority.
The review overlay is joined by the unique snapshot `gapId` only to obtain its
disposition. The repeatable `semanticGapId` is independently derived from a
versioned subject-only identity, excludes extraction ordinals and runtime
paths, and groups 15,940 observations into 15,548 stable subjects.

The assignment rows use the same normalized base schema as the generated
reviewed capability accounting. They additionally contain independent risk
metadata for cluster operation-size class, portfolio,
reference-area crossing, source kind, SCC membership, and schedule layer so
the final audit can force the predeclared risk strata rather than sampling only
the assigned majority.

The 5,002 namespace-export facts are deliberately excluded from the capability
cluster universe because they are alias/provenance facts rather than additional
operations. They remain fully present in the public-surface union and export
population.
