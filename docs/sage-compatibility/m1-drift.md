# M1 drift contract

M1 pins one immutable Sage 10.9 census snapshot. The artifact contract covers
every machine artifact named by that snapshot, including JSON, JSONL, and
deterministic gzip JSONL shards. It also covers the frozen Sage.js mapper in
its explicitly declared sibling snapshot. Paths outside those declared roots,
unrecognized artifact families, schema changes, extractor/parser hash changes,
missing shards, and receipt mismatches fail closed.

`m1-artifact-contracts.json` defines record schemas, stable fact identities,
set-like fields, artifact receipt facts, count reconciliations, and exact
extractor/parser contracts. `m1-baseline-descriptor.json` separately pins the
complete baseline manifest bytes plus canonical count and authority digests.
Changing a self-consistent copy of the baseline therefore does not move the
comparison target.

Public-symbol gaps have two identities. `gapId` is the unique occurrence key
used for exact joins, while `semanticGapId` is a repeatable stable group key.
The contracted `semantic-gap-groups` rows compare the full stable identity
payload and multiplicity, so repeated observations are preserved instead of
being collapsed or made artificially unique with extraction ordinals.

Finalize the files only after the M1 manifest and acceptance audit are stable:

```sh
node docs/sage-compatibility/finalize-m1-drift.mjs
node docs/sage-compatibility/finalize-m1-drift.mjs --check
```

The command also writes and checks `generated/m1-drift-selfcheck`. A valid
self-check has comparison kind `selfCheck` and no changes. It is evidence that
the baseline, contract, descriptor, and comparator agree; it is not a later
release comparison.

This is a whole-corpus batch check, not an interactive command. The integrated
M1 self-check validates more than four million semantic facts plus every
artifact receipt; a later release comparison must hold two such snapshots.

After the separately seeded acceptance audit passes, bind it without changing
the frozen census manifest:

```sh
node docs/sage-compatibility/finalize-m1-closure.mjs \
  --audit-directory docs/sage-compatibility/generated/m1-audit-sage-10.9/m1-final-002
node docs/sage-compatibility/finalize-m1-closure.mjs \
  --audit-directory docs/sage-compatibility/generated/m1-audit-sage-10.9/m1-final-002 \
  --check
```

`m1-closure.json` pins the frozen manifest, public-symbol gap review,
independent frames, the byte-exact supplied judgments and canonical audit
outputs, the drift contract and self-check, and the honest not-applicable
release comparison. Keeping closure outside the snapshot avoids making the
audit sample seed depend on its own result.

When a later stable Sage snapshot exists, compare it without changing the
baseline descriptor:

```sh
node docs/sage-compatibility/compare-m1.mjs \
  --baseline docs/sage-compatibility/generated/sage-10.9 \
  --candidate /path/to/generated/later-stable \
  --output /path/to/drift-report \
  --baseline-descriptor docs/sage-compatibility/m1-baseline-descriptor.json \
  --contracts docs/sage-compatibility/m1-artifact-contracts.json
```

If an extractor, parser, taxonomy, or artifact schema changes, that is a
tooling comparison and requires separately pinned candidate contracts plus
`--tooling-drift`. It must not be presented as release drift.
