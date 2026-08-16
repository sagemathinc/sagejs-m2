# Conway polynomial M2 result

Cluster `clu-000073` is a finite implementation candidate, not an unbounded
external-provider dependency. The lane packages the complete preferred-source
table from `conway-polynomials` 0.10 (47,090 records, 1,328,858 bytes), its
GPL-3.0-or-later notices, and Sage's GPL-2.0-or-later adapter semantics.

The implementation is ordinary CPython-parseable Python. It reads the raw table
once, has no native, XZ, network, process, or CAS dependency, and raises a
deterministic capability error when a browser or SEA runtime has no host
filesystem. Linux, macOS, and native Windows use the same source and parser.

Evidence is independently reproducible:

- `generate_scope.py --check` binds all 15 operations and 42 occurrences.
- `capture_provenance.py --check` verifies the upstream Git tag, source blob,
  PyPI artifacts, installed payload, and both license files.
- `measure_sage.py --check` captures Sage 10.9 behavior and timing dispersion.
- `verify_invariants.py --check` parses the table independently and verifies
  primality, coefficient bounds, irreducibility, primitivity, and Conway
  compatibility on a deterministic representative ladder.
- `test/conway-polynomials.cjs` compares the implemented API and errors with the
  Sage fixture and tests the no-filesystem fallback.
- `bench/conway-polynomials.cjs --check` measures 11 cold loads and repeated
  warm lookup/full-scan ladders with stable output hashes.

The committed benchmark and implementation receipt record exact host, resource,
effort, platform, review, and remaining-integration gates. The closed
`review-receipt.json` records independent `APPROVE` of exact tip `f2c7d626`, so
the result is independently reviewed but not accepted: shared package ownership
and native Windows x64, Linux arm64, and macOS arm64 CI receipts remain pending.
