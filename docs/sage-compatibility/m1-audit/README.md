# M1 acceptance-audit tooling

`audit-m1.mjs` separates deterministic sample planning from an immutable
acceptance round. It does not infer that an unreviewed or preliminary artifact
is acceptable.

The tool verifies the exact bytes and SHA-256 digest of every artifact declared
by the input manifest before extracting any population. Population and frame
adapters are declarative and versioned in an adapter descriptor. Statistical
records use the seed and rank expressions in `../audit-plan.json`. Risk
supplements are labeled and excluded from confidence estimates.

Create a pre-audit/sample plan with an explicit timestamp:

```sh
node docs/sage-compatibility/m1-audit/audit-m1.mjs plan \
  --plan docs/sage-compatibility/audit-plan.json \
  --adapters docs/sage-compatibility/m1-audit/m1-current.adapters.json \
  --snapshot docs/sage-compatibility/generated/sage-10.9 \
  --output /tmp/m1-preaudit-round \
  --round-id m1-preaudit-round \
  --created-at 2026-08-16T00:00:00.000Z
```

`--created-at` is data rather than ambient clock state, so identical arguments
and inputs produce byte-identical outputs. The tool refuses to write into a
nonempty output directory.

An independent reviewer fills a separate JSONL judgment file. Each row has:

```json
{
  "schemaVersion": 1,
  "roundId": "m1-round-001",
  "sampleId": "<copied from audit-sample.jsonl>",
  "outcome": "correct",
  "severity": null,
  "reasonCode": null,
  "reviewer": "reviewer identity",
  "reviewedAt": "2026-08-16T00:00:00.000Z"
}
```

`defect` requires a `minor`, `material`, or `critical` severity. An exact-frame
difference must be either `defect` or `explained`; an explanation requires a
predeclared, reviewable `reasonCode`. Ordinary sample records cannot be
explained away.

Finalize into a new directory, never the planning directory:

```sh
node docs/sage-compatibility/m1-audit/audit-m1.mjs finalize \
  --plan docs/sage-compatibility/audit-plan.json \
  --adapters docs/sage-compatibility/m1-audit/m1-current.adapters.json \
  --snapshot docs/sage-compatibility/generated/sage-10.9 \
  --judgments /path/to/independent-judgments.jsonl \
  --output /path/to/new-immutable-round \
  --round-id m1-round-001 \
  --created-at 2026-08-16T00:00:00.000Z
```

Exit status is zero only for a passing acceptance round, one for a failed
round, and two for an incomplete round. Any observed defect remains a
root-cause-repair failure even if its computed statistical bound would be below
a numerical threshold. Critical defects fail the round directly. Exact
one-sided Clopper–Pearson bounds use the Bonferroni alpha recorded in the audit
plan.

The checked-in `generated/preaudit-m1-partial-003` receipt is intentionally
labeled `pre-audit/sample-plan`, has `acceptanceClaim: false`, contains no
judgments, and lists every missing or preliminary authority as a blocker. The
current adapter should be replaced or advanced declaratively as authoritative
native-doctest, Sphinx, reviewed-symbol, and assignment artifacts enter the
root versioned manifest.

Run the synthetic tests with:

```sh
node docs/sage-compatibility/m1-audit/test-audit-m1.mjs
```

They cover deterministic selection, zero and nonzero exact bounds, missing
judgments, byte tampering, duplicate identities, false omissions caught by
exact-frame reconciliation, risk-supplement separation, and immutable round
directories.
