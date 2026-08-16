# M2 calibrated pilot

Status: pilot closure established, 2026-08-16

M2 turns the accepted Sage 10.9 M1 planning authority into measured
implementation evidence. The six-week pilot selects 30--50 diverse reviewed
clusters and gives each one either:

- an accepted Sage-compatible implementation with adversarial, differential,
  benchmark, and platform receipts; or
- a bounded feasibility result that identifies and measures the blocker
  without silently expanding the pilot into an open-ended long-pole project.

Exploratory feedback is tracked separately in the
[`HUMAN-REVIEW.md`](HUMAN-REVIEW.md) ledger. It lists usable implementations
and candidate checkouts on `compute-vm`, gives short probes, and accepts human
notes without blocking machine review, platform validation, or unrelated M2
work.

The generated [`pilot-progress.json`](generated/pilot-progress.json) is the
machine-readable 50-cluster closure index. It receipt-binds the current cluster
artifacts and establishes closure only when every selected cluster has an
explicit final disposition. The closed pilot records 50 of 50 dispositions:
five accepted implementations and 45 independently reviewed bounded-feasibility
results, with no pending, evidence-only, or missing cluster.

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

## Frozen pilot frame and first dynamic trace

[`pilot-selection.json`](pilot-selection.json) freezes 50 reviewed M1
clusters spanning all 23 capability portfolios. The derived workflow frame in
[`generated/workflows/`](generated/workflows/) contains 50 representative
Sage sessions and 1,540 source-level historical-provider clues. Generation is
receipt-bound and deterministic:

```sh
node docs/sage-compatibility/m2/generate-pilot-selection.mjs --check
python3 docs/sage-compatibility/m2/generate-pilot-workflows.py --check
```

The first Linux x86-64 oracle trace is preserved in
[`generated/traces/`](generated/traces/). Each workflow ran in a separate
Sage process on the dedicated AMD EPYC worker, with at most eight concurrent
workers, a 60-second Python-level statement alarm, and a hard 180-second OS
process boundary. This isolation is deliberate: Python cannot raise an alarm
until a long-running C/Cython call returns.

The trace accounts for all 50 workflows: 46 completed and four retained an
explicit hard timeout (symbolic calculus, two manifold workflows, and a
fields/valuations workflow). The completed workflows contain 185 passing and
six expected-exception statements. Exact raw output hashes match 172
statements; 13 hashes differ and remain comparison work because raw `repr`
capture does not implement Sage doctest's output normalization. No workflow
has been declared Sage.js-compatible from this oracle-only result.

At the native provider boundary, workflow execution observed 206,338 GAP,
990 PARI, and 34 Singular calls, separately from 690 provider calls during
Sage initialization. It also retained 62,216 Python boundary calls and 309
workflow-linked `execve` events. Maxima was not executed by this workflow
frame. These are replacement facts, not permission to depend on the four
forbidden whole CAS providers.

The interposer only wraps provider symbols referenced by the pinned Sage
extension objects. It records aggregated symbol/caller-offset counts and
preserves general-purpose and vector arguments before tail-jumping to the
exact provider library. The runner retains a normalized raw trace, the exact
1,287-symbol frame, the generated interposer receipt, and compressed and
uncompressed hashes for every artifact. Validate the checked-in receipt with:

```sh
python3 docs/sage-compatibility/m2/validate-pilot-traces.py
```

This is the first M2 measurement layer, not pilot closure. The next authority
layer resolves every one of the 1,540 static clues against this trace and
turns each selected cluster into an implementation or bounded-feasibility
work package.

That first join is preserved in
[`generated/assessments/`](generated/assessments/). It resolves 833 clues to
an observed provider boundary in the same source module, records 253 as
unobserved in a completed direct-module workflow, and leaves 454 explicitly
unresolved because the related workflow timed out or the clue came from a
reviewed neighboring module that the representative workflow did not execute.
The stripped Sage binaries provide function names but no authoritative debug
line information, so all 1,540 records explicitly reject an exact static-line
observation claim.

The initial cluster queue contained 33 implementation candidates, 13
provider-replacement analysis candidates, and four bounded-feasibility
candidates. Those queue labels were measured next-step recommendations; the
final reviewed dispositions are recorded in the closure index above. Reproduce
and byte-check the original ELF callsite join on the compute worker with:

```sh
python3 docs/sage-compatibility/m2/generate-pilot-assessments.py \
  --sage-prefix /home/user/opt/sage-10.9 \
  --output-directory docs/sage-compatibility/m2/generated/assessments \
  --check
```

## First integrated bounded-feasibility candidate

Cluster `clu-000075`, the 20-operation symbolic-calculus surface, now has a
reviewed [`bounded-feasibility`](feasibility/clu-000075/README.md) candidate.
The original timeout was an instrumentation result rather than evidence that
the Sage workflow itself was slow: the exact 30-statement workflow completed
30/30 statements in 8.224 seconds without the legacy profiler, while that
profiler recorded no completed statement before a 30.134-second cap.

The result does not claim symbolic-calculus compatibility. It accounts for all
20 selected operations and all nine Maxima clues, confirms that the exercised
Maxima path is an in-process Sage oracle boundary rather than permission for a
Sage.js dependency, and partitions the missing Sage.js surface into eight
finite provider-free work packages. The assessment binds deterministic Linux
measurements, independent-oracle plans, native-Windows policies, resource
envelopes, and exact occurrence assignments. Its focused generator and nine
fail-closed tests pass; inherited stale-reference and `tour_rings` failures are
retained in the task handoff rather than attributed to this evidence-only
lane.

The shared integration overlay now records this result as a final bounded-
feasibility disposition and binds it with the other 49 clusters in the
pilot-wide closure checks.

Cluster `clu-001909`, the Singular interface surface, now has a second
independently reviewed [`bounded-feasibility`](feasibility/clu-001909/README.md)
candidate. It accounts for all 25 operations, 218 occurrences, and 298 static
Singular clues. The pinned Sage oracle passed 481 deterministic doctest and
invariant checks, while binary inspection showed that all four relevant Sage
extensions directly require `libSingular`. Their direct `DT_NEEDED` set is 11
libraries / 59,838,152 bytes; the separately labelled transitive `ldd` closure
is 20 libraries / 136,775,008 bytes.

No Singular runtime or fallback is introduced into Sage.js. The candidate
keeps the whole compatibility gap open and partitions it into four finite,
provider-free packages covering options, rings, polynomials, and resource
semantics. As with the symbolic candidate, integration does not make this a
final disposition until the pilot-wide overlay and closure review accept it.

The two selected manifold clusters, `clu-001090` and `clu-003290`, also have
independently reviewed bounded-feasibility candidates. Together they account
for exactly 45 operations and 45 occurrences with no overlap. Direct Sage
runs completed the representative workflows in roughly 0.3 seconds, whereas
the original profiler completed no statement before its cap; a prefiltered
profiler completed in roughly 3 seconds while retaining every selected call.
The timeout was therefore instrumentation-induced, not a slow manifold
calculation.

The remaining compatibility gap is the absent Sage.js manifold representation
stack. Fourteen closed, acyclic work packages preserve that gap with explicit
oracles, benchmark ladders, native-platform/fallback requirements, and bounded
effort and resource envelopes. Neither candidate is promoted to a final pilot
disposition by this integration step.

Cluster `clu-005784`, the quadratic-form PARI L-function boundary, has a
fourth independently reviewed
[`bounded-feasibility`](feasibility/clu-005784/README.md) candidate. Its one
selected operation and four occurrences currently delegate through Sage to
PARI's `lfunqf`: the completed workflow recorded 66 PARI calls at 14 semantic
and support callsites, separately from 11 initialization calls. The evidence
binds all 41 static clues and all 24 callsite rows, and independently checks
theta coefficients through complete lattice enumeration, primitive scaling,
unimodular basis invariance, and the sum-of-two-squares divisor formula.

Sage.js has no compatible quadratic-form or analytic L-function representation
at this boundary, so the candidate preserves the gap instead of introducing a
PARI runtime. Five closed provider-free packages cover integral quadratic
forms, certified theta enumeration, L-data, certified evaluation, and public
cross-platform integration. The candidate remains unpromoted until the
pilot-wide overlay accepts it.

## First implementation lane

Implementation has started with plotting cluster `clu-000876`, the 15-operation
`sage.plot.arrow` surface. Sage.js now has separate `Arrow` and `CurveArrow`
primitives, Sage-compatible construction, representation, bounds and option
translation, 2D/3D dispatch, and a Plotly rendering adapter for straight and
Bézier arrows. The checked-in Sage 10.9 oracle fixture records exact semantic
facts for all 15 selected operation families, and the focused graphics test
checks those facts together with adversarial head, endpoint, hue, legend,
show-option, and 3D cases.

This cluster is not yet an accepted M2 implementation. Plotly does not provide
matplotlib's exact pixel-space `FancyArrowPatch` contract: `arrowshorten`
currently offsets arrowhead markers but cannot shorten the whole scatter shaft,
and per-item `legend_color` is retained as semantic metadata rather than drawn
as a distinct legend-label color. Those renderer-boundary differences are
explicit review items. Linux x64 and native Windows x64 validation now pass.

The two benchmark receipts under
[`generated/implementations/clu-000876/`](generated/implementations/clu-000876/)
preserve a shared construction-size ladder on the dedicated AMD EPYC worker.
They deliberately support no Sage-versus-Sage.js speed ratio: Sage.js measures
a warm kernel `session.evaluate` round trip, whereas the Sage oracle measures
in-process construction.

The deterministic
[`receipt.json`](generated/implementations/clu-000876/receipt.json) binds the
exact 15-operation/65-occurrence cluster frame, implementation commit, Sage
oracle, source and focused test bytes, browser figures, and both non-comparable
benchmark observations. It deliberately remains
`implementation-partial-validation-pending`: the three renderer gaps above are
open. The exact GitHub Actions receipt now binds successful Linux x64 and
native Windows x64 jobs, including current-source build, strict baselib,
focused Arrow integration, and figure-frame reproduction. Platform success
does not waive the renderer gaps, so the receipt still cannot be interpreted
as an accepted implementation or as a changed final disposition. Reproduce
and validate it with:

```sh
python3 docs/sage-compatibility/m2/generate-implementation-receipt.py --check
python3 -m unittest docs/sage-compatibility/m2/test_implementation_receipts.py
```

Cluster `clu-000734`, the 15-operation power-series polynomial surface, is
also integrated as a reviewed partial implementation with a bounded-feasibility
candidate for the remaining semantics. The implemented exact-coefficient path
adds canonical zero valuation, polynomial/list/dict/truncation views, strict
integer antiderivatives, Newton reversion, and Padé reconstruction by reusing
the existing series, polynomial, and matrix solvers. Its focused tests cover
all 136 selected occurrences; an exhaustive 243-case rational Padé cube checks
183 produced answers against Sage and an independent algebraic invariant.

This is not a final accepted implementation. Sixty degenerate Padé systems,
symbolic big-O conversion, unsafe mutation, nested coefficient rings, and the
remaining native-platform matrix are assigned to five closed follow-up
packages. The measured arithmetic package is `630,494 / 635,000` bytes after
integration, and warm reversion medians for sizes 40/50/60 remain below the
250 ms regression envelope. The candidate can become a final M2 disposition
only through the pilot-wide overlay and review.
