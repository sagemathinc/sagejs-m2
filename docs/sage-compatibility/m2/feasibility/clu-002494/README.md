# M2 `clu-002494` bounded feasibility

This package closes the frozen **Group Maps/actions: Groups / Perm Gps** cluster
as a reviewed bounded-feasibility result. It does not publish a partial
`sage.groups.perm_gps` API.

The exact authority is 15 native-doctest operations, 78 occurrences, and 107
historical GAP clues across six modules. The pilot exactly exercised the
selected cross-parent permutation conversion block, but only one of the 15
selected blocks. The checked-in scope therefore preserves the successful pilot
without treating it as complete surface coverage.

Pinned Sage 10.9 source binds all selected owner definitions. Four contain
direct lexical GAP/object-provider use; all 107 historical clues remain
module-level lexical evidence rather than inferred selected callsites. On the
compute VM, three direct representative runs cover all 15 operation blocks with
stable results. Focused ELF evidence records 6,523 selected GAP crossings after
the exact `perm-002494` trace token round-trips; 11 PARI and four Singular calls
are separately classified as initialization. These are offline replacement
facts only and do not authorize a GAP/libgap Sage.js dependency.

Sage.js has a useful small enumerative `PermutationGroup` core, but all six
canonical modules and all 15 selected owners are absent. Nine prerequisite
families remain missing. The assessment partitions every operation exactly once
across a closed seven-package DAG, requires owned portable algorithms/data or
deterministic capability failures, and includes native Windows x64 alongside
Linux x64/arm64 and macOS arm64.

## Reproduction

From this worktree:

```bash
python3 docs/sage-compatibility/m2/feasibility/clu-002494/generate_scope.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-002494/audit_prerequisites.py --check
python3 docs/sage-compatibility/m2/feasibility/clu-002494/generate_assessment.py --check
python3 -m unittest docs/sage-compatibility/m2/feasibility/clu-002494/test_feasibility.py
```

The Sage oracle/provider capture requires the separate compute VM full prefix,
not the lightweight local `sagelite` environment:

```bash
/home/user/opt/sage-10.9/bin/python capture_sage_10_9.py sage-10.9-oracle.json scope.json
/home/user/opt/sage-10.9/bin/python measure_providers.py \
  --repo-root REPOSITORY --sage-prefix /home/user/opt/sage-10.9 \
  --scope scope.json --temp-root /tmp --output provider-measurement.json
```

`capture_sage_source.py --sage-root SOURCE` requires the exact pinned Sage
source commit `686dc1a8d420c2e0aabadd4f602d9a0aa4690c50`.
