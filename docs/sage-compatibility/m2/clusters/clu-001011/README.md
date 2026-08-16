# `clu-001011`: elliptic-curves boundary feasibility

This directory closes the frozen “Curves And Points: Elliptic Curves” boundary as a bounded-feasibility rejection, not as an implementation. The reviewed authority contains exactly 19 operations and 187 runnable occurrences across 14 Sage elliptic-curve modules.

The current Sage.js curve layer is useful but does not make this a sound leaf: selected operations include integral and `S`-integral point searches, CM invariants, numerical modular symbols, Heegner points, p-adic Weierstrass points, torsion subgroups, isogeny kernels, and periodic/interval intersections. `assessment.json` partitions all 19 IDs exactly once into five finite prerequisite packages and records each package's deliverables, dependency edges, provider/fallback policy, exit criteria, bounded benchmark envelope, and four-platform plan.

`capture_sage_10_9.py` records five representative Sage 10.9.post1 semantic cases and independent invariants. It is deliberately not called a complete 19-operation oracle. `measure_sage_10_9.py` times three representative workloads after Sage initialization. Its first-call value is only the first invocation of that workload in one already initialized process; it excludes process startup, and prior sequential workloads may warm shared caches.

Reviewed static clues are PARI (24 historical references) and eclib (4 focused references). The trace observes no child process during selected workloads, but does not intercept in-process calls. Therefore it establishes neither provider independence nor a portable implementation architecture.
