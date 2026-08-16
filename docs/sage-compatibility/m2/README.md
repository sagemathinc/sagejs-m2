# M2 calibrated pilot

Status: execution started, 2026-08-16

M2 turns the accepted Sage 10.9 M1 planning authority into measured
implementation evidence. The six-week pilot selects 30--50 diverse reviewed
clusters and gives each one either:

- an accepted Sage-compatible implementation with adversarial, differential,
  benchmark, and platform receipts; or
- a bounded feasibility result that identifies and measures the blocker
  without silently expanding the pilot into an open-ended long-pole project.

The pilot also instruments representative Sage workflows. PARI, Singular,
GAP, and Maxima are offline oracles only: every observed call becomes a typed
algorithm, data, representation, or certificate replacement record. None may
become a Sage.js runtime, fallback, optional provider, distribution
dependency, or required test dependency.

## Durable compute worker

The dedicated `compute-vm` is replaceable spot compute. Its persistent
filesystem is mounted at `/home/user`; the root filesystem is deliberately
small. Repositories, worktrees, native caches, temporary files, oracle
environments, traces, and receipts therefore live below `/home/user`.

Run [`bootstrap-compute-vm.sh`](bootstrap-compute-vm.sh) on a fresh instance.
The script installs only the system compiler prerequisites on `/`, installs
the pinned Node and pnpm toolchain under `/home/user`, and creates the pinned
Sage 10.9 offline-oracle environment from the exact package URLs and hashes in
[`sage-10.9-linux-64.explicit`](sage-10.9-linux-64.explicit). GitHub
credentials are provisioned separately and are never stored in this
directory.

The persistent disk is not backed up. Every coherent source or evidence
change is committed and pushed to `agent/sage-compatibility-m2-pilot` or a
narrow child project branch. Large reproducible build caches may be discarded;
accepted receipts and non-reproducible observations must also be copied into
the backed-up project or Git history.
