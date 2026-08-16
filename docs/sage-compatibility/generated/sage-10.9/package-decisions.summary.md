# Sage 10.9 package decision seed

This deterministic M1 layer assigns all **437** Sage package manifests exactly once. It separates factual evidence from reviewed policy, conservative proposals, and typed unresolved work. It does not accept generated guesses as resolved decisions.

The hard policy is enforced structurally for four provider families: PARI, Singular, GAP, and Maxima. Five whole-system package records are rejected because both GAP and GAP3 represent the forbidden GAP family. All **24** packages whose current dependency graph reaches one of the four families are blocked unless a future reviewed record cites evidence that the forbidden path was removed. In particular, eclib is routed to an explicit fork/removal investigation, not accepted in its current PARI-dependent form.

## Priority coverage

| Priority | Packages |
| --- | ---: |
| `P0-forbidden-path` | 24 |
| `P1-mathematics` | 146 |
| `P2-support` | 267 |

The P0 set is the exact 24-package forbidden-path census. The P1 set contains the remaining math-marked packages; together P0 and P1 cover all 163 math-marked records, with overlap assigned to P0.

## Proposed routes

| Route | Packages |
| --- | ---: |
| `evaluate-data-import` | 23 |
| `evaluate-external-interoperability` | 2 |
| `evaluate-focused-library-or-port` | 111 |
| `exclude-sage-build-runtime` | 264 |
| `fork-remove-forbidden-dependency` | 1 |
| `offline-oracle-and-source-study-only` | 5 |
| `replace-forbidden-dependent-package` | 23 |
| `use-focused-library` | 8 |

## Review state

| Overall state | Packages |
| --- | ---: |
| `partially-reviewed` | 34 |
| `unresolved` | 403 |

Every package still has at least one typed unresolved field. This is intentional: package prose and build metadata do not prove Sage.js semantics, license/redistribution clearance, native Windows support, a browser/Wasm fallback, or a final provider choice. License strings in SPKG documents and provider policy are retained as evidence only; this seed contains zero structured redistribution clearances and never turns free text into a reviewed license decision.

| Unresolved reason | Items |
| --- | ---: |
| `feature-tags-need-review` | 122 |
| `feature-tags-outside-math-priority` | 274 |
| `feature-tags-unclassified` | 41 |
| `forbidden-dependency-removal-not-evidenced` | 24 |
| `functional-role-needs-review` | 410 |
| `license-clearance-not-provided` | 437 |
| `license-compound-or-custom-expression` | 168 |
| `license-redistribution-needs-review` | 437 |
| `license-spdx-unknown` | 225 |
| `platform-browser-wasm-unknown` | 403 |
| `platform-native-windows-unknown` | 403 |
| `route-needs-review` | 410 |
| `taxonomy-needs-review` | 342 |
| `taxonomy-unclassified` | 95 |

The full record schema is in `package-decisions.schema.json`; the exact counts, input hashes, output hash, and acceptance invariants are in `package-decisions.summary.json`.
