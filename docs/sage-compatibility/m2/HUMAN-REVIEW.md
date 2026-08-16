# M2 non-blocking human review

Human review is encouraged because exploratory use can expose usability,
performance, and semantic issues that deterministic oracles miss. Nothing in
this file blocks cluster implementation, independent machine review, platform
validation, or the rest of M2. Agents triage new notes alongside the main work
and preserve confirmed findings in the relevant cluster evidence.

Edit this file in the backed-up CoCalc project, not only on `compute-vm`:

`/home/user/sagejs-worktrees/sage-compatibility-m2-pilot/docs/sage-compatibility/m2/HUMAN-REVIEW.md`

## How to review

1. Run `ssh compute-vm` from the CoCalc project.
2. Use the checkout shown below and start `./bin/sagejs`.
3. Try normal mathematical work, including mistakes, unusual inputs, repeated
   calls, and workloads large enough to notice latency.
4. Add a note under **Human notes** using the template. Exact commands and
   complete error text are especially useful.
5. Do not fix the implementation in the review checkout. The M2 coordinator
   will reproduce and route the finding to the owning lane.

## Accepted implementations

These have completed semantic review and the required platform acceptance.
Use `/home/user/sagejs-m2-integration` on `compute-vm`.

| Cluster | Functionality | Quick probe |
| --- | --- | --- |
| `clu-003998` | Feature, PythonModule, InterfaceFeature, JoinFeature, and named interface features | `from sage.features.interfaces import InterfaceFeature, Regina; InterfaceFeature('json', 'json').is_present(); Regina().is_present()` |
| `clu-001307` | Plot helpers FastCallablePlotWrapper, get_matplotlib_linestyle, setup_for_eval_on_grid, and unify_arguments | `get_matplotlib_linestyle('--', 'long'); x=var('x'); setup_for_eval_on_grid(sin(x), [(x,-1,1)], plot_points=9)` |
| `clu-000073` | Complete Conway polynomial database, Sage mapping API, provenance, pickle behavior, and deterministic no-filesystem capability error | `from sage.databases.conway import ConwayPolynomials; c=ConwayPolynomials(); len(c); c.polynomial(3, 21)` |
| `clu-005118` | Provider-free PQ trees, P/PQ/Q nodes, reductions, ordering, and `reorder_sets` | `from sage.graphs.pq_trees import reorder_sets; reorder_sets([{1,2},{2,3}])` |
| `clu-004868` | Puiseux series rings and elements with rational exponents, precision, ring changes, and provider-free dynamic fallback | `P=PuiseuxSeriesRing(QQ,'x'); x=P.gen(); (1+x^(1/2))^2` |

## Implemented candidates still awaiting a gate

These are useful for exploratory review, but their status is not final
`accepted-implementation`.

| Cluster | Current status | Checkout | Quick probe |
| --- | --- | --- | --- |
| `clu-000876` | Arrow implementation present; acceptance blocked by documented renderer differences | `/home/user/sagejs-m2-integration` | `arrow((0,0),(1,2), head=1, arrowsize=4, arrowshorten=2).show()` |
| `clu-000734` | Bounded partial power-series implementation; unsupported cases remain explicit | `/home/user/sagejs-m2-integration` | `R=PowerSeriesRing(QQ,'t'); t=R.gen(); f=2*t+3*t^2+O(t^5); f.reverse()` |

Paths and statuses are updated when a candidate is integrated or superseded.
Before reviewing a branch checkout, `git status --short --branch` should be
clean. Do not pull while another validation process is using that checkout.

## Human notes

### HR-0001 — Conway first-construction latency

- Reporter: user
- Date: 2026-08-16
- Cluster: `clu-000073`
- Status: confirmed, non-blocking follow-up
- Observation: in an interactive Sage.js session, the first
  `ConwayPolynomials()` construction took 8,046.572 ms wall time; Sage 10.9 took
  128 ms in a separate interactive spot check, about 62.9 times faster.
- Existing machine evidence: M2 already records 11-sample cold medians of
  7,100.835 ms (50.061 ms MAD) for Sage.js and 192.601 ms (1.305 ms MAD) for
  Sage 10.9. It also records a 341.717 ms full scan after loading. Those two
  automated timers include different surrounding work, so M2 must not derive a
  speed ratio from them. They nevertheless corroborate a substantial cold-path
  latency concern. The raw cost was captured, but this concern was not prominent
  enough in the human-readable result.
- Action: preserve this as an explicit performance gap in the Conway receipt;
  do not block semantic review or unrelated M2 work. Profile and optimize first
  construction in a follow-up without weakening data provenance or fallback
  correctness.

### Note template

Copy this section for a new observation:

~~~~markdown
### HR-NNNN — Short title

- Reporter:
- Date:
- Cluster or functionality:
- Checkout and Git commit:
- Status: new
- Commands:
  ```python
  # exact commands
  ```
- Expected or Sage 10.9 result:
- Sage.js result, timing, or error:
- Why it seems surprising:
- Optional files, screenshots, or logs:
~~~~

Agents may append a reproduction result and routing decision, but should retain
the reporter's original observation verbatim.
