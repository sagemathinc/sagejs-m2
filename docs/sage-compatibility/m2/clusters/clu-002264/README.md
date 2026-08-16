# M2 cluster `clu-002264`: indexed free groups

Disposition: independently reviewed **`bounded-feasibility`**. This is an
accepted feasibility result, not a Sage.js implementation receipt.

## Result

The cluster is exactly 15 canonical public operations and 19 authoritative
occurrences in `sage.groups.indexed_free_group`. The pinned Sage 10.9 oracle
passes finite, empty, and infinite index sets; cached generator families;
rank/order; unique construction; free signed-word reduction, inversion, length,
and expansion; free-abelian constructors, negative powers, and commutation; and
independent identity, inverse, associativity, normal-form, and exponent-vector
invariants.

The mathematics is small and fast. After import, the semantic probe takes about
6.5 ms. On the compute VM, expanding a 100,000-letter word takes about 18.5 ms
median over seven measured repetitions after two warmups. The benchmark process
peaks at 251,444 KiB RSS. There is no reason to add native code or an external
mathematics provider.

The blocker is the shared object model. Sage's 487-line leaf module inherits
its storage and behavior from `IndexedMonoid`, `IndexedFreeMonoidElement`, and
`IndexedFreeAbelianMonoidElement`. It also requires category factories,
indexed-generator parsing and printing, finite/lazy `Family`, `PoorManMap`,
index-set cardinality/coercion, `UniqueRepresentation`, and canonical module
publication. The source-derived audit finds none of the nine canonical
supporting paths and no `sage.groups.indexed_free_group` registration. Adding
15 look-alike names to the existing lightweight `groups.py` would therefore
duplicate shared semantics, fail infinite index/family behavior, and expose the
wrong module/class identity.

The finite package graph has six packages and exactly partitions all selected
operations and occurrences: indexed sets/families, indexed monoid core, indexed
group/category base, nonabelian words, free-abelian vectors, and canonical
integration. Its derived total is 11--22.5 person-days, with a 10--20 person-day
critical path. Each package has a deterministic benchmark ladder,
oracle/invariants, exit criteria, dynamic ordinary-Python fallback, four-target
platform plan including native Windows x64, and bounded CPU/RAM/disk/time
envelope.

## Provider and trace evidence

Both the frozen historical provider frame and the source-local static clue
frame are exactly empty. The initial M2 import trace passes and records no
selected-workflow provider call. A separate focused ELF interposition run of
the full semantic oracle records zero selected GAP, PARI, or Singular calls;
the shared Sage initialization makes 11 PARI and four Singular calls. Maxima is
outside the ELF collector and is recorded as unmeasured, not zero. No whole CAS
is eligible as a runtime, optional dependency, test provider, or fallback.

Key artifacts:

- [`scope.json`](scope.json) binds the reviewed cluster, all operations and
  occurrences, source authority, compressed shards, static frames, workflow,
  initial trace, provider trace, and process events.
- [`sage-10.9-oracle.json`](sage-10.9-oracle.json) and
  [`benchmark-sage-10.9.json`](benchmark-sage-10.9.json) retain the differential,
  invariants, ladder, and resource telemetry.
- [`provider-measurement.json`](provider-measurement.json) is the focused
  profiler-free ELF receipt.
- [`prerequisite-audit.json`](prerequisite-audit.json) records exact upstream
  imports/bases and the current Sage.js path/publication gap.
- [`assessment.source.json`](assessment.source.json) holds the reviewed semantic
  analysis and closed work-package contracts. [`generate_assessment.py`](generate_assessment.py)
  receipt-binds the evidence and generates the exact schema and assessment.
- [`review-receipt.json`](review-receipt.json) binds the independent approval to
  the exact candidate/evidence commits and preserves the Maxima-unmeasured,
  import-only initial trace, and implementation-platform-pending limitations.

Validate locally:

```sh
python3 docs/sage-compatibility/m2/clusters/clu-002264/generate_scope.py --check
python3 docs/sage-compatibility/m2/clusters/clu-002264/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/clusters/clu-002264/test_feasibility.py
pnpm parallel:check
```

Reproducing the oracle requires the 5.41 GB Sage 10.9 environment. The measured
compute checkout is 3.24 GB; the committed evidence contains no large build
artifact. The compute host is an AMD EPYC 7B13 x86-64 VM with 60 real cores,
253,325,811,712 bytes RAM, and 498,244,083,712 bytes free on `/home/user` at the
receipt time.
