#!/usr/bin/env python3
"""Build deterministic, independently checkable M1 audit frames.

The frames deliberately preserve evidence scope.  In particular, Sphinx
objects are authoritative for the recorded Sage 10.9.post1 runtime only; a
separate field records whether runtime definition bytes match the pinned Sage
Git object.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any


SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
SCHEMA_VERSION = 1
GENERATOR_VERSION = 1
SHARD_LIMIT = 8 * 1024 * 1024
SEMANTIC_GAP_IDENTITY_VERSION = "m1-semantic-gap-subject-v1"


def canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def canonical_ascii(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


def semantic_gap_preimage(row: dict[str, Any]) -> dict[str, Any]:
    """Return the stable, subject-only identity preimage for a typed gap.

    This deliberately excludes extraction indices, runtime paths, content
    hashes, parser metadata, evidence payloads, and review decisions.  Those
    fields may change while the mathematical/documentation subject remains
    the same.
    """
    fact_type = row["factType"]
    subject_kind = row["subjectKind"]
    subject = row["subject"]
    identity: dict[str, Any] = {
        "identityVersion": SEMANTIC_GAP_IDENTITY_VERSION,
        "factType": fact_type,
        "subjectKind": subject_kind,
    }
    if fact_type.startswith("runtime-"):
        identity.update(
            {
                "module": row["module"],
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
                "module": row["module"],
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
                "module": row["module"],
                "subject": {
                    "name": subject.get("name"),
                    "nodeIds": sorted([] if node_id is None else [node_id]),
                },
            }
        )
    else:
        raise RuntimeError(f"unrecognized public-symbol gap type: {fact_type}")
    return identity


def semantic_gap_id(row: dict[str, Any]) -> str:
    return "semantic-gap-" + sha256(canonical_ascii(semantic_gap_preimage(row)))[:24]


def run_git(repository: Path, *arguments: str, binary: bool = False) -> bytes | str:
    result = subprocess.run(
        ["git", "-C", str(repository), *arguments],
        check=True,
        stdout=subprocess.PIPE,
    ).stdout
    return result if binary else result.decode().rstrip("\n")


def tree(repository: Path, prefix: str) -> list[dict[str, Any]]:
    raw = run_git(
        repository, "ls-tree", "-r", "-z", "-l", SAGE_COMMIT, "--", prefix, binary=True
    )
    records = []
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        metadata, path = entry.split(b"\t", 1)
        mode, object_type, object_id, size = metadata.decode().split()
        records.append(
            {
                "path": path.decode(),
                "gitMode": mode,
                "gitObjectType": object_type,
                "gitObjectId": object_id,
                "bytes": int(size),
            }
        )
    return sorted(records, key=lambda row: row["path"])


def blobs(repository: Path, object_ids: Iterable[str]) -> dict[str, bytes]:
    unique = list(dict.fromkeys(object_ids))
    request = "".join(f"{object_id}\n" for object_id in unique).encode()
    result = subprocess.run(
        ["git", "-C", str(repository), "cat-file", "--batch"],
        input=request,
        stdout=subprocess.PIPE,
        check=True,
    )
    stream = io.BytesIO(result.stdout)
    answer: dict[str, bytes] = {}
    for expected in unique:
        header = stream.readline().decode().rstrip("\n").split()
        if len(header) != 3 or header[0] != expected or header[1] != "blob":
            raise RuntimeError(
                f"unexpected git cat-file response for {expected}: {header}"
            )
        size = int(header[2])
        content = stream.read(size)
        if stream.read(1) != b"\n":
            raise RuntimeError(f"missing git cat-file delimiter after {expected}")
        answer[expected] = content
    return answer


def read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def file_receipt(
    path: Path, logical_path: str, rows: int | None = None
) -> dict[str, Any]:
    data = path.read_bytes()
    receipt: dict[str, Any] = {
        "path": logical_path,
        "bytes": len(data),
        "sha256": sha256(data),
    }
    if rows is not None:
        receipt["rows"] = rows
    return receipt


def runtime_exports(modules: list[str]) -> dict[str, dict[str, Any]]:
    """Enumerate public module dictionaries without consulting static output."""
    program = r"""
import importlib, json, platform, sys, warnings
import sage.version
warnings.filterwarnings("ignore", category=FutureWarning)
answer = {}
for module in json.load(sys.stdin):
    try:
        value = importlib.import_module(module)
        answer[module] = {"names": sorted(name for name in vars(value) if not name.startswith("_")), "error": None}
    except BaseException as error:
        answer[module] = {
            "names": None,
            "error": {"type": type(error).__name__, "missingModule": getattr(error, "name", None)},
        }
payload = {
    "modules": answer,
    "environment": {
        "sageVersion": sage.version.version,
        "pythonVersion": platform.python_version(),
        "platform": sys.platform,
        "profile": "linux-cpython-release" if sys.platform.startswith("linux") and not hasattr(sys, "gettotalrefcount") else "unsupported",
    },
}
print("@@SAGEJS_AUDIT_RUNTIME_JSON@@" + json.dumps(payload, sort_keys=True, separators=(",", ":")))
"""
    result = subprocess.run(
        [sys.executable, "-c", program],
        input=canonical(modules).encode(),
        stdout=subprocess.PIPE,
        check=True,
    )
    marker = b"@@SAGEJS_AUDIT_RUNTIME_JSON@@"
    position = result.stdout.rfind(marker)
    if position < 0:
        raise RuntimeError(
            "runtime namespace subprocess did not emit its result marker"
        )
    return json.loads(result.stdout[position + len(marker) :])


def binding_has_conditional_route(binding: dict[str, Any]) -> bool:
    """Return whether an origin or any star-import edge is conditional."""
    origin = binding["origin"]
    if not isinstance(origin.get("conditional"), bool) or not isinstance(
        origin.get("conditions"), list
    ):
        raise RuntimeError(
            "resolved export origin lacks conditional provenance: "
            + canonical_ascii(origin)
        )
    return origin["conditional"] or any(
        edge.get("conditional") for edge in binding["starImportPath"]
    )


def verify_nested_artifacts(root: Path, manifest: dict[str, Any]) -> None:
    for entry in manifest["artifacts"]:
        path = root / entry["name"]
        data = path.read_bytes()
        expected_bytes = entry.get("compressedBytes", entry.get("bytes"))
        expected_sha = entry.get("compressedSha256", entry.get("sha256"))
        if len(data) != expected_bytes or sha256(data) != expected_sha:
            raise RuntimeError(f"nested artifact receipt mismatch: {path}")
        if path.suffix == ".gz":
            plain = gzip.decompress(data)
            if (
                len(plain) != entry["uncompressedBytes"]
                or sha256(plain) != entry["uncompressedSha256"]
            ):
                raise RuntimeError(f"nested uncompressed receipt mismatch: {path}")
            if plain.count(b"\n") != entry["rows"]:
                raise RuntimeError(f"nested row count mismatch: {path}")


def extension(path: str) -> str:
    name = path.rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[-1].lower() if "." in name else "[no-extension]"


def classify(path: str, mode: str) -> str:
    ext = extension(path)
    name = path.rsplit("/", 1)[-1]
    if mode == "120000":
        return "symlink"
    if ext in {"gp", "gap", "g"}:
        return "vendored-provider"
    if "/ext_data/" in path or ext in {
        "json",
        "csv",
        "tsv",
        "db",
        "sqlite",
        "txt",
        "dat",
        "sobj",
    }:
        return "data"
    if ext in {"pyi", "pxd", "h", "hpp"}:
        return "declaration"
    if ext in {"py", "pyx", "pxi", "c", "cc", "cpp", "f", "f90", "rs"}:
        return "implementation"
    if name in {"meson.build", "Makefile"} or ext in {"m4", "in"}:
        return "build-only"
    if "/generated/" in path or "generated" in name:
        return "generated-code"
    return "unresolved"


def module_name(path: str) -> str | None:
    match = re.fullmatch(r"src/(sage/.*)\.(?:py|pyx|pyi|pxd|pxi)", path)
    if not match:
        return None
    return match.group(1).replace("/", ".").removesuffix(".__init__")


def opaque_symbol_id(row: dict[str, Any], ordinal: int) -> str:
    identity = {
        "kind": "documented-public-symbol",
        "name": row["name"],
        "objectType": row["objectType"],
        "documentedByModule": row.get("documentedByModule"),
        "signature": row.get("signature"),
        "nodeIds": row.get("nodeIds", []),
        "definitionLine": (row.get("autodocEvent") or {}).get("definitionLine"),
        "renderedSource": row.get("renderedSource"),
        "renderedSourceLine": row.get("renderedSourceLine"),
        "ordinal": ordinal,
    }
    return f"occ-symbol-{sha256(canonical(identity))[:24]}"


def gzip_bytes(data: bytes) -> bytes:
    compressed = bytearray(gzip.compress(data, compresslevel=9, mtime=0))
    compressed[9] = 255  # Normalize the gzip OS header byte across hosts.
    return bytes(compressed)


def scan_prompt_locations(
    entries: Iterable[dict[str, Any]], blob_map: dict[str, bytes]
) -> list[dict[str, Any]]:
    """Scan pinned blobs directly; generated doctest coverage is not an input."""
    result = []
    for source in entries:
        content = blob_map[source["gitObjectId"]]
        source_digest = sha256(content)
        for line_number, line in enumerate(
            content.decode(errors="replace").splitlines(), 1
        ):
            stripped = line.lstrip()
            if stripped.startswith("sage:"):
                language = "sage"
                body = stripped[5:].strip()
            elif stripped.startswith(">>> "):
                language = "python"
                body = stripped[4:].strip()
            else:
                continue
            result.append(
                {
                    "path": source["path"],
                    "line": line_number,
                    "language": language,
                    "body": body,
                    "sourceSha256": source_digest,
                }
            )
    return result


def write_shards(
    output: Path, stem: str, records: Iterable[dict[str, Any]]
) -> list[dict[str, Any]]:
    block = bytearray()
    rows = 0
    receipts = []

    def flush() -> None:
        nonlocal block, rows
        index = len(receipts)
        name = f"{stem}-{index:03d}.jsonl.gz"
        plain = bytes(block)
        compressed = gzip_bytes(plain)
        (output / name).write_bytes(compressed)
        receipts.append(
            {
                "name": name,
                "rows": rows,
                "bytes": len(compressed),
                "sha256": sha256(compressed),
                "compressedBytes": len(compressed),
                "compressedSha256": sha256(compressed),
                "uncompressedBytes": len(plain),
                "uncompressedSha256": sha256(plain),
            }
        )
        block = bytearray()
        rows = 0

    for record in records:
        line = (canonical(record) + "\n").encode()
        if block and len(block) + len(line) > SHARD_LIMIT:
            flush()
        block.extend(line)
        rows += 1
    if block or not receipts:
        flush()
    return receipts


def build(sage_source: Path, snapshot: Path, output: Path) -> dict[str, Any]:
    if run_git(sage_source, "rev-parse", f"{SAGE_COMMIT}^{{commit}}") != SAGE_COMMIT:
        raise RuntimeError(f"Sage repository does not contain {SAGE_COMMIT}")
    output.mkdir(parents=True, exist_ok=True)
    for path in output.iterdir():
        if path.is_file():
            path.unlink()

    taxonomy_path = snapshot.parent.parent / "taxonomy.json"
    taxonomy = read_json(taxonomy_path)
    portfolio_by_area = {area["id"]: area["portfolio"] for area in taxonomy["areas"]}

    root_manifest_path = snapshot / "manifest.json"
    root_manifest = read_json(root_manifest_path)
    if root_manifest.get("sageCommit") != SAGE_COMMIT:
        raise RuntimeError("root manifest Sage commit differs from the audit target")
    root_entries = {entry["name"]: entry for entry in root_manifest["artifacts"]}
    for name in [
        "public-export-candidates.jsonl",
        "public-symbol-candidates.jsonl",
        "documented-modules.jsonl",
        "public-export-runtime-validation.json",
        "reference-areas.jsonl",
        "source-files.jsonl",
        "package-manifests.jsonl",
    ]:
        entry = root_entries[name]
        data = (snapshot / name).read_bytes()
        if len(data) != entry["bytes"] or sha256(data) != entry["sha256"]:
            raise RuntimeError(f"root artifact receipt mismatch: {name}")
    prior_runtime_validation = read_json(
        snapshot / "public-export-runtime-validation.json"
    )["runtime"]
    if (
        prior_runtime_validation.get("sageVersion") != "10.9.post1"
        or prior_runtime_validation.get("sageCommit") != SAGE_COMMIT
        or prior_runtime_validation.get("profile") != "linux-cpython-release"
        or prior_runtime_validation.get("sourceIdentity")
        != {
            "approvedPrivateOnlyRootPatch": ["src/sage/all.py"],
            "byteIdenticalAllModules": 170,
        }
        or prior_runtime_validation.get("nameMismatches") != 0
        or prior_runtime_validation.get("runtimeValidatedModules") != 170
    ):
        raise RuntimeError("prior runtime export validation contract differs")

    sphinx_root = snapshot / "sphinx"
    sphinx_manifest_path = sphinx_root / "sphinx-manifest.json"
    sphinx_manifest = read_json(sphinx_manifest_path)
    if sphinx_manifest.get("sageCommit") != SAGE_COMMIT:
        raise RuntimeError("Sphinx manifest Sage commit differs from the audit target")
    expected_sphinx_environment = {
        "builder": "dummy",
        "python": "3.14.4",
        "sageAutodocCommit": SAGE_COMMIT,
        "sageAutodocSha256": "fb1ad5772cf4f6b88fa789f838c9a23fa9f9dee5dcd507f76de435553d42f6c5",
        "sageRuntime": "10.9.post1",
        "sphinx": "9.1.0",
    }
    if (
        sphinx_manifest.get("sphinx", {}).get("environment")
        != expected_sphinx_environment
    ):
        raise RuntimeError("Sphinx runtime/environment authority contract differs")
    expected_sphinx_authority = {
        "batching": "isolated-workers-with-recursive-crash-bisection",
        "definitionSource": "runtime-introspection-with-pinned-hash-comparison",
        "moduleDirectives": "authoritative-lexical-pinned-source",
        "pinnedSageObjects": "candidate-runtime-does-not-fully-match-pinned-source",
        "pythonDomainObjects": "authoritative-for-recorded-sphinx-runtime",
    }
    if sphinx_manifest.get("sphinx", {}).get("authority") != expected_sphinx_authority:
        raise RuntimeError("Sphinx evidence authority contract differs")
    verify_nested_artifacts(sphinx_root, sphinx_manifest)
    doctest_root = snapshot / "native-doctests"
    doctest_manifest_path = doctest_root / "native-doctest-summary.json"
    doctest_manifest = read_json(doctest_manifest_path)
    if doctest_manifest.get("sageCommit") != SAGE_COMMIT:
        raise RuntimeError(
            "native-doctest manifest Sage commit differs from the audit target"
        )
    verify_nested_artifacts(doctest_root, doctest_manifest)
    cluster_root = snapshot / "clusters"
    cluster_manifest_path = cluster_root / "manifest.json"
    cluster_manifest = read_json(cluster_manifest_path)
    if cluster_manifest.get("target", {}).get("sageCommit") != SAGE_COMMIT:
        raise RuntimeError("cluster manifest Sage commit differs from the audit target")
    verify_nested_artifacts(cluster_root, cluster_manifest)
    gap_review_root = snapshot / "public-symbol-accounting" / "gap-review"
    gap_review_manifest_path = gap_review_root / "manifest.json"
    gap_review_manifest = read_json(gap_review_manifest_path)
    if gap_review_manifest.get("sageCommit") != SAGE_COMMIT:
        raise RuntimeError(
            "public-symbol gap-review manifest Sage commit differs from the audit target"
        )
    if (
        gap_review_manifest.get("authority", {}).get("pinnedPublicSymbolAuthority")
        is not False
        or gap_review_manifest.get("authority", {}).get("allGapFactsRemainUnresolved")
        is not True
        or gap_review_manifest.get("gates", {}).get("allGapFactsReviewedExactlyOnce")
        is not True
        or gap_review_manifest.get("gates", {}).get("noGapHasPrimaryCluster")
        is not True
        or gap_review_manifest.get("gates", {}).get("noPublicSymbolPromotion")
        is not True
        or gap_review_manifest.get("artifacts", [{}])[0].get("name")
        != "reviewed-gap-assignments.jsonl.gz"
        or len(gap_review_manifest.get("artifacts", [])) != 1
    ):
        raise RuntimeError("public-symbol gap-review authority/gate contract differs")
    verify_nested_artifacts(gap_review_root, gap_review_manifest)

    source_tree = tree(sage_source, "src/sage")
    source_blobs = blobs(sage_source, (row["gitObjectId"] for row in source_tree))
    source_rows = []
    for row in source_tree:
        content = source_blobs[row["gitObjectId"]]
        source_rows.append(
            {
                "schemaVersion": 1,
                **row,
                "sha256": sha256(content),
                "extension": extension(row["path"]),
                "classification": classify(row["path"], row["gitMode"]),
                "classificationAuthority": "independent-explicit-rule-table-v1",
                "module": module_name(row["path"]),
            }
        )
    pinned_source_hashes = {row["path"]: row["sha256"] for row in source_rows}
    imported_module_hashes = doctest_manifest.get("importedModuleHashes")
    if not isinstance(imported_module_hashes, dict) or len(imported_module_hashes) != 5:
        raise RuntimeError("native-doctest parser module hash contract differs")
    independently_pinned_parser_hashes = {
        module: pinned_source_hashes.get(f"src/{module}")
        for module in sorted(imported_module_hashes)
    }
    if imported_module_hashes != independently_pinned_parser_hashes or any(
        value is None for value in independently_pinned_parser_hashes.values()
    ):
        raise RuntimeError(
            "native-doctest imported parser hashes differ from pinned Git blobs"
        )

    reference_tree = [
        row
        for row in tree(sage_source, "src/doc/en/reference")
        if row["path"].endswith(".rst")
    ]
    reference_blobs = blobs(sage_source, (row["gitObjectId"] for row in reference_tree))
    module_areas: dict[str, set[str]] = {}
    git_documented_links: list[dict[str, Any]] = []
    for row in reference_tree:
        area = row["path"].split("/")[4] if len(row["path"].split("/")) > 5 else None
        document_sha256 = sha256(reference_blobs[row["gitObjectId"]])
        for line_number, line in enumerate(
            reference_blobs[row["gitObjectId"]].decode(errors="replace").splitlines(), 1
        ):
            match = re.match(r"^\s+(sage[/\.][A-Za-z0-9_/.]+)", line) or re.match(
                r"^\.\. automodule::\s+(sage\.[A-Za-z0-9_.]+)", line
            )
            if match and area:
                module = match.group(1).replace("/", ".")
                module_areas.setdefault(module, set()).add(area)
                git_documented_links.append(
                    {
                        "schemaVersion": 1,
                        "module": module,
                        "documentationPath": row["path"],
                        "documentationLine": line_number,
                        "documentationSourceSha256": document_sha256,
                    }
                )
    counts: dict[str, int] = {}
    for areas in module_areas.values():
        for area in areas:
            counts[area] = counts.get(area, 0) + 1
    reference_root = next(
        row for row in reference_tree if row["path"] == "src/doc/en/reference/index.rst"
    )
    linked_areas = []
    for line in (
        reference_blobs[reference_root["gitObjectId"]]
        .decode(errors="replace")
        .splitlines()
    ):
        match = re.search(r":doc:`[^`]*<([^>/]+)/index>`", line)
        if match:
            linked_areas.append(match.group(1))
    area_indexes = {
        match.group(1): row
        for row in reference_tree
        if (
            match := re.fullmatch(
                r"src/doc/en/reference/([^/]+)/index\.rst", row["path"]
            )
        )
    }
    if len(linked_areas) != 78 or len(set(linked_areas)) != 78:
        raise RuntimeError(
            "pinned top-level reference index does not link exactly 78 unique areas"
        )
    if set(linked_areas) != set(area_indexes):
        raise RuntimeError(
            "top-level reference toctree and subarea indexes differ: "
            f"unlinked={sorted(set(area_indexes) - set(linked_areas))}, dangling={sorted(set(linked_areas) - set(area_indexes))}"
        )
    reference_rows = []
    for area in sorted(linked_areas):
        row = area_indexes[area]
        reference_rows.append(
            {
                "schemaVersion": 1,
                "id": area,
                "indexPath": row["path"],
                "indexGitObjectId": row["gitObjectId"],
                "indexSha256": sha256(reference_blobs[row["gitObjectId"]]),
                "portfolio": portfolio_by_area.get(area),
                "taxonomyOwnerStatus": "present"
                if area in portfolio_by_area
                else "missing",
                "topLevelReferenceIndexPath": reference_root["path"],
                "topLevelReferenceIndexSha256": sha256(
                    reference_blobs[reference_root["gitObjectId"]]
                ),
                "topLevelReferenceLinkStatus": "linked",
                "documentedModuleCount": counts.get(area, 0),
            }
        )
    generated_reference = read_jsonl(snapshot / "reference-areas.jsonl")

    def reference_projection(row: dict[str, Any]) -> tuple[Any, ...]:
        return (
            row["id"],
            row["portfolio"],
            row["indexPath"],
            row["documentedModuleCount"],
        )

    if [reference_projection(row) for row in reference_rows] != [
        reference_projection(row) for row in generated_reference
    ]:
        raise RuntimeError(
            "independent pinned-Git reference-area frame differs from generated frame"
        )

    generated_sources = read_jsonl(snapshot / "source-files.jsonl")

    def source_projection(row: dict[str, Any]) -> tuple[Any, ...]:
        return (
            row["path"],
            row["extension"],
            row["classification"],
            row["module"],
            row["bytes"],
            row["sha256"],
        )

    if [source_projection(row) for row in source_rows] != [
        source_projection(row) for row in generated_sources
    ]:
        raise RuntimeError(
            "independent pinned-Git source frame differs from generated frame"
        )

    module_directives = read_jsonl(
        sphinx_root / "documented-module-directives.jsonl.gz"
    )
    directive_by_module = {row["module"]: row for row in module_directives}
    documented_links = []
    source_by_path = {row["path"]: row for row in source_rows}
    for git_link in git_documented_links:
        directive = directive_by_module.get(git_link["module"])
        if not directive:
            documented_links.append(
                {
                    **git_link,
                    "sourcePath": None,
                    "sourceSha256": None,
                    "sourceResolution": "missing-sphinx-directive-record",
                    "sourceLinkStatus": "reason-coded-unresolved-source-link",
                }
            )
            continue
        candidate = directive["sourceCandidate"]
        resolved = source_by_path.get(candidate.get("path"))
        exact = bool(
            resolved
            and candidate.get("sha256") == resolved["sha256"]
            and candidate.get("resolution") == "unique-tracked-source-candidate"
        )
        documented_links.append(
            {
                **git_link,
                "sourcePath": candidate.get("path"),
                "sourceSha256": candidate.get("sha256"),
                "sourceResolution": candidate.get("resolution"),
                "sourceLinkStatus": "exact-pinned-git-blob"
                if exact
                else "reason-coded-unresolved-source-link",
            }
        )
    documented_links.sort(
        key=lambda row: (
            row["module"],
            row["documentationPath"],
            row["documentationLine"],
        )
    )
    generated_documented_links = {
        (row["module"], location["path"], location["line"])
        for row in read_jsonl(snapshot / "documented-modules.jsonl")
        for location in row["documentationLocations"]
    }
    independent_documented_links = {
        (row["module"], row["documentationPath"], row["documentationLine"])
        for row in documented_links
    }
    if independent_documented_links != generated_documented_links:
        raise RuntimeError(
            "independently parsed pinned RST module links differ from generated documented modules"
        )

    registrations = read_jsonl(
        sphinx_root / "documented-python-domain-registrations.jsonl.gz"
    )
    registration_keys = {(row["name"], row["objectType"]) for row in registrations}
    objects = read_jsonl(sphinx_root / "documented-python-domain-objects.jsonl.gz")
    public_symbols = []
    public_symbol_gaps = []
    symbol_occurrence_ids = []
    for ordinal, row in enumerate(objects):
        definition = (row.get("autodocEvent") or {}).get("definitionSource") or {}
        matches_pinned = definition.get("matchesPinnedSource")
        occurrence_id = opaque_symbol_id(row, ordinal)
        symbol_occurrence_ids.append(occurrence_id)
        public_symbols.append(
            {
                "schemaVersion": 1,
                "publicFactId": occurrence_id,
                "factKind": "runtime-object-occurrence",
                "occurrenceId": occurrence_id,
                "sourceRecordOrdinal": ordinal,
                "name": row["name"],
                "objectType": row["objectType"],
                "documentedByModule": row.get("documentedByModule"),
                "signature": row.get("signature"),
                "registrationStatus": (
                    "confirmed-in-recorded-runtime-python-domain"
                    if (row["name"], row["objectType"]) in registration_keys
                    else "missing-runtime-registration"
                ),
                "authorityScope": "recorded-sphinx-runtime-sage-10.9.post1",
                "pinnedDefinitionStatus": (
                    "byte-identical"
                    if matches_pinned is True
                    else "runtime-definition-differs-from-pinned"
                    if matches_pinned is False
                    else "pinned-definition-not-attributable"
                ),
                "pinnedDefinitionPath": definition.get("pinnedPathCandidate"),
                "pinnedDefinitionSha256": definition.get("pinnedSha256"),
                "generatedDocument": (row.get("directiveProvenance") or {}).get(
                    "generatedDocument"
                ),
            }
        )

        if matches_pinned is not True:
            autodoc = row.get("autodocEvent")
            definition = (autodoc or {}).get("definitionSource")
            if autodoc is None:
                gap_type = "runtime-signature-event-unavailable"
            elif definition is None:
                gap_type = "runtime-definition-source-unavailable"
            elif "matchesPinnedSource" not in definition:
                gap_type = "runtime-definition-outside-pinned-sage-tree"
            elif definition.get("runtimeSha256") and definition.get("pinnedSha256"):
                gap_type = "runtime-source-hash-mismatch"
            elif str(definition.get("pinnedPathCandidate", "")).endswith(".so"):
                gap_type = "runtime-binary-not-comparable-to-pinned-source"
            else:
                gap_type = "runtime-generated-package-file-without-pinned-source"
            public_symbol_gaps.append(
                {
                    "schemaVersion": 1,
                    "publicFactId": f"gap-runtime-provenance-{occurrence_id}",
                    "factKind": gap_type,
                    "authority": "runtime-only",
                    "name": row["name"],
                    "objectType": row["objectType"],
                    "module": row.get("documentedByModule"),
                    "relatedOccurrenceId": occurrence_id,
                    "reasonCode": gap_type,
                    "proposedDisposition": "unresolved",
                    "reviewStatus": "proposed-unreviewed",
                }
            )

    observed_names = {row["name"] for row in objects}
    for row in registrations:
        if row["objectType"] == "module" or row["name"] in observed_names:
            continue
        fact_id = (
            "gap-registration-"
            + sha256(canonical([row["name"], row["objectType"]]))[:24]
        )
        public_symbol_gaps.append(
            {
                "schemaVersion": 1,
                "publicFactId": fact_id,
                "factKind": "python-domain-registration-without-signature-occurrence",
                "authority": "runtime-only",
                "name": row["name"],
                "objectType": row["objectType"],
                "module": row.get("documentedByModule"),
                "reasonCode": "python-domain-registration-without-signature-occurrence",
                "proposedDisposition": "unresolved",
                "reviewStatus": "proposed-unreviewed",
            }
        )

    for worker in sphinx_manifest["sphinx"]["failedWorkers"]:
        fact_id = (
            "gap-worker-"
            + sha256(canonical([worker["module"], worker["moduleIndex"]]))[:24]
        )
        public_symbol_gaps.append(
            {
                "schemaVersion": 1,
                "publicFactId": fact_id,
                "factKind": "module-worker-crash",
                "authority": "runtime-only",
                "name": None,
                "objectType": None,
                "module": worker["module"],
                "reasonCode": "module-worker-crash",
                "proposedDisposition": "unresolved",
                "reviewStatus": "proposed-unreviewed",
                "failure": worker,
            }
        )
    for failure in sphinx_manifest["sphinx"]["warningEvidence"]["importFailures"]:
        fact_id = (
            "gap-import-"
            + sha256(
                canonical(
                    [
                        failure["documentedModule"],
                        failure["target"],
                        failure["kind"],
                        failure["failureIndex"],
                    ]
                )
            )[:24]
        )
        public_symbol_gaps.append(
            {
                "schemaVersion": 1,
                "publicFactId": fact_id,
                "factKind": "autodoc-import-target-unresolved",
                "authority": "runtime-only",
                "name": failure["target"],
                "objectType": failure["kind"],
                "module": failure["documentedModule"],
                "reasonCode": "autodoc-import-target-unresolved",
                "assertedPublicSymbol": False,
                "proposedDisposition": "unresolved",
                "reviewStatus": "proposed-unreviewed",
                "failure": failure,
            }
        )

    independent_static_identities = []
    independent_static_candidates = []
    for source in source_rows:
        if source["extension"] not in {"py", "pyx", "pyi", "pxd", "pxi"}:
            continue
        module = source["module"]
        content = source_blobs[source["gitObjectId"]].decode(errors="replace")
        for line_number, line in enumerate(content.splitlines(), 1):
            if not line or line[0].isspace():
                continue
            match = re.match(r"^(?:async\s+)?def\s+([A-Za-z][A-Za-z0-9_]*)\s*\(", line)
            kind = "function"
            if not match:
                match = re.match(r"^class\s+([A-Za-z][A-Za-z0-9_]*)\b", line)
                kind = "class"
            if not match:
                match = re.match(
                    r"^(?:cpdef|cdef)\s+(?:public\s+|api\s+)?(?:[^\s(]+\s+)+([A-Za-z][A-Za-z0-9_]*)\s*\(",
                    line,
                )
                kind = "cython-function"
            if not match or match.group(1).startswith("_"):
                continue
            name = f"{module}.{match.group(1)}" if module else match.group(1)
            independent_static_identities.append(
                (
                    source["path"],
                    line_number,
                    kind,
                    module,
                    match.group(1),
                    source["sha256"],
                )
            )
            independent_static_candidates.append(
                {
                    "path": source["path"],
                    "module": module,
                    "sourceSha256": source["sha256"],
                    "parser": "top-level-lexical-v1",
                    "name": match.group(1),
                    "kind": kind,
                    "line": line_number,
                    "qualifiedName": name,
                }
            )
            if name in observed_names:
                continue
            fact_id = (
                "gap-static-"
                + sha256(canonical([source["path"], line_number, name, kind]))[:24]
            )
            public_symbol_gaps.append(
                {
                    "schemaVersion": 1,
                    "publicFactId": fact_id,
                    "factKind": (
                        "static-public-candidate-outside-reference-frame"
                        if module not in directive_by_module
                        else "static-public-candidate-not-runtime-observed"
                    ),
                    "authority": "lexical-candidate",
                    "name": name,
                    "objectType": kind,
                    "module": module,
                    "sourcePath": source["path"],
                    "sourceLine": line_number,
                    "sourceSha256": source["sha256"],
                    "reasonCode": (
                        "static-public-candidate-outside-reference-frame"
                        if module not in directive_by_module
                        else "static-public-candidate-not-runtime-observed"
                    ),
                    "proposedDisposition": "unresolved",
                    "reviewStatus": "proposed-unreviewed",
                }
            )
    # Rebuild exact typed-gap cores from the independent inputs.  Matching the
    # published identity contract makes this disjoint independent frame
    # directly comparable without consuming generated accounting rows.
    independent_static_candidates.sort(
        key=lambda row: (
            row["path"],
            row["line"],
            row["kind"],
            row["module"],
            row["name"],
            row["sourceSha256"],
        )
    )
    for candidate_index, candidate in enumerate(independent_static_candidates):
        candidate["candidateIndex"] = candidate_index
    module_by_name = {row["module"]: row for row in module_directives}
    crash_modules = {
        row["module"] for row in sphinx_manifest["sphinx"]["failedWorkers"]
    }
    failure_modules = {
        row["documentedModule"]
        for row in sphinx_manifest["sphinx"]["warningEvidence"]["importFailures"]
    }
    exact_public_gaps = []
    for row in objects:
        event = row.get("autodocEvent")
        if event is None:
            gap_type = "runtime-signature-event-unavailable"
        else:
            definition = event.get("definitionSource")
            if definition is None:
                gap_type = "runtime-definition-source-unavailable"
            elif "matchesPinnedSource" not in definition:
                gap_type = "runtime-definition-outside-pinned-sage-tree"
            elif definition["matchesPinnedSource"] is True:
                continue
            elif "runtimeSha256" in definition and "pinnedSha256" in definition:
                gap_type = "runtime-source-hash-mismatch"
            elif str(definition.get("pinnedPathCandidate", "")).endswith(".so"):
                gap_type = "runtime-binary-not-comparable-to-pinned-source"
            else:
                gap_type = "runtime-generated-package-file-without-pinned-source"
        exact_public_gaps.append(
            {
                "factType": gap_type,
                "subjectKind": "runtime-occurrence",
                "module": row["documentedByModule"],
                "moduleIndex": int(
                    row["directiveProvenance"]["generatedDocument"].split("m")[-1]
                ),
                "generatedDocument": row["directiveProvenance"]["generatedDocument"],
                "authority": "runtime-only",
                "reason": gap_type,
                "subject": {
                    key: row[key]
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
        )
    for row in sphinx_manifest["sphinx"]["failedWorkers"]:
        exact_public_gaps.append(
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
    for row in sphinx_manifest["sphinx"]["warningEvidence"]["importFailures"]:
        exact_public_gaps.append(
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
    for candidate in independent_static_candidates:
        if candidate["qualifiedName"] in observed_names:
            continue
        if candidate["module"] not in module_by_name:
            fact_type = "static-public-candidate-outside-reference-frame"
            detail = "module-not-in-documented-module-directives"
        else:
            fact_type = "static-public-candidate-not-runtime-observed"
            if candidate["module"] in crash_modules:
                detail = "module-worker-crash"
            elif candidate["module"] in failure_modules:
                detail = "module-has-autodoc-import-failure"
            else:
                detail = "processed-no-exact-runtime-name-match"
        module_record = module_by_name.get(candidate["module"])
        exact_public_gaps.append(
            {
                "factType": fact_type,
                "subjectKind": "static-lexical-candidate",
                "module": candidate["module"],
                "moduleIndex": module_record["moduleIndex"] if module_record else None,
                "generatedDocument": f"modules/m{module_record['moduleIndex']:04d}"
                if module_record
                else None,
                "authority": "lexical-candidate",
                "reason": detail,
                "subject": candidate,
                "evidence": {"staticCandidateIndex": candidate["candidateIndex"]},
            }
        )
    for row in registrations:
        if row["objectType"] == "module" or row["name"] in observed_names:
            continue
        exact_public_gaps.append(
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
    exact_public_gaps.sort(
        key=lambda row: (
            row["factType"],
            row["moduleIndex"] if row["moduleIndex"] is not None else 2**31,
            canonical_ascii(row["subject"]),
            canonical_ascii(row),
        )
    )
    for gap_index, row in enumerate(exact_public_gaps):
        core = {**row, "schemaVersion": 1}
        gap_id = "gap-" + sha256(canonical_ascii(core))[:24]
        row.update(
            {
                "schemaVersion": 1,
                "gapIndex": gap_index,
                "gapId": gap_id,
                "semanticGapId": semantic_gap_id(row),
                "semanticGapIdentityVersion": SEMANTIC_GAP_IDENTITY_VERSION,
                "publicFactId": gap_id,
                "factKind": "public-symbol-gap",
                "clusterAssignmentStatus": "pending-unreviewed-proposal",
            }
        )
    public_symbol_gaps = exact_public_gaps
    semantic_gap_ids = [row["semanticGapId"] for row in public_symbol_gaps]
    semantic_gap_multiplicities: dict[str, int] = {}
    for value in semantic_gap_ids:
        semantic_gap_multiplicities[value] = (
            semantic_gap_multiplicities.get(value, 0) + 1
        )
    semantic_gap_multiplicity_histogram: dict[int, int] = {}
    for multiplicity in semantic_gap_multiplicities.values():
        semantic_gap_multiplicity_histogram[multiplicity] = (
            semantic_gap_multiplicity_histogram.get(multiplicity, 0) + 1
        )
    if len(
        semantic_gap_multiplicities
    ) != 15548 or semantic_gap_multiplicity_histogram != {
        1: 15158,
        2: 388,
        3: 2,
    }:
        raise RuntimeError(
            "subject-group public gap semantic multiplicities differ: "
            f"groups={len(semantic_gap_multiplicities)}, "
            f"histogram={semantic_gap_multiplicity_histogram}"
        )
    semantic_gap_group_by_id: dict[str, dict[str, Any]] = {}
    for gap in public_symbol_gaps:
        group_id = gap["semanticGapId"]
        identity = semantic_gap_preimage(gap)
        existing = semantic_gap_group_by_id.get(group_id)
        if existing is None:
            semantic_gap_group_by_id[group_id] = {
                "schemaVersion": 1,
                "semanticGapId": group_id,
                "semanticGapIdentityVersion": SEMANTIC_GAP_IDENTITY_VERSION,
                "factType": gap["factType"],
                "subjectKind": gap["subjectKind"],
                "semanticSubjectIdentity": identity,
                "multiplicity": 1,
            }
        else:
            if existing["semanticSubjectIdentity"] != identity:
                raise RuntimeError(f"semantic gap ID collision: {group_id}")
            existing["multiplicity"] += 1
    semantic_gap_groups = sorted(
        semantic_gap_group_by_id.values(), key=lambda row: row["semanticGapId"]
    )
    generated_static_identities = [
        (
            row["path"],
            symbol["line"],
            symbol["kind"],
            row["module"],
            symbol["name"],
            row["sourceSha256"],
        )
        for row in read_jsonl(snapshot / "public-symbol-candidates.jsonl")
        for symbol in row["symbols"]
    ]
    if sorted(independent_static_identities) != sorted(generated_static_identities):
        raise RuntimeError(
            "independent pinned-source public declarations differ from generated lexical candidates"
        )
    gap_counts: dict[str, int] = {}
    for gap in public_symbol_gaps:
        gap_counts[gap["factType"]] = gap_counts.get(gap["factType"], 0) + 1
    expected_gap_groups = {
        "module-worker-crash": 29,
        "autodoc-import-target-unresolved": 264,
        "static-public-candidate-outside-reference-frame": 1960,
        "static-public-candidate-not-runtime-observed": 1437,
        "python-domain-registration-without-signature-occurrence": 8,
    }
    for name, expected in expected_gap_groups.items():
        if gap_counts.get(name) != expected:
            raise RuntimeError(
                f"public gap count differs for {name}: {gap_counts.get(name)} != {expected}"
            )
    runtime_gap_count = sum(
        count for name, count in gap_counts.items() if name.startswith("runtime-")
    )
    if runtime_gap_count != 12242 or len(public_symbol_gaps) != 15940:
        raise RuntimeError(
            f"public gap accounting differs: runtime={runtime_gap_count}, total={len(public_symbol_gaps)}"
        )

    export_rows = read_jsonl(snapshot / "public-export-candidates.jsonl")
    independent_all_modules = sorted(
        module_name(row["path"])
        for row in source_tree
        if row["gitMode"] != "120000"
        and (row["path"] == "src/sage/all.py" or row["path"].endswith("/all.py"))
    )
    generated_all_modules = sorted(row["module"] for row in export_rows)
    if (
        len(independent_all_modules) != 171
        or independent_all_modules != generated_all_modules
    ):
        raise RuntimeError(
            "independent pinned-Git all.py module universe differs from generated export frame"
        )
    runtime_payload = runtime_exports(independent_all_modules)
    runtime_environment = runtime_payload["environment"]
    runtime_result = runtime_payload["modules"]
    if runtime_environment != {
        "sageVersion": "10.9.post1",
        "pythonVersion": "3.14.4",
        "platform": "linux",
        "profile": "linux-cpython-release",
    }:
        raise RuntimeError(
            f"unapproved namespace runtime environment: {runtime_environment}"
        )
    namespace_exports = []
    namespace_runtime_counts = {
        "independentlyRuntimeEnumerated": 0,
        "reasonCodedStaticFallback": 0,
    }
    for row in export_rows:
        pinned = source_by_path.get(row["path"])
        if not pinned or pinned["sha256"] != row["sha256"]:
            raise RuntimeError(
                f"export source is not the pinned Git blob: {row['module']}"
            )
        runtime = runtime_result[row["module"]]
        bindings_by_name = {
            binding["name"]: binding for binding in row["resolvedPublicBindings"]
        }
        if runtime["names"] is not None and set(runtime["names"]) != set(
            bindings_by_name
        ):
            raise RuntimeError(
                f"independent runtime namespace differs from static graph: {row['module']}"
            )
        names = (
            runtime["names"]
            if runtime["names"] is not None
            else sorted(bindings_by_name)
        )
        count_key = (
            "reasonCodedStaticFallback"
            if runtime["error"]
            else "independentlyRuntimeEnumerated"
        )
        namespace_runtime_counts[count_key] += len(names)
        for name in names:
            binding = bindings_by_name.get(name)
            if binding is None:
                raise RuntimeError(
                    f"runtime export omitted from static graph: {row['module']}.{name}"
                )
            namespace_exports.append(
                {
                    "schemaVersion": 1,
                    "publicFactId": "namespace-export-"
                    + sha256(canonical_ascii([row["module"], name]))[:24],
                    "factKind": "namespace-export",
                    "module": row["module"],
                    "name": name,
                    "sourcePath": row["path"],
                    "sourceSha256": row["sha256"],
                    "origin": binding["origin"],
                    "starImportPath": binding["starImportPath"],
                    "runtimeValidationStatus": (
                        "reason-coded-runtime-unavailable"
                        if runtime["error"]
                        else "independently-enumerated-runtime-name"
                    ),
                    "runtimeUnavailability": runtime["error"],
                    "runtimeProfile": "linux-cpython-release",
                    "risk": {
                        "conditionalRoute": binding_has_conditional_route(binding),
                        "originKind": binding["origin"]["kind"],
                        "lazy": binding["origin"]["kind"] == "lazy-import",
                        "runtimeStatus": (
                            "reason-coded-runtime-unavailable"
                            if runtime["error"]
                            else "independently-enumerated-runtime-name"
                        ),
                    },
                }
            )
    namespace_exports.sort(key=lambda row: (row["module"], row["name"]))
    if namespace_runtime_counts != {
        "independentlyRuntimeEnumerated": 4996,
        "reasonCodedStaticFallback": 6,
    }:
        raise RuntimeError(
            f"namespace runtime/fallback evidence split differs: {namespace_runtime_counts}"
        )
    if {row["module"] for row in namespace_exports if row["runtimeUnavailability"]} != {
        "sage.libs.eclib.all"
    }:
        raise RuntimeError(
            "namespace static fallback is not confined to sage.libs.eclib.all"
        )
    conditional_namespace_exports = {
        (row["module"], row["name"])
        for row in namespace_exports
        if row["risk"]["conditionalRoute"]
    }
    if conditional_namespace_exports != {
        ("sage.all", "alarm"),
        ("sage.all", "cancel_alarm"),
        ("sage.all", "deprecationWarning"),
    }:
        raise RuntimeError(
            "namespace conditional-route evidence differs: "
            f"{sorted(conditional_namespace_exports)}"
        )

    example_artifacts = sorted(
        (
            entry
            for entry in doctest_manifest["artifacts"]
            if entry["name"].startswith("native-doctest-examples-")
        ),
        key=lambda row: row["name"],
    )
    examples = []
    for artifact in example_artifacts:
        examples.extend(read_jsonl(doctest_root / artifact["name"]))
    examples_by_location = {
        (row["path"], row["line"], row["language"]): row for row in examples
    }
    prompt_examples = []
    prompt_discrepancies = []
    eligible_suffixes = (
        ".py",
        ".pyx",
        ".pxd",
        ".pxi",
        ".rst",
        ".rst.txt",
        ".sage",
        ".spyx",
        ".tex",
    )
    eligible_tree = [
        row
        for row in tree(sage_source, "src")
        if row["gitMode"] != "120000" and row["path"].endswith(eligible_suffixes)
    ]
    if len(eligible_tree) != 4308:
        raise RuntimeError(
            f"independent prompt scan eligible Git frame differs: {len(eligible_tree)}"
        )
    eligible_blobs = blobs(sage_source, (row["gitObjectId"] for row in eligible_tree))
    for prompt in scan_prompt_locations(eligible_tree, eligible_blobs):
        language = prompt["language"]
        body = prompt["body"]
        identity = (prompt["path"], prompt["line"], language)
        example = examples_by_location.get(identity)
        source_extension = (
            "rst.txt"
            if prompt["path"].endswith(".rst.txt")
            else prompt["path"].rsplit(".", 1)[-1]
            if "." in prompt["path"].rsplit("/", 1)[-1]
            else "[no-extension]"
        )
        base = {
            "schemaVersion": 1,
            "path": prompt["path"],
            "line": prompt["line"],
            "language": language,
            "sourceSha256": prompt["sourceSha256"],
        }
        if example:
            prompt_examples.append(
                {
                    **base,
                    "id": example["id"],
                    "scanStatus": "independent-pinned-git-prompt-and-native-example",
                    "nativeDisposition": example["nativeDisposition"],
                    "nativeMetadata": {
                        "endLine": example["endLine"],
                        "exceptionMessage": example["exceptionMessage"],
                        "markers": example["markers"],
                        "nativeOptionalTags": example["nativeOptionalTags"],
                        "nativeProbedTags": example["nativeProbedTags"],
                        "sourceSha256": example["sourceSha256"],
                        "logicalSourceSha256": example["logicalSourceSha256"],
                        "stdlibOptions": example["stdlibOptions"],
                        "tags": example["tags"],
                        "tolerance": example["tolerance"],
                    },
                    "risk": {
                        "sourceExtension": source_extension,
                        "hasContinuation": len(example["rawPromptLines"]) > 1,
                        "toleranceKind": example["tolerance"]["kind"],
                        "hasException": example["exceptionMessage"] is not None,
                        "hasOptionalTags": bool(example["nativeOptionalTags"]),
                        "random": bool(
                            example["markers"]["random"]
                            or example["tolerance"]["random"]
                        ),
                        "longTime": example["markers"]["longTime"],
                        "nativeDisposition": example["nativeDisposition"],
                        "language": language,
                    },
                }
            )
            continue
        if language == "python":
            reason = "independent-python-prompt-not-native-example"
        elif body.startswith("#") and re.match(
            r"(?:optional|needs\b|not tested\b|not implemented\b|known bug\b|long time\b)",
            body[1:].strip().lower(),
        ):
            reason = "independent-marker-comment-prompt"
        elif body.startswith("#"):
            reason = "independent-comment-only-prompt"
        else:
            reason = "independent-unparsed-noncomment-prompt"
        prompt_discrepancies.append(
            {
                **base,
                "reasonCode": reason,
                "risk": {
                    "sourceExtension": source_extension,
                    "hasContinuation": False,
                    "toleranceKind": "not-native-example",
                    "hasException": False,
                    "hasOptionalTags": False,
                    "random": False,
                    "longTime": False,
                    "nativeDisposition": "typed-discrepancy",
                    "language": language,
                },
            }
        )
    prompt_examples.sort(key=lambda row: (row["path"], row["line"], row["language"]))
    prompt_discrepancies.sort(
        key=lambda row: (row["path"], row["line"], row["language"], row["reasonCode"])
    )
    doctest_prompt_union = sorted(
        [*prompt_examples, *prompt_discrepancies],
        key=lambda row: (row["path"], row["line"], row["language"]),
    )
    prompt_identities = [
        (row["path"], row["line"], row["language"]) for row in doctest_prompt_union
    ]
    if len(doctest_prompt_union) != 455291 or len(set(prompt_identities)) != len(
        prompt_identities
    ):
        raise RuntimeError("doctest prompt union count or identity uniqueness differs")
    prompt_discrepancy_counts: dict[str, int] = {}
    for row in prompt_discrepancies:
        prompt_discrepancy_counts[row["reasonCode"]] = (
            prompt_discrepancy_counts.get(row["reasonCode"], 0) + 1
        )
    if prompt_discrepancy_counts != {
        "independent-comment-only-prompt": 317,
        "independent-marker-comment-prompt": 4660,
        "independent-unparsed-noncomment-prompt": 1486,
    }:
        raise RuntimeError(
            f"independent prompt discrepancy partition differs: {prompt_discrepancy_counts}"
        )

    package_tree = tree(sage_source, "build/pkgs")
    type_entries = [
        row
        for row in package_tree
        if re.fullmatch(r"build/pkgs/[^/]+/type", row["path"])
    ]
    type_blobs = blobs(sage_source, (row["gitObjectId"] for row in type_entries))
    packages = [
        {
            "schemaVersion": 1,
            "name": row["path"].split("/")[2],
            "packageRoot": "/".join(row["path"].split("/")[:3]),
            "type": type_blobs[row["gitObjectId"]].decode().strip(),
            "typePath": row["path"],
            "typeGitObjectId": row["gitObjectId"],
            "typeSha256": sha256(type_blobs[row["gitObjectId"]]),
        }
        for row in type_entries
    ]
    generated_packages = read_jsonl(snapshot / "package-manifests.jsonl")
    generated_package_projection = sorted(
        (row["name"], row["packageRoot"], row["declared"]["type"])
        for row in generated_packages
    )
    independent_package_projection = sorted(
        (row["name"], row["packageRoot"], row["type"]) for row in packages
    )
    if independent_package_projection != generated_package_projection:
        raise RuntimeError(
            "independent pinned-Git package directory/type frame differs from generated package frame"
        )

    assignment_artifacts = sorted(
        (
            entry
            for entry in cluster_manifest["artifacts"]
            if entry["name"].startswith("reviewed-assignments-")
        ),
        key=lambda row: row["name"],
    )
    assignments = {}
    for artifact in assignment_artifacts:
        for row in read_jsonl(cluster_root / artifact["name"]):
            if row["occurrenceId"] in assignments:
                raise RuntimeError(
                    f"duplicate reviewed assignment: {row['occurrenceId']}"
                )
            assignments[row["occurrenceId"]] = row
    input_artifacts = sorted(
        (
            entry
            for entry in cluster_manifest["artifacts"]
            if entry["name"].startswith("input-occurrences-")
        ),
        key=lambda row: row["name"],
    )
    input_occurrences = {}
    for artifact in input_artifacts:
        for row in read_jsonl(cluster_root / artifact["name"]):
            if row["id"] in input_occurrences:
                raise RuntimeError(f"duplicate input occurrence: {row['id']}")
            input_occurrences[row["id"]] = row
    fact_kinds = {
        occurrence_id: "documented-public-symbol"
        for occurrence_id in symbol_occurrence_ids
    }
    fact_kinds.update({row["id"]: "native-doctest" for row in examples})
    if set(fact_kinds) != set(input_occurrences):
        raise RuntimeError(
            "independently reconstructed observed occurrence IDs differ from cluster input: "
            f"missing={len(set(input_occurrences) - set(fact_kinds))}, extra={len(set(fact_kinds) - set(input_occurrences))}"
        )

    reviewed_cluster_artifacts = sorted(
        (
            entry
            for entry in cluster_manifest["artifacts"]
            if entry["name"].startswith("reviewed-clusters-")
        ),
        key=lambda row: row["name"],
    )
    reviewed_clusters = {}
    for artifact in reviewed_cluster_artifacts:
        for row in read_jsonl(cluster_root / artifact["name"]):
            reviewed_clusters[row["id"]] = row
    scc_artifacts = sorted(
        (
            entry
            for entry in cluster_manifest["artifacts"]
            if entry["name"].startswith("dependency-sccs-")
        ),
        key=lambda row: row["name"],
    )
    cluster_scc = {}
    for artifact in scc_artifacts:
        for row in read_jsonl(cluster_root / artifact["name"]):
            for cluster_id in row["memberClusterIds"]:
                cluster_scc[cluster_id] = row

    cluster_metadata = {}
    for cluster_id, cluster in reviewed_clusters.items():
        operation_count = len(cluster["operationIds"])
        size_class = (
            "small-exception"
            if operation_count < 5
            else "large-exception"
            if operation_count > 30
            else "target-5-to-30"
        )
        reference_areas = sorted(
            {
                match.group(1)
                for occurrence_id in cluster["occurrenceIds"]
                if (
                    match := re.match(
                        r"^src/doc/en/reference/([^/]+)/",
                        input_occurrences[occurrence_id].get("path", ""),
                    )
                )
            }
        )
        scc = cluster_scc.get(cluster_id)
        if scc is None:
            raise RuntimeError(f"reviewed cluster lacks SCC: {cluster_id}")
        cluster_metadata[cluster_id] = {
            "clusterOperationCount": operation_count,
            "clusterOccurrenceCount": len(cluster["occurrenceIds"]),
            "clusterSizeClass": size_class,
            "clusterSizeException": size_class != "target-5-to-30",
            "portfolioId": cluster["portfolioId"],
            "referenceAreas": reference_areas,
            "crossReferenceArea": len(reference_areas) > 1,
            "sccId": scc["id"],
            "sccMemberCount": scc["memberCount"],
            "sccCyclicSerialBlocker": scc["cyclicSerialBlocker"],
            "scheduleLayer": scc["scheduleLayer"],
        }
    missing_reviewed_assignments = set(fact_kinds) - set(assignments)
    orphan_reviewed_assignments = set(assignments) - set(fact_kinds)
    if missing_reviewed_assignments or orphan_reviewed_assignments:
        raise RuntimeError(
            "reviewed cluster assignments do not exactly cover independently "
            "reconstructed facts: "
            f"missing={len(missing_reviewed_assignments)}, "
            f"orphan={len(orphan_reviewed_assignments)}"
        )
    all_occurrence_ids = sorted(fact_kinds)
    cluster_assignments = []
    for occurrence_id in all_occurrence_ids:
        assignment = assignments.get(occurrence_id)
        fact_kind = fact_kinds.get(occurrence_id)
        metadata = (
            cluster_metadata.get(assignment.get("primaryClusterId"))
            if assignment
            else None
        )
        if assignment and assignment.get("disposition") == "unresolved":
            metadata = {
                "clusterOperationCount": None,
                "clusterOccurrenceCount": None,
                "clusterSizeClass": "unresolved-no-cluster",
                "clusterSizeException": None,
                "portfolioId": None,
                "referenceAreas": [],
                "crossReferenceArea": False,
                "sccId": None,
                "sccMemberCount": None,
                "sccCyclicSerialBlocker": None,
                "scheduleLayer": None,
                "unresolvedReasonCode": assignment.get("reasonCode"),
            }
        cluster_assignments.append(
            {
                "schemaVersion": 1,
                "id": occurrence_id,
                "accountingId": occurrence_id,
                "factId": occurrence_id,
                "snapshotFactId": occurrence_id,
                "accountingKind": "reviewed-cluster-occurrence-assignment",
                "factKind": fact_kind,
                "disposition": assignment.get("disposition") if assignment else None,
                "primaryClusterId": assignment.get("primaryClusterId")
                if assignment
                else None,
                "reasonCode": assignment.get("reasonCode") if assignment else None,
                "reviewRevision": assignment.get("reviewRevision")
                if assignment
                else None,
                "sourcePath": input_occurrences.get(occurrence_id, {}).get("path"),
                "risk": metadata,
            }
        )

    reviewed_gap_artifact = gap_review_manifest["artifacts"][0]
    reviewed_gap_assignments = read_jsonl(
        gap_review_root / reviewed_gap_artifact["name"]
    )
    reviewed_gap_by_id = {row["gapId"]: row for row in reviewed_gap_assignments}
    independent_gap_by_id = {row["gapId"]: row for row in public_symbol_gaps}
    if len(reviewed_gap_by_id) != 15940 or set(reviewed_gap_by_id) != set(
        independent_gap_by_id
    ):
        raise RuntimeError(
            "independently derived public gaps differ from reviewed gap assignment identities"
        )
    reviewed_semantic_multiset = sorted(
        row["semanticGapId"] for row in reviewed_gap_assignments
    )
    if reviewed_semantic_multiset != sorted(semantic_gap_ids):
        raise RuntimeError(
            "independent and reviewed public gaps differ in semantic grouping"
        )
    for gap_id in sorted(independent_gap_by_id):
        gap = independent_gap_by_id[gap_id]
        assignment = reviewed_gap_by_id[gap_id]
        if (
            assignment["clusterAssignmentStatus"] != "unresolved-evidence-gap"
            or assignment["primaryClusterId"] is not None
            or assignment["gapReasonCode"] != gap["factType"]
            or assignment["gapResolutionStatus"] != "unresolved"
            or assignment["resolvesCompatibilityGap"] is not False
            or assignment["promotesToPinnedSourceAuthority"] is not False
            or assignment["promotesToPublicSymbol"] is not False
            or assignment["semanticGapId"] != gap["semanticGapId"]
        ):
            raise RuntimeError(
                "reviewed public gap assignment is not unresolved and "
                f"type-preserving: {gap_id}"
            )
        cluster_assignments.append(
            {
                "schemaVersion": 1,
                "id": gap_id,
                "accountingId": gap_id,
                "factId": gap_id,
                "snapshotFactId": gap_id,
                "accountingKind": "reviewed-public-symbol-gap-assignment",
                "semanticGapId": gap["semanticGapId"],
                "semanticGapIdentityVersion": SEMANTIC_GAP_IDENTITY_VERSION,
                "factKind": "public-symbol-gap",
                "disposition": "unresolved",
                "primaryClusterId": None,
                "reasonCode": assignment["gapReasonCode"],
                "reviewRevision": assignment["review"]["reviewRevision"],
                "sourcePath": gap.get("subject", {}).get("path"),
                "risk": {
                    "clusterOperationCount": None,
                    "clusterOccurrenceCount": None,
                    "clusterSizeClass": "reviewed-evidence-gap",
                    "clusterSizeException": None,
                    "portfolioId": None,
                    "referenceAreas": [],
                    "crossReferenceArea": False,
                    "sccId": None,
                    "sccMemberCount": None,
                    "sccCyclicSerialBlocker": None,
                    "scheduleLayer": None,
                    "unresolvedReasonCode": assignment["gapReasonCode"],
                    "gapFactType": gap["factType"],
                },
            }
        )
    cluster_assignments.sort(key=lambda row: row["accountingId"])
    if len(cluster_assignments) != 508625:
        raise RuntimeError(
            f"final occurrence/gap assignment universe differs: {len(cluster_assignments)}"
        )

    public_surface_union = sorted(
        [*public_symbols, *public_symbol_gaps, *namespace_exports],
        key=lambda row: row["publicFactId"],
    )
    if (
        len(public_surface_union) != 64799
        or len({row["publicFactId"] for row in public_surface_union}) != 64799
    ):
        raise RuntimeError("public-surface union count or identity uniqueness differs")

    artifact_groups = [
        ("reference-areas-git", reference_rows),
        ("documented-module-links-sphinx", documented_links),
        ("source-files-git", source_rows),
        ("public-symbol-facts-sphinx-runtime", public_symbols),
        ("public-symbol-gap-facts", public_symbol_gaps),
        ("semantic-gap-groups", semantic_gap_groups),
        ("namespace-export-facts-pinned-source", namespace_exports),
        ("public-surface-union", public_surface_union),
        ("doctest-prompt-examples", prompt_examples),
        ("doctest-prompt-discrepancies", prompt_discrepancies),
        ("doctest-prompt-union", doctest_prompt_union),
        ("packages-git", packages),
        ("cluster-assignment-reconciliation", cluster_assignments),
    ]
    artifacts = []
    counts = {}
    for stem, records in artifact_groups:
        counts[stem] = len(records)
        artifacts.extend(write_shards(output, stem, records))
    counts.update(
        {
            "publicSurfaceRuntimeOccurrences": len(public_symbols),
            "publicSurfaceTypedGaps": len(public_symbol_gaps),
            "publicSurfaceSemanticGapGroups": len(semantic_gap_groups),
            "publicSurfaceNamespaceAliases": len(namespace_exports),
            "publicSurfaceTotal": len(public_surface_union),
            "doctestPromptNativeExamples": len(prompt_examples),
            "doctestPromptTypedDiscrepancies": len(prompt_discrepancies),
            "doctestPromptTotal": len(doctest_prompt_union),
            "clusterAssignmentsTotal": 508625,
            "clusterAssignmentsObservedOccurrences": len(fact_kinds),
            "clusterAssignmentsReviewedGaps": len(public_symbol_gaps),
            "clusterAssignmentsPrimary": sum(
                row["disposition"] == "assigned" for row in cluster_assignments
            ),
            "clusterAssignmentsUnresolved": sum(
                row["disposition"] == "unresolved" for row in cluster_assignments
            ),
            "clusterAssignmentsUnreviewed": sum(
                row["disposition"] not in {"assigned", "unresolved"}
                for row in cluster_assignments
            ),
            "clusterAssignmentOrphans": 0,
            "namespaceExportsExcludedFromSemanticClustering": len(namespace_exports),
        }
    )
    artifacts.sort(key=lambda row: row["name"])

    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "generatorVersion": GENERATOR_VERSION,
        "artifactKind": "m1-independent-audit-frames",
        "target": {"sageVersion": "10.9", "sageCommit": SAGE_COMMIT},
        "generator": file_receipt(
            Path(__file__).resolve(),
            "docs/sage-compatibility/m1-audit/independent-frames/generate.py",
        ),
        "authority": {
            "pinnedGitFrames": "exact-pinned-git-tree-and-blob-content",
            "moduleDirectives": "authoritative-independently-parsed-lexical-pinned-source",
            "publicSymbols": "recorded-runtime-occurrences-plus-explicit-incomplete-pinned-source-gap-frame",
            "namespaceExports": "4996-independently-runtime-enumerated-plus-6-reason-coded-eclib-static-fallback",
            "doctests": "independent-prompt-location-frame-reconciled-to-native-parser",
            "clusterAssignments": "independently-reconstructed-fact-identities-joined-to-explicit-review",
        },
        "clusterUniverse": {
            "includedObservedOccurrences": 492685,
            "includedReviewedPublicGaps": 15940,
            "excludedNamespaceExports": 5002,
            "namespaceExportExclusionReason": "alias-and-provenance-facts-are-audited-as-public-surface-but-are-not-independent-capability-occurrences",
        },
        "semanticGapIdentity": {
            "version": SEMANTIC_GAP_IDENTITY_VERSION,
            "snapshotGapJoinField": "gapId",
            "normalizedAccountingJoinField": "accountingId",
            "semanticGroupField": "semanticGapId",
            "cardinality": "repeatable-group-identity-not-a-row-primary-key",
            "semanticGapFacts": len(public_symbol_gaps),
            "semanticGapGroups": len(semantic_gap_groups),
            "semanticGapMultiplicityHistogram": {
                str(multiplicity): groups
                for multiplicity, groups in sorted(
                    semantic_gap_multiplicity_histogram.items()
                )
            },
        },
        "normalizedAssignmentSchema": {
            "commonFields": [
                "schemaVersion",
                "accountingId",
                "factId",
                "snapshotFactId",
                "accountingKind",
                "factKind",
                "disposition",
                "primaryClusterId",
                "reasonCode",
                "reviewRevision",
                "sourcePath",
            ],
            "gapFields": [
                "semanticGapId",
                "semanticGapIdentityVersion",
            ],
            "independentAuditExtension": "risk",
        },
        "typedDiscrepancyPolicy": {
            "publicSymbols": sorted(gap_counts),
            "namespaceExports": ["reason-coded-runtime-unavailable"],
            "doctests": prompt_discrepancy_counts,
            "clusterAssignments": {
                "exact-one-reviewed-assignment": 492685,
                "reviewed-unresolved-evidence-gap": 15940,
                "existingReviewedUnresolvedOccurrences": 4066,
                "reviewedGapUnresolvedOccurrences": 15940,
            },
        },
        "inputs": {
            "taxonomy": file_receipt(
                taxonomy_path, "docs/sage-compatibility/taxonomy.json"
            ),
            "rootArtifacts": {
                name: {
                    "path": f"docs/sage-compatibility/generated/sage-10.9/{name}",
                    "rows": root_entries[name]["rows"],
                    "bytes": root_entries[name]["bytes"],
                    "sha256": root_entries[name]["sha256"],
                }
                for name in sorted(
                    [
                        "public-export-candidates.jsonl",
                        "public-symbol-candidates.jsonl",
                        "documented-modules.jsonl",
                        "public-export-runtime-validation.json",
                        "reference-areas.jsonl",
                        "source-files.jsonl",
                        "package-manifests.jsonl",
                    ]
                )
            },
            "sphinxManifest": file_receipt(
                sphinx_manifest_path,
                "docs/sage-compatibility/generated/sage-10.9/sphinx/sphinx-manifest.json",
            ),
            "nativeDoctestManifest": file_receipt(
                doctest_manifest_path,
                "docs/sage-compatibility/generated/sage-10.9/native-doctests/native-doctest-summary.json",
            ),
            "clusterManifest": file_receipt(
                cluster_manifest_path,
                "docs/sage-compatibility/generated/sage-10.9/clusters/manifest.json",
            ),
            "gapReviewManifest": file_receipt(
                gap_review_manifest_path,
                "docs/sage-compatibility/generated/sage-10.9/public-symbol-accounting/gap-review/manifest.json",
            ),
            "gapReviewAssignments": file_receipt(
                gap_review_root / reviewed_gap_artifact["name"],
                "docs/sage-compatibility/generated/sage-10.9/public-symbol-accounting/gap-review/"
                + reviewed_gap_artifact["name"],
                reviewed_gap_artifact["rows"],
            ),
        },
        "outputCompression": {
            "algorithm": "gzip",
            "level": 9,
            "mtime": 0,
            "headerFilename": "",
            "shardMaxUncompressedBytes": SHARD_LIMIT,
        },
        "runtimeEnvironment": runtime_environment,
        "namespaceRuntimeEvidence": namespace_runtime_counts,
        "namespaceConditionalRouteEvidence": {
            "conditional": len(conditional_namespace_exports),
            "unconditional": len(namespace_exports)
            - len(conditional_namespace_exports),
        },
        "independentPromptScan": {
            "source": "pinned-git-regular-blobs",
            "eligibleTrackedFiles": len(eligible_tree),
            "eligibleSuffixes": list(eligible_suffixes),
            "sagePromptRule": "line.lstrip().startswith('sage:')",
            "pythonPromptRule": "line.lstrip().startswith('>>> ')",
            "generatedCoverageArtifactsConsumed": False,
        },
        "counts": counts,
        "gates": {
            "pinnedPublicSymbolAuthority": False,
            "publicSymbolGapAccountingExact": len(public_symbol_gaps) == 15940,
            "publicSymbolSemanticGapMultiplicityExact": (
                len(semantic_gap_groups) == 15548
                and sum(row["multiplicity"] for row in semantic_gap_groups) == 15940
            ),
            "publicSurfaceUnionExact": len(public_surface_union) == 64799,
            "publicSurfaceBreakdownExact": (
                len(public_symbols) == 43857
                and len(public_symbol_gaps) == 15940
                and len(namespace_exports) == 5002
            ),
            "referenceOwnersComplete": all(
                row["taxonomyOwnerStatus"] == "present" for row in reference_rows
            ),
            "documentedSourceLinksExact": all(
                row["sourceLinkStatus"] == "exact-pinned-git-blob"
                for row in documented_links
            ),
            "publicSymbolsRegistered": all(
                row["registrationStatus"].startswith("confirmed")
                for row in public_symbols
            ),
            "doctestPromptExamplesExact": len(prompt_examples)
            == len(examples)
            == len(examples_by_location),
            "doctestPromptUnionExact": len(doctest_prompt_union) == 455291,
            "doctestPromptBreakdownExact": (
                len(prompt_examples) == 448828 and len(prompt_discrepancies) == 6463
            ),
            "packageDirectoryFrameExact": len(packages) == len(generated_packages),
            "clusterAssignmentsExact": (
                len(cluster_assignments) == 508625
                and len({row["accountingId"] for row in cluster_assignments}) == 508625
            ),
            "clusterAssignmentReconciliationClosed": (
                counts["clusterAssignmentsPrimary"] == 488619
                and counts["clusterAssignmentsUnresolved"] == 20006
                and counts["clusterAssignmentsUnreviewed"] == 0
                and counts["clusterAssignmentOrphans"] == 0
            ),
            "namespaceExportSemanticExclusionExact": (
                counts["namespaceExportsExcludedFromSemanticClustering"] == 5002
            ),
        },
        "artifacts": artifacts,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )
    return manifest


def main() -> None:
    here = Path(__file__).resolve().parent
    compatibility = here.parent.parent
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-source", required=True, type=Path)
    parser.add_argument(
        "--snapshot", type=Path, default=compatibility / "generated" / "sage-10.9"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=compatibility / "generated" / "sage-10.9" / "audit-frames",
    )
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()
    if arguments.check:
        with tempfile.TemporaryDirectory(prefix="sagejs-m1-audit-frames-") as temporary:
            candidate = Path(temporary)
            build(
                arguments.sage_source.resolve(), arguments.snapshot.resolve(), candidate
            )
            expected = sorted(
                path.name for path in arguments.output.iterdir() if path.is_file()
            )
            actual = sorted(path.name for path in candidate.iterdir() if path.is_file())
            if expected != actual:
                raise RuntimeError(
                    f"generated artifact names drift: expected {expected}, got {actual}"
                )
            for name in expected:
                if (arguments.output / name).read_bytes() != (
                    candidate / name
                ).read_bytes():
                    raise RuntimeError(f"generated artifact bytes drift: {name}")
        print("independent M1 audit frames are byte-identical")
    else:
        build(
            arguments.sage_source.resolve(),
            arguments.snapshot.resolve(),
            arguments.output.resolve(),
        )


if __name__ == "__main__":
    main()
