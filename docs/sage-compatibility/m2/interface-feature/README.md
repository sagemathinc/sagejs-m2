# M2 InterfaceFeature implementation evidence

This lane implements all 15 selected operations and binds all 43 source
occurrences in cluster `clu-003998`. The scope includes `Feature`,
`FeatureTestResult`, `FeatureNotPresentError`, `PythonModule`, `JoinFeature`,
`InterfaceFeature`, the nine named interface factories, and `all_features()`.

## Oracle and independent checks

`capture-oracle.py` records deterministic behavior from Sage 10.9 source
commit `686dc1a8d420c2e0aabadd4f602d9a0aa4690c50`. The checked fixture records both
upstream source hashes and the complete M2 operation/occurrence inventory.
It covers constructor normalization, unique identities, presence caching,
hide/unhide masking, diagnostic ownership, functional and broken synthetic
interfaces, exception arguments, Regina's joined modules, and the canonical
factory order. The focused test also resolves the selected operation IDs from
the checked canonical-operation shards and requires their exact 43 occurrence
IDs, preventing a self-consistent but incomplete fixture from passing.

`test/features.cjs` consumes that fixture and independently exercises the
Sage.js implementation through a fresh runtime worker. Its synthetic module
tests do not depend on Magma, MATLAB, Mathematica, or another external CAS.
Adversarial cases distinguish a missing module, a missing interface attribute,
a callable that raises, cached calls, fresh hidden results, and restored cached
results after unhide.

Regenerate and compare the oracle on the pinned compute image with:

```sh
/home/user/opt/sage-10.9/bin/python \
  docs/sage-compatibility/m2/interface-feature/capture-oracle.py \
  --output docs/sage-compatibility/m2/interface-feature/sage-10.9.json \
  --check
```

## Architecture and portability

The implementation is ordinary CPython-parseable Python. It has no native
dependency, subprocess, filesystem, architecture, or platform-specific path.
Module detection uses the same absolute Python import hook used by compiled
`import` statements, so missing modules become false feature results on every
supported host, including native Windows x64. Interface functionality remains
dynamic: only an importable named object that accepts the probe expression is
reported present.

Sage's implementation uses a metaclass and a dictionary keyed by class
objects. Static Sage.js class calls currently bypass custom metaclass
`__call__`, and Sage.js class objects are unhashable. This module therefore
uses explicit `__new__` methods and a small list-backed cache keyed by class
identity plus normalized arguments. All shipped feature classes in this
cluster declare that path. A third-party subclass must likewise declare
`__new__` until inherited allocator hooks are supported by the compiler.

Package-manager-specific installation hints are outside this cluster and are
not portable to restricted hosts. A declared `spkg` receives a deterministic
generic hint; URL and hidden-feature resolutions preserve Sage's observable
format. A future package-system feature lane can replace the generic hint
without changing presence or masking semantics.

The baselib build registers one implementation namespace as
`sagejs._baselib.features`. Shared integration publishes that same namespace
at `sage.features` and `sage.features.interfaces`, with a synthetic `sage`
package parent. Focused tests require canonical imports to preserve the exact
factory class and module identities rather than creating duplicate objects.
The implementation is accepted for the selected M2 surface. GitHub Actions run
`31950964206` exercised the exact integrated commit on Linux x64 and native
Windows x64: both jobs built current source and passed the focused differential,
strict-source, authority, and architecture checks. `platform-ci.json` preserves
the immutable run, job, workflow, and required-step receipts, and
`check-evidence.py` rejects any disagreement with the integrated Git blobs.
