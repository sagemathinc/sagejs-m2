# M2 cluster `clu-003774`: super tableaux

Disposition: **independently reviewed `bounded-feasibility`**, awaiting integration. This is not a
Sage.js implementation receipt.

## Result

The frozen cluster is exactly 15 canonical operations and 15 authoritative
occurrences in `sage.combinat.super_tableau`, bound to the 28,237-byte Sage
10.9 source with SHA-256
`c6753b14b708c81ac9fbedd8204829b136446b9ed78c4a9795405181cf1afddf`.
The selected surface covers semistandard and standard values, their validation
methods and `Element` bindings, all/size/shape parents, and both cardinality
methods.

The focused Sage 10.9 oracle covers primed-entry normalization, empty and
invalid tableaux, every parity-sensitive row/column rule, standard bijection,
parent identity and dispatch, membership, deterministic enumeration, and
fixed-size/fixed-shape cardinality. Independent checks bind fixed-size counts
to the involution recurrence and fixed-shape counts to hook-length values.

This is not a sound leaf implementation. Sage.js has none of the selected
names and lacks the underlying primed-entry alphabet, tableau hierarchy,
partition enumerators, family/disjoint-union enumerated parents, and stable
element/parent protocols. Those foundations define observable construction,
identity, iteration, indexing, containment, and cardinality semantics; copying
only the leaf classes would invent an incompatible object system.

The finite follow-up graph has five closed packages and exactly partitions all
15 selected operations. Its conservative total and critical path are 59--105
person-days. Each package names correctness oracles, resource envelopes,
ordinary-Python requirements, and Linux x64, Linux arm64, native Windows x64,
and macOS arm64 closure.

## Provider, benchmark, and resources

The source has no historical provider clue or whole-CAS import. The frozen
neighbor workflow passed but exercises only one semistandard constructor and
parent protocol. The focused probe records the module delta after Sage startup
and loads no GAP, Maxima, PARI, or Singular module beyond startup. This is
supporting provider-boundary evidence, not an ELF-call claim where the source
contains no native provider boundary.

Benchmarks use two discarded warmups and seven samples at sizes 4, 6, 8, 10,
and 12. Sizes through 10 are materialized only after exact equality between
enumeration length and cardinality; size 12 measures non-materializing
cardinality. Peak process RSS was below 320 MiB. Reproduction is conservatively
bounded at 10 GB free disk, 2 GiB RAM, and four recommended CPUs; the 60-CPU,
253 GB compute VM is convenient rather than required.

## Validate

```sh
python3 docs/sage-compatibility/m2/clusters/clu-003774/generate_scope.py --check
python3 docs/sage-compatibility/m2/clusters/clu-003774/audit_prerequisites.py --check
python3 docs/sage-compatibility/m2/clusters/clu-003774/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/clusters/clu-003774/test_feasibility.py
pnpm parallel:check
```
