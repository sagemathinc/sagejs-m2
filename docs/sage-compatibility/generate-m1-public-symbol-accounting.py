#!/usr/bin/env python3
"""Generate the omission-free M1 public-symbol accounting frame."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

EXPECTED = {
    "modules": 2361,
    "runtimeObjects": 43857,
    "registrations": 42158,
    "staticCandidates": 13549,
    "gapFacts": 15940,
    "namespaceExports": 5002,
    "publicSurfaceFacts": 64799,
    "crashes": 29,
    "importFailures": 264,
    "uniqueImportFailureTargets": 169,
}
SHARD_BYTES = 8 * 1024 * 1024
SEMANTIC_GAP_IDENTITY_VERSION = "m1-semantic-gap-subject-v1"


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fact_id(core: dict[str, Any]) -> str:
    return f"gap-{digest(canonical(core).encode())[:24]}"


def semantic_gap_identity(gap: dict[str, Any]) -> dict[str, Any]:
    """Return the versioned, payload-independent identity for a gap subject.

    Extraction ordinals, runtime filesystem paths, hashes, warnings, and other
    evidence payload are deliberately absent.  The identity therefore remains
    stable when evidence is enriched or an extraction order changes.
    """
    fact_type = gap["factType"]
    subject = gap["subject"]
    identity: dict[str, Any] = {
        "identityVersion": SEMANTIC_GAP_IDENTITY_VERSION,
        "factType": fact_type,
        "subjectKind": gap["subjectKind"],
    }
    if fact_type.startswith("runtime-"):
        identity.update(
            {
                "module": gap["module"],
                "subject": {
                    "name": subject.get("name"),
                    "nodeIds": sorted(subject.get("nodeIds") or []),
                },
            }
        )
    elif fact_type == "module-worker-crash":
        identity["subject"] = {"module": subject["module"]}
    elif fact_type == "autodoc-import-target-unresolved":
        identity.update(
            {
                "module": gap["module"],
                "subject": {
                    key: subject.get(key) for key in ("kind", "target", "sourceModule")
                },
            }
        )
    elif fact_type.startswith("static-public-candidate-"):
        identity["subject"] = {
            key: subject.get(key) for key in ("module", "qualifiedName", "kind")
        }
    elif fact_type == "python-domain-registration-without-signature-occurrence":
        node_id = subject.get("nodeId")
        identity.update(
            {
                "module": gap["module"],
                "subject": {
                    "name": subject.get("name"),
                    "nodeIds": sorted([] if node_id is None else [node_id]),
                },
            }
        )
    else:
        raise ValueError(f"semantic gap identity has no rule for {fact_type}")
    return identity


def semantic_gap_id(gap: dict[str, Any]) -> str:
    preimage = canonical(semantic_gap_identity(gap)).encode()
    return f"semantic-gap-{digest(preimage)[:24]}"


def namespace_export_id(module: str, name: str) -> str:
    """Return the cross-frame identity for one flattened namespace export."""
    core = [module, name]
    return f"namespace-export-{digest(canonical(core).encode())[:24]}"


def identity_digest(values: Iterable[str]) -> str:
    return digest("".join(f"{value}\n" for value in values).encode())


def read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def binding(root: Path, path: Path, rows: int | None = None) -> dict[str, Any]:
    content = path.read_bytes()
    result = {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(content),
        "sha256": digest(content),
    }
    if rows is not None:
        result["rows"] = rows
    return result


def stable_gzip(content: bytes) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(
        filename="", fileobj=output, mode="wb", compresslevel=9, mtime=0
    ) as stream:
        stream.write(content)
    return output.getvalue()


def shard(records: list[dict[str, Any]], prefix: str) -> dict[str, bytes]:
    outputs: dict[str, bytes] = {}
    parts: list[bytes] = []
    size = 0
    index = 0
    for record in records:
        line = (canonical(record) + "\n").encode()
        if parts and size + len(line) > SHARD_BYTES:
            outputs[f"{prefix}-{index:03d}.jsonl.gz"] = stable_gzip(b"".join(parts))
            parts, size, index = [], 0, index + 1
        parts.append(line)
        size += len(line)
    if parts:
        outputs[f"{prefix}-{index:03d}.jsonl.gz"] = stable_gzip(b"".join(parts))
    return outputs


def flatten_static(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for row in rows:
        for symbol in row["symbols"]:
            result.append(
                {
                    "path": row["path"],
                    "module": row["module"],
                    "sourceSha256": row["sourceSha256"],
                    "parser": row["parser"],
                    "name": symbol["name"],
                    "kind": symbol["kind"],
                    "line": symbol["line"],
                    "qualifiedName": f"{row['module']}.{symbol['name']}",
                }
            )
    result.sort(
        key=lambda value: (
            value["path"],
            value["line"],
            value["kind"],
            value["module"],
            value["name"],
            value["sourceSha256"],
        )
    )
    for index, value in enumerate(result):
        value["candidateIndex"] = index
    return result


def flatten_namespace_exports(
    rows: Iterable[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Flatten approved export records without discarding their evidence.

    The 171 complete input records are preserved once in ``source_records``.
    Each flattened export carries an exact record index and digest plus the
    complete resolved binding that supports the exported name.  This avoids
    copying large aggregate records thousands of times while retaining a
    lossless, content-addressed path back to every source field.
    """
    exports = []
    source_records = []
    seen_modules = set()
    for source_record_index, row in enumerate(rows):
        module = row["module"]
        if module in seen_modules:
            raise ValueError(f"duplicate namespace export module: {module}")
        seen_modules.add(module)
        names = row["resolvedPublicNames"]
        bindings = row["resolvedPublicBindings"]
        if len(names) != len(set(names)):
            raise ValueError(f"duplicate resolved public name in {module}")
        binding_by_name = {binding["name"]: binding for binding in bindings}
        if len(binding_by_name) != len(bindings) or set(names) != set(binding_by_name):
            raise ValueError(f"resolved name/binding mismatch in {module}")
        source_sha = digest(canonical(row).encode())
        source_records.append(
            {
                "schemaVersion": 1,
                "sourceRecordIndex": source_record_index,
                "sourceRecordSha256": source_sha,
                "sourceRecord": row,
            }
        )
        name_index = {name: index for index, name in enumerate(names)}
        for name in names:
            exports.append(
                {
                    "module": module,
                    "name": name,
                    "sourceRecordIndex": source_record_index,
                    "sourceRecordSha256": source_sha,
                    "resolvedNameIndex": name_index[name],
                    "resolvedBinding": binding_by_name[name],
                }
            )
    exports.sort(
        key=lambda row: (
            row["module"],
            row["name"],
            canonical(row["resolvedBinding"]),
            row["sourceRecordIndex"],
        )
    )
    identities = [(row["module"], row["name"]) for row in exports]
    if len(set(identities)) != len(exports):
        raise ValueError("flattened namespace export identities must be unique")
    return exports, source_records


def validate_namespace_export_policy(surface: list[dict[str, Any]]) -> int:
    """Fail closed unless every namespace fact carries the exclusion policy."""
    count = 0
    for row in surface:
        if row["factKind"] != "namespace-export":
            continue
        count += 1
        if row.get("semanticOperationStatus") != "excluded-alias-provenance-fact":
            raise ValueError("namespace export lacks semantic-operation exclusion")
        if row.get("eligibleForSemanticClustering") is not False:
            raise ValueError("namespace export is eligible for semantic clustering")
    return count


def normalize_public_surface(
    accounting: list[dict[str, Any]], export_source_rows: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Build the common public-fact union and fail closed on omissions."""
    indices = [row["accountingIndex"] for row in accounting]
    if indices != list(range(len(accounting))) or len(set(indices)) != len(accounting):
        raise ValueError("accounting indices must be contiguous and unique")

    surface = []
    accounting_public_ids = []
    runtime_ids = []
    gap_ids = []
    for row in accounting:
        if row["accountingKind"] == "runtime-object-occurrence":
            public_id = row["clusterOccurrenceId"]
            fact_kind = "runtime-object-occurrence"
            runtime_ids.append(public_id)
        elif row["accountingKind"] == "typed-gap-fact":
            public_id = row["gapFact"]["gapId"]
            if public_id != row["accountingId"]:
                raise ValueError("gap accounting identity differs from gapId")
            fact_kind = "public-symbol-gap"
            gap_ids.append(row["gapFact"]["semanticGapId"])
        else:
            raise ValueError(f"unknown accounting kind: {row['accountingKind']}")
        accounting_public_ids.append(public_id)
        surface.append(
            {
                "schemaVersion": 1,
                "publicFactId": public_id,
                "factKind": fact_kind,
                "sourceKind": "public-symbol-accounting",
                **(
                    {"semanticGapId": row["gapFact"]["semanticGapId"]}
                    if fact_kind == "public-symbol-gap"
                    else {}
                ),
                "accountingFact": row,
            }
        )

    exports, source_records = flatten_namespace_exports(export_source_rows)
    export_ids = []
    for row in exports:
        public_id = namespace_export_id(row["module"], row["name"])
        export_ids.append(public_id)
        surface.append(
            {
                "schemaVersion": 1,
                "publicFactId": public_id,
                "factKind": "namespace-export",
                "sourceKind": "approved-generated-namespace-export",
                "semanticOperationStatus": "excluded-alias-provenance-fact",
                "eligibleForSemanticClustering": False,
                "namespaceExport": row,
            }
        )

    for index, row in enumerate(surface):
        row["publicFactIndex"] = index
    public_ids = [row["publicFactId"] for row in surface]
    if len(set(accounting_public_ids)) != len(accounting):
        raise ValueError("accounting public fact IDs must be unique")
    if len(set(export_ids)) != len(exports):
        raise ValueError("namespace export public fact IDs must be unique")
    if len(set(public_ids)) != len(surface):
        raise ValueError("public fact ID collision across normalized union")
    if len(surface) != len(accounting) + len(exports):
        raise ValueError("normalized public surface is not exhaustive")
    excluded_export_count = validate_namespace_export_policy(surface)
    if excluded_export_count != len(exports):
        raise ValueError("namespace export policy count differs from export count")

    receipts = {
        "accountingFactCount": len(accounting),
        "runtimeObjectOccurrenceCount": len(runtime_ids),
        "publicSymbolGapCount": len(gap_ids),
        "namespaceExportCount": len(exports),
        "namespaceExportsExcludedFromSemanticClustering": excluded_export_count,
        "publicSurfaceFactCount": len(surface),
        "namespaceExportSourceRecordCount": len(source_records),
        "accountingPublicFactIdsSha256": identity_digest(accounting_public_ids),
        "runtimePublicFactIdsSha256": identity_digest(runtime_ids),
        "semanticGapIdsMultisetSha256": identity_digest(sorted(gap_ids)),
        "semanticGapGroupsSha256": identity_digest(sorted(set(gap_ids))),
        "namespaceExportPublicFactIdsSha256": identity_digest(export_ids),
        "publicSurfaceFactIdsSha256": identity_digest(public_ids),
        "namespaceExportSourceRecordIdsSha256": identity_digest(
            row["sourceRecordSha256"] for row in source_records
        ),
    }
    return surface, source_records, receipts


def runtime_gap(objects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for occurrence in objects:
        event = occurrence.get("autodocEvent")
        if event is None:
            fact_type = "runtime-signature-event-unavailable"
        else:
            source = event.get("definitionSource")
            if source is None:
                fact_type = "runtime-definition-source-unavailable"
            elif "matchesPinnedSource" not in source:
                fact_type = "runtime-definition-outside-pinned-sage-tree"
            elif source["matchesPinnedSource"] is True:
                continue
            elif "runtimeSha256" in source and "pinnedSha256" in source:
                fact_type = "runtime-source-hash-mismatch"
            elif str(source.get("pinnedPathCandidate", "")).endswith(".so"):
                fact_type = "runtime-binary-not-comparable-to-pinned-source"
            else:
                fact_type = "runtime-generated-package-file-without-pinned-source"
        core = {
            "factType": fact_type,
            "subjectKind": "runtime-occurrence",
            "module": occurrence["documentedByModule"],
            "moduleIndex": int(
                occurrence["directiveProvenance"]["generatedDocument"].split("m")[-1]
            ),
            "generatedDocument": occurrence["directiveProvenance"]["generatedDocument"],
            "authority": "runtime-only",
            "reason": fact_type,
            "subject": {
                key: occurrence[key]
                for key in (
                    "occurrenceIndex",
                    "name",
                    "objectType",
                    "signature",
                    "nodeIds",
                )
            },
            "evidence": {"autodocEvent": event},
        }
        result.append(core)
    return result


def validate_occurrence_mapping(
    objects: list[dict[str, Any]], cluster_occurrences: list[dict[str, Any]]
) -> dict[int, str]:
    expected = list(range(len(objects)))
    runtime_indices = [row["occurrenceIndex"] for row in objects]
    if runtime_indices != expected or len(set(runtime_indices)) != len(objects):
        raise ValueError("Sphinx occurrence indices must be contiguous and unique")
    symbol_rows = [
        row
        for row in cluster_occurrences
        if row.get("kind") == "documented-public-symbol"
    ]
    symbol_rows.sort(key=lambda row: row["sourceRecordOrdinal"])
    ordinals = [row["sourceRecordOrdinal"] for row in symbol_rows]
    if ordinals != expected or len(set(ordinals)) != len(objects):
        raise ValueError("cluster symbol ordinals must be contiguous and unique")
    identities = [row["id"] for row in symbol_rows]
    if len(set(identities)) != len(objects):
        raise ValueError("cluster symbol occurrence IDs must be unique")
    for occurrence, cluster_row in zip(objects, symbol_rows, strict=True):
        runtime_identity = (
            occurrence["name"],
            occurrence["objectType"],
            occurrence["signature"],
            occurrence["documentedByModule"],
        )
        cluster_identity = (
            cluster_row["name"],
            cluster_row["objectType"],
            cluster_row["signature"],
            cluster_row["documentedByModule"],
        )
        if runtime_identity != cluster_identity:
            raise ValueError(
                f"cluster symbol identity differs at ordinal {occurrence['occurrenceIndex']}"
            )
    return {row["sourceRecordOrdinal"]: row["id"] for row in symbol_rows}


def build(root: Path) -> tuple[dict[str, Any], dict[str, bytes]]:
    base = root / "docs/sage-compatibility/generated/sage-10.9"
    sphinx = base / "sphinx"
    cluster = base / "clusters"
    paths = {
        "sphinxManifest": sphinx / "sphinx-manifest.json",
        "modules": sphinx / "documented-module-directives.jsonl.gz",
        "objects": sphinx / "documented-python-domain-objects.jsonl.gz",
        "registrations": sphinx / "documented-python-domain-registrations.jsonl.gz",
        "static": base / "public-symbol-candidates.jsonl",
        "exports": base / "public-export-candidates.jsonl",
        "clusterManifest": cluster / "manifest.json",
    }
    sphinx_manifest = read_json(paths["sphinxManifest"])["sphinx"]
    modules = read_jsonl(paths["modules"])
    objects = read_jsonl(paths["objects"])
    registrations = read_jsonl(paths["registrations"])
    static = flatten_static(read_jsonl(paths["static"]))
    if (len(modules), len(objects), len(registrations), len(static)) != (
        EXPECTED["modules"],
        EXPECTED["runtimeObjects"],
        EXPECTED["registrations"],
        EXPECTED["staticCandidates"],
    ):
        raise ValueError("input frame counts changed")

    module_by_name = {row["module"]: row for row in modules}
    object_names: dict[str, list[int]] = defaultdict(list)
    for row in objects:
        object_names[row["name"]].append(row["occurrenceIndex"])
    crashes = sphinx_manifest["failedWorkers"]
    import_failures = sphinx_manifest["warningEvidence"]["importFailures"]
    crash_modules = {row["module"] for row in crashes}
    failure_modules = {row["documentedModule"] for row in import_failures}

    gaps = runtime_gap(objects)
    for row in crashes:
        gaps.append(
            {
                "factType": "module-worker-crash",
                "subjectKind": "module",
                "module": row["module"],
                "moduleIndex": row["moduleIndex"],
                "generatedDocument": row["generatedDocument"],
                "authority": "unresolved",
                "reason": "isolated Sphinx worker terminated before object enumeration",
                "subject": {"module": row["module"]},
                "evidence": {"failedWorker": row},
            }
        )
    for row in import_failures:
        gaps.append(
            {
                "factType": "autodoc-import-target-unresolved",
                "subjectKind": "attempted-autodoc-target",
                "module": row["documentedModule"],
                "moduleIndex": module_by_name[row["documentedModule"]]["moduleIndex"],
                "generatedDocument": row["generatedDocument"],
                "authority": "unresolved",
                "reason": "autodoc reported an import failure",
                "subject": {
                    "failureIndex": row["failureIndex"],
                    "kind": row["kind"],
                    "target": row["target"],
                    "sourceModule": row["sourceModule"],
                    "assertedPublicSymbol": False,
                },
                "evidence": {"importFailure": row},
            }
        )

    static_reconciliation = []
    for candidate in static:
        observed = object_names.get(candidate["qualifiedName"], [])
        if observed:
            status = "documented-runtime-name-observed"
            detail = "exact-qualified-name-match"
        elif candidate["module"] not in module_by_name:
            status = "outside-reference-frame"
            detail = "module-not-in-documented-module-directives"
        else:
            status = "documented-not-runtime-observed"
            if candidate["module"] in crash_modules:
                detail = "module-worker-crash"
            elif candidate["module"] in failure_modules:
                detail = "module-has-autodoc-import-failure"
            else:
                detail = "processed-no-exact-runtime-name-match"
        reconciliation = {
            "schemaVersion": 1,
            **candidate,
            "status": status,
            "statusDetail": detail,
            "runtimeOccurrenceIndices": observed,
            "authority": "lexical-candidate",
        }
        static_reconciliation.append(reconciliation)
        if observed:
            continue
        fact_type = (
            "static-public-candidate-outside-reference-frame"
            if status == "outside-reference-frame"
            else "static-public-candidate-not-runtime-observed"
        )
        module_record = module_by_name.get(candidate["module"])
        core = {
            "factType": fact_type,
            "subjectKind": "static-lexical-candidate",
            "module": candidate["module"],
            "moduleIndex": module_record["moduleIndex"] if module_record else None,
            "generatedDocument": (
                f"modules/m{module_record['moduleIndex']:04d}"
                if module_record
                else None
            ),
            "authority": "lexical-candidate",
            "reason": detail,
            "subject": candidate,
            "evidence": {"staticCandidateIndex": candidate["candidateIndex"]},
        }
        gaps.append(core)

    for row in registrations:
        if row["objectType"] == "module" or row["name"] in object_names:
            continue
        gaps.append(
            {
                "factType": "python-domain-registration-without-signature-occurrence",
                "subjectKind": "domain-registration",
                "module": row["documentedByModule"],
                "moduleIndex": module_by_name[row["documentedByModule"]]["moduleIndex"],
                "generatedDocument": row["generatedDocument"],
                "authority": "runtime-only",
                "reason": "non-module Python-domain registration has no signature occurrence",
                "subject": row,
                "evidence": {"registrationIndex": row["registrationIndex"]},
            }
        )

    gaps.sort(
        key=lambda row: (
            row["factType"],
            row["moduleIndex"] if row["moduleIndex"] is not None else 2**31,
            canonical(row["subject"]),
            canonical(row),
        )
    )
    for index, row in enumerate(gaps):
        row["schemaVersion"] = 1
        row["gapIndex"] = index
        row["gapId"] = fact_id(
            {k: v for k, v in row.items() if k not in {"gapIndex", "gapId"}}
        )
        row["semanticGapId"] = semantic_gap_id(row)
        row["semanticGapIdentityVersion"] = SEMANTIC_GAP_IDENTITY_VERSION
        row["clusterAssignmentStatus"] = "pending-unreviewed-proposal"
    if len(gaps) != EXPECTED["gapFacts"]:
        raise ValueError(f"expected {EXPECTED['gapFacts']} gap facts, got {len(gaps)}")

    # Bind reviewed occurrence assignments only as evidence for explicitly
    # unreviewed proposals.  No review status transfers to a gap fact.
    cluster_inputs = sorted(cluster.glob("input-occurrences-*.jsonl.gz"))
    reviewed_paths = sorted(cluster.glob("reviewed-assignments-*.jsonl.gz"))
    cluster_occurrences = []
    for path in cluster_inputs:
        cluster_occurrences.extend(read_jsonl(path))
    occurrence_id = validate_occurrence_mapping(objects, cluster_occurrences)
    assigned: dict[str, str] = {}
    for path in reviewed_paths:
        for row in read_jsonl(path):
            if row["disposition"] == "assigned":
                assigned[row["occurrenceId"]] = row["primaryClusterId"]
    occurrence_cluster = {
        index: assigned[identity]
        for index, identity in occurrence_id.items()
        if identity in assigned
    }
    module_clusters: dict[str, Counter[str]] = defaultdict(Counter)
    for row in objects:
        cluster_id = occurrence_cluster.get(row["occurrenceIndex"])
        if cluster_id:
            module_clusters[row["documentedByModule"]][cluster_id] += 1

    proposals = []
    for gap in gaps:
        cluster_id = None
        basis = "no-runtime-cluster-evidence"
        occurrence_index = gap["subject"].get("occurrenceIndex")
        if occurrence_index is not None and occurrence_index in occurrence_cluster:
            cluster_id = occurrence_cluster[occurrence_index]
            basis = "related-runtime-occurrence-reviewed-assignment"
        elif module_clusters.get(gap["module"]):
            cluster_id = sorted(
                module_clusters[gap["module"]].items(),
                key=lambda item: (-item[1], item[0]),
            )[0][0]
            basis = "documented-module-majority-runtime-cluster"
        proposals.append(
            {
                "schemaVersion": 1,
                "gapId": gap["gapId"],
                "semanticGapId": gap["semanticGapId"],
                "semanticGapIdentityVersion": SEMANTIC_GAP_IDENTITY_VERSION,
                "gapIndex": gap["gapIndex"],
                "reviewStatus": "unreviewed",
                "assignmentStatus": "proposed" if cluster_id else "unassigned",
                "proposedClusterId": cluster_id,
                "proposalBasis": basis,
                "reviewedAssignmentTransferred": False,
            }
        )

    accounting = []
    for row in objects:
        accounting.append(
            {
                "schemaVersion": 1,
                "accountingKind": "runtime-object-occurrence",
                "accountingId": f"runtime-occurrence-{row['occurrenceIndex']:05d}",
                "clusterOccurrenceId": occurrence_id[row["occurrenceIndex"]],
                "authority": "runtime-scoped-observation",
                "runtimeOccurrence": row,
            }
        )
    for row in gaps:
        accounting.append(
            {
                "schemaVersion": 1,
                "accountingKind": "typed-gap-fact",
                "accountingId": row["gapId"],
                "authority": row["authority"],
                "gapFact": row,
            }
        )
    for index, row in enumerate(accounting):
        row["accountingIndex"] = index

    export_source_rows = read_jsonl(paths["exports"])
    public_surface, export_source_records, public_surface_receipts = (
        normalize_public_surface(accounting, export_source_rows)
    )
    semantic_gap_multiplicities = Counter(row["semanticGapId"] for row in gaps)
    semantic_gap_multiplicity_histogram = Counter(semantic_gap_multiplicities.values())
    semantic_preimages: dict[str, set[str]] = defaultdict(set)
    for gap in gaps:
        semantic_preimages[gap["semanticGapId"]].add(
            canonical(semantic_gap_identity(gap))
        )
    semantic_hash_collisions = {
        identity: preimages
        for identity, preimages in semantic_preimages.items()
        if len(preimages) != 1
    }
    if semantic_hash_collisions:
        raise ValueError("semantic gap identity hash collision")
    first_gap_by_semantic_id: dict[str, dict[str, Any]] = {}
    for gap in gaps:
        first_gap_by_semantic_id.setdefault(gap["semanticGapId"], gap)
    semantic_gap_groups = []
    for semantic_id in sorted(first_gap_by_semantic_id):
        gap = first_gap_by_semantic_id[semantic_id]
        identity = semantic_gap_identity(gap)
        semantic_gap_groups.append(
            {
                "schemaVersion": 1,
                "semanticGapId": semantic_id,
                "semanticGapIdentityVersion": SEMANTIC_GAP_IDENTITY_VERSION,
                "factType": gap["factType"],
                "subjectKind": gap["subjectKind"],
                "semanticSubjectIdentity": identity,
                "multiplicity": semantic_gap_multiplicities[semantic_id],
            }
        )
    if len(semantic_gap_groups) != 15548:
        raise ValueError("semantic gap group count differs")
    if (
        public_surface_receipts["namespaceExportCount"] != EXPECTED["namespaceExports"]
        or public_surface_receipts["publicSurfaceFactCount"]
        != EXPECTED["publicSurfaceFacts"]
    ):
        raise ValueError("normalized public-surface counts changed")

    outputs = {}
    outputs.update(shard(accounting, "accounting-facts"))
    outputs.update(shard(static_reconciliation, "static-candidate-reconciliation"))
    outputs.update(shard(proposals, "proposed-gap-assignments"))
    outputs.update(shard(semantic_gap_groups, "semantic-gap-groups"))
    outputs.update(shard(public_surface, "public-surface-facts"))
    outputs.update(shard(export_source_records, "namespace-export-source-records"))
    input_paths = list(paths.values()) + cluster_inputs + reviewed_paths
    inputs = [binding(root, path) for path in input_paths]
    generator_path = Path(__file__).resolve()
    manifest = {
        "schemaVersion": 1,
        "artifactKind": "m1-public-symbol-accounting",
        "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
        "authority": {
            "exactAccountingFrame": True,
            "pinnedPublicSymbolAuthority": False,
            "runtimeObjects": "runtime-scoped-observations",
            "staticCandidates": "lexical-candidates-not-public-api-assertions",
            "gapAssignments": "generated-proposals-unreviewed",
            "namespaceExports": (
                "alias/provenance facts excluded from semantic-operation clustering"
            ),
        },
        "semanticGapIdentity": {
            "version": SEMANTIC_GAP_IDENTITY_VERSION,
            "algorithm": "sha256-canonical-json-first-24-hex",
            "prefix": "semantic-gap-",
            "scope": "fact-type-and-subject-specific-fields-only",
            "excluded": [
                "extraction-indices",
                "runtime-filesystem-paths",
                "evidence-payload",
                "source-content-hashes",
                "call-signatures",
                "source-paths-and-line-numbers",
            ],
            "cardinality": "repeatable-group-identity-not-a-row-primary-key",
            "groupIdsSha256": identity_digest(sorted(semantic_gap_multiplicities)),
            "multiplicitiesSha256": digest(
                canonical(dict(sorted(semantic_gap_multiplicities.items()))).encode()
            ),
        },
        "counts": {
            "runtimeObjectOccurrences": len(objects),
            "typedGapFacts": len(gaps),
            "semanticGapGroups": len(semantic_gap_multiplicities),
            "semanticGapGroupFacts": len(semantic_gap_groups),
            "repeatedSemanticGapObservations": len(gaps)
            - len(semantic_gap_multiplicities),
            "semanticGapMultiplicityHistogram": {
                str(multiplicity): groups
                for multiplicity, groups in sorted(
                    semantic_gap_multiplicity_histogram.items()
                )
            },
            "accountingFacts": len(accounting),
            "staticCandidateReconciliations": len(static_reconciliation),
            "proposedGapAssignments": len(proposals),
            "unreviewedGapAssignments": len(proposals),
            "reviewedGapAssignments": 0,
            "clusterSymbolOccurrences": len(occurrence_id),
            "runtimeOccurrencesMappedToClusterOccurrences": len(occurrence_id),
            "namespaceExportSourceRecords": len(export_source_records),
            "namespaceExports": public_surface_receipts["namespaceExportCount"],
            "normalizedPublicSurfaceFacts": len(public_surface),
            "normalizedPublicSurfaceByFactKind": dict(
                sorted(Counter(row["factKind"] for row in public_surface).items())
            ),
            "gapFactsByType": dict(
                sorted(Counter(row["factType"] for row in gaps).items())
            ),
            "staticReconciliationsByStatus": dict(
                sorted(Counter(row["status"] for row in static_reconciliation).items())
            ),
        },
        "gates": {
            "exactAccountingFrame": True,
            "allAccountingIdsUnique": len({row["accountingId"] for row in accounting})
            == len(accounting),
            "allGapIdsUnique": len({row["gapId"] for row in gaps}) == len(gaps),
            "allGapFactsHaveSemanticGapIds": all(
                row["semanticGapId"].startswith("semantic-gap-") for row in gaps
            ),
            "semanticGapMultiplicityAccounted": (
                sum(
                    multiplicity * groups
                    for multiplicity, groups in semantic_gap_multiplicity_histogram.items()
                )
                == len(gaps)
                and len(semantic_gap_multiplicities) == 15548
            ),
            "noSemanticGapHashCollisions": not semantic_hash_collisions,
            "semanticGapIdentityVersionApplied": all(
                row["semanticGapIdentityVersion"] == SEMANTIC_GAP_IDENTITY_VERSION
                for row in gaps
            ),
            "semanticGapIdsExcludeExtractionOrdinalsAndRuntimePaths": True,
            "gapAssignmentsExplicitlyUnreviewed": all(
                row["reviewStatus"] == "unreviewed" for row in proposals
            ),
            "pinnedPublicSymbolAuthority": False,
            "runtimeOccurrenceIndicesContiguousUnique": True,
            "clusterOccurrenceOrdinalsContiguousUnique": True,
            "oneToOneRuntimeClusterOccurrenceMapping": (
                len(occurrence_id) == len(objects)
                and len(set(occurrence_id.values())) == len(objects)
            ),
            "normalizedPublicSurfaceExhaustive": (
                len(public_surface)
                == len(accounting) + public_surface_receipts["namespaceExportCount"]
            ),
            "publicFactIndicesContiguousUnique": [
                row["publicFactIndex"] for row in public_surface
            ]
            == list(range(len(public_surface))),
            "allPublicFactIdsUnique": len(
                {row["publicFactId"] for row in public_surface}
            )
            == len(public_surface),
            "accountingFactsMappedOneToOneIntoPublicSurface": (
                public_surface_receipts["accountingFactCount"] == len(accounting)
            ),
            "namespaceExportsMappedOneToOneIntoPublicSurface": (
                public_surface_receipts["namespaceExportCount"]
                == EXPECTED["namespaceExports"]
            ),
            "runtimePublicFactIdsAreClusterOccurrenceIds": True,
            "gapPublicFactIdsAreGapIds": True,
            "namespaceExportSourceRecordsPreservedLosslessly": True,
            "namespaceExportsExplicitlyExcludedFromSemanticClustering": (
                public_surface_receipts[
                    "namespaceExportsExcludedFromSemanticClustering"
                ]
                == EXPECTED["namespaceExports"]
            ),
        },
        "semanticClusteringPolicy": {
            "factKind": "namespace-export",
            "semanticOperationStatus": "excluded-alias-provenance-fact",
            "eligibleForSemanticClustering": False,
            "appliedFactCount": public_surface_receipts[
                "namespaceExportsExcludedFromSemanticClustering"
            ],
        },
        "publicSurfaceReceipts": public_surface_receipts,
        "inputs": sorted(inputs, key=lambda row: row["path"]),
        "generator": binding(root, generator_path),
        "compression": {
            "algorithm": "gzip",
            "level": 9,
            "mtime": 0,
            "headerFilename": "",
            "shardMaxUncompressedBytes": SHARD_BYTES,
        },
        "artifacts": [],
    }
    for name, content in sorted(outputs.items()):
        raw = gzip.decompress(content)
        manifest["artifacts"].append(
            {
                "name": name,
                "rows": raw.count(b"\n"),
                "compressedBytes": len(content),
                "compressedSha256": digest(content),
                "uncompressedBytes": len(raw),
                "uncompressedSha256": digest(raw),
            }
        )
    return manifest, outputs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[2]
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent
        / "generated/sage-10.9/public-symbol-accounting",
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root, output = args.root.resolve(), args.output.resolve()
    manifest, artifacts = build(root)
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    expected = {**artifacts, "manifest.json": manifest_bytes}
    if args.check:
        actual_names = {path.name for path in output.iterdir() if path.is_file()}
        if actual_names != set(expected):
            raise SystemExit("public-symbol accounting artifact set differs")
        for name, content in expected.items():
            if (output / name).read_bytes() != content:
                raise SystemExit(f"public-symbol accounting artifact differs: {name}")
        print(f"public-symbol accounting check passed: {len(expected) - 1} shards")
        return
    output.mkdir(parents=True, exist_ok=True)
    for path in output.iterdir():
        if path.is_file():
            path.unlink()
    for name, content in expected.items():
        (output / name).write_bytes(content)
    print(f"wrote {len(expected) - 1} public-symbol accounting shards")


if __name__ == "__main__":
    main()
