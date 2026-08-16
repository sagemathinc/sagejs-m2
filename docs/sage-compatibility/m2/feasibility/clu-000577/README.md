# M2 feasibility: `clu-000577` Cremona database

This directory closes the frozen 1-operation / 7-occurrence M2 scope as a
bounded-feasibility candidate. It does **not** claim an implementation.

The selected operation is the doctest block for
`MiniCremonaDatabase.data_from_coefficients`, not the separately inventoried
public-symbol operation. All seven selected occurrences are runnable; two are
tagged for the optional full Cremona data package. The original pilot workflow
ran the neighboring `MiniCremonaDatabase` class doctest (`allcurves(11)`) and
therefore did not execute the selected method.

## Result

Pinned Sage 10.9 measurements on `compute-vm` used five fresh processes in each
of two modes:

- standard `elliptic_curves` 0.8.1 mini database: 8,392,704 bytes, 64,687
  curves, 38,042 classes, conductors 11–9999;
- exact optional `database_cremona_ellcurve` 20190911 archive: 232,476,868
  bytes compressed and 613,924,864 bytes installed, 3,064,705 curves,
  2,164,260 classes, conductors 11–499998.

Every run returned conductor 1953, label `1953c1`, rank 1 and torsion order 2
for `[1,-1,1,31,128]`. Tuple and one-shot generator inputs were equivalent.
Every full-data run returned generators for `100467a2`. The selected execution
imported no PARI/cypari2 modules and profiled zero calls through those provider
boundaries. The receipt also exposes provider modules preloaded by Sage's
general bootstrap and proves that the loaded set does not change during the
selected method.

The optional occurrence constructs `EllipticCurve('100467a2')`; it is therefore
owned by the semantic implementation package, not just resource discovery.
That package routes every configured mini/full label through the same database
loader and maps `100467a2` to `[0,0,1,0,-93459427]`. Sage.js's present string
constructor instead consults its hard-coded conductor-37 table, and its focused
tests contain neither the optional label nor this routing contract.

The implementation is tractable but crosses shared resource loading, npm/SEA
packaging and elliptic-curve integration. Sage.js currently exposes only a
hard-coded conductor-37 subset and has no selected method. A one-record patch
would be semantically misleading, so the candidate supplies five finite work
packages, an 8–15 person-day critical path, exact data/license gates, a lookup
benchmark ladder, and Linux x64, Linux arm64, macOS arm64 and native Windows
x64 acceptance plans.

The optional-data policy is fail closed. Auto mode may use standard mini data
when the optional database is absent. A configured database that is corrupt or
does not match its pinned checksum raises a deterministic integrity error. An
explicit full-data request raises a deterministic capability error when absent
and an integrity error when corrupt; it never silently returns mini-data
results and never attempts network recovery.

## Reproduce and validate

Generate and validate repository-derived artifacts:

```bash
python3 generate_scope.py
python3 collect_sagejs_baseline.py
python3 generate_assessment.py
python3 test_feasibility.py
```

`run_sage_probes.py` is the measurement controller. It requires an initialized
Sage 10.9 Python and two `SAGE_SHARE` trees, one containing only
`cremona_mini.db` and one also containing the checksum-pinned 20190911
`cremona.db`. The committed oracle binds the probe script hash, host, database
hashes, fresh-process policy and all raw results.
