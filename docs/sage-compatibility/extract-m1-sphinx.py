#!/usr/bin/env python3
"""Extract documented Python-domain objects from Sage's reference manual.

The reference manual lists modules in hand-written ``.rst`` toctrees.  Sage's
documentation builder turns each listed module into an ``automodule`` directive
with ``members`` and ``undoc-members`` enabled.  This helper reproduces only
that autodoc/domain pass with Sphinx's dummy builder; it does not render HTML.

Records emitted in ``sphinx`` mode are authoritative for the explicitly
recorded Sphinx, Sage runtime, and pinned ``sage_autodoc`` inputs.  They are not
silently treated as authoritative for the pinned Sage source if the imported
runtime differs from it.  ``directives`` mode performs no imports and emits
only the authoritative lexical module directives and their source locations.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import hashlib
import importlib
import importlib.metadata
import inspect
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from collections import defaultdict
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any


EXPECTED_SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
EXPECTED_MODULE_COUNT = 2361
SCHEMA_VERSION = 1


def fail(message: str) -> None:
    raise SystemExit(message)


def git(source: Path, *arguments: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(source), *arguments], text=True
    ).strip()


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def json_key(value: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(value.get(key, "")) for key in ("name", "objectType", "signature"))


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def record_key(value: dict[str, Any]) -> tuple[tuple[str, ...], str]:
    return json_key(value), canonical_json(value)


def validate_source(source: Path) -> None:
    if git(source, "rev-parse", "HEAD") != EXPECTED_SAGE_COMMIT:
        fail(f"Sage source must be at {EXPECTED_SAGE_COMMIT}")
    if git(source, "status", "--porcelain"):
        fail("Sage source checkout must be clean")


MODULE_LINE = re.compile(r"^\s+(sage[/\.][A-Za-z0-9_/.]+)\s*$")
AUTOMODULE_LINE = re.compile(r"^\.\. automodule::\s+(sage\.[A-Za-z0-9_.]+)\s*$")


def documented_modules(source: Path) -> list[dict[str, Any]]:
    root = source / "src/doc/en/reference"
    by_module: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in sorted(root.rglob("*.rst")):
        content = path.read_bytes()
        relative = path.relative_to(source).as_posix()
        digest = sha256(content)
        for line_number, line in enumerate(content.decode("utf-8").splitlines(), 1):
            match = MODULE_LINE.match(line) or AUTOMODULE_LINE.match(line)
            if not match:
                continue
            module = match.group(1).replace("/", ".")
            by_module[module].append(
                {"path": relative, "line": line_number, "sourceSha256": digest}
            )
    result = [
        {
            "moduleIndex": index,
            "module": module,
            "documentationLocations": locations,
        }
        for index, (module, locations) in enumerate(sorted(by_module.items()))
    ]
    if len(result) != EXPECTED_MODULE_COUNT:
        fail(
            f"expected {EXPECTED_MODULE_COUNT} documented modules, found {len(result)}"
        )
    return result


def source_candidates(
    source: Path, modules: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Resolve module source paths without importing them.

    These paths are lexical candidates.  Namespace packages, generated modules,
    and extension-only modules deliberately remain unresolved.
    """

    result: dict[str, dict[str, Any]] = {}
    for record in modules:
        module = record["module"]
        stem = source / "src" / Path(*module.split("."))
        implementations = [
            path
            for path in (
                stem.with_suffix(".py"),
                stem.with_suffix(".pyx"),
                stem / "__init__.py",
            )
            if path.is_file()
        ]
        declarations = [path for path in (stem.with_suffix(".pyi"),) if path.is_file()]
        if len(implementations) == 1:
            path = implementations[0]
            content = path.read_bytes()
            result[module] = {
                "path": path.relative_to(source).as_posix(),
                "sha256": sha256(content),
                "declarationPaths": [
                    item.relative_to(source).as_posix() for item in declarations
                ],
                "resolution": "unique-tracked-source-candidate",
            }
        elif implementations:
            result[module] = {
                "paths": [
                    path.relative_to(source).as_posix() for path in implementations
                ],
                "declarationPaths": [
                    item.relative_to(source).as_posix() for item in declarations
                ],
                "resolution": "ambiguous-tracked-source-candidate",
            }
        else:
            result[module] = {"resolution": "unresolved"}
    return result


def materialize_pinned_docbuild(source: Path, destination: Path) -> Path:
    """Extract the exact committed ``sage_docbuild`` package without checkout edits."""

    archive = subprocess.check_output(
        [
            "git",
            "-C",
            str(source),
            "archive",
            "--format=tar",
            "HEAD",
            "src/sage_docbuild",
        ]
    )
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        tar.extractall(destination, filter="data")
    return destination / "src"


def stable_signature(value: str | None) -> str | None:
    if value is None:
        return None
    return re.sub(r" at 0x[0-9a-fA-F]+>", " at <runtime-address>>", value)


@contextmanager
def suppress_native_output() -> Any:
    """Suppress writes by imported native libraries directly to fd 1 or 2."""

    stdout_fd = os.dup(1)
    stderr_fd = os.dup(2)
    try:
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), 1)
            os.dup2(sink.fileno(), 2)
            yield
    finally:
        os.dup2(stdout_fd, 1)
        os.dup2(stderr_fd, 2)
        os.close(stdout_fd)
        os.close(stderr_fd)


def write_sphinx_project(root: Path, modules: list[dict[str, Any]]) -> dict[str, str]:
    source = root / "input"
    source.mkdir()
    (source / "conf.py").write_text(
        "\n".join(
            [
                "extensions = ['sage_docbuild.ext.sage_autodoc']",
                "project = 'Sage 10.9 M1 documented-symbol census'",
                "master_doc = 'index'",
                "exclude_patterns = []",
                "nitpicky = False",
                "autodoc_member_order = 'alphabetical'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    document_to_module: dict[str, str] = {}
    toctree: list[str] = []
    for record in modules:
        docname = f"modules/m{record['moduleIndex']:04d}"
        module = record["module"]
        path = source / f"{docname}.rst"
        path.parent.mkdir(exist_ok=True)
        path.write_text(
            "\n".join(
                [
                    module,
                    "=" * len(module),
                    "",
                    f".. automodule:: {module}",
                    "   :members:",
                    "   :undoc-members:",
                    "   :show-inheritance:",
                    "",
                ]
            ),
            encoding="utf-8",
        )
        document_to_module[docname] = module
        toctree.append(f"   {docname}")
    (source / "index.rst").write_text(
        "Documented symbols\n==================\n\n.. toctree::\n   :maxdepth: 1\n\n"
        + "\n".join(toctree)
        + "\n",
        encoding="utf-8",
    )
    return document_to_module


def normalize_runtime_source(path: str | None, source: Path) -> dict[str, Any] | None:
    if not path:
        return None
    resolved = Path(path).resolve()
    parts = resolved.parts
    try:
        sage_index = len(parts) - 1 - list(reversed(parts)).index("sage")
    except ValueError:
        return {"runtimePath": str(resolved), "pinnedPathCandidate": None}
    relative = Path(*parts[sage_index:])
    candidate = source / "src" / relative
    result: dict[str, Any] = {
        "runtimePath": str(resolved),
        "pinnedPathCandidate": candidate.relative_to(source).as_posix(),
    }
    if candidate.is_file():
        runtime_content = resolved.read_bytes()
        pinned_content = candidate.read_bytes()
        result.update(
            {
                "runtimeSha256": sha256(runtime_content),
                "pinnedSha256": sha256(pinned_content),
                "matchesPinnedSource": runtime_content == pinned_content,
            }
        )
    else:
        result["matchesPinnedSource"] = False
    return result


def build_sphinx_worker(
    source: Path, modules: list[dict[str, Any]], *, keep_workspace: Path | None
) -> dict[str, Any]:
    try:
        import sphinx
        from sphinx import addnodes
        from sphinx.application import Sphinx
    except ImportError as error:
        fail(f"Sphinx is required for sphinx mode: {error}")

    workspace_owner: tempfile.TemporaryDirectory[str] | None = None
    if keep_workspace is None:
        workspace_owner = tempfile.TemporaryDirectory(prefix="sage-m1-sphinx-")
        workspace = Path(workspace_owner.name)
    else:
        workspace = keep_workspace.resolve()
        workspace.mkdir(parents=True, exist_ok=False)

    try:
        exact_docbuild = materialize_pinned_docbuild(source, workspace / "pinned")
        sys.path.insert(0, str(exact_docbuild))
        importlib.invalidate_caches()
        extension = importlib.import_module("sage_docbuild.ext.sage_autodoc")
        document_to_module = write_sphinx_project(workspace, modules)
        module_records = {record["module"]: record for record in modules}
        signature_events: dict[tuple[str, str, str], list[dict[str, Any]]] = (
            defaultdict(list)
        )

        sphinx_source = workspace / "input"
        warnings = io.StringIO()
        status = io.StringIO()
        # The normal Sage documentation launcher initializes ``sage.all``.
        # Doing the same here avoids circular partial imports when Sphinx 9's
        # autodoc importer reloads individual modules.
        with suppress_native_output():
            importlib.import_module("sage.all")
            app = Sphinx(
                str(sphinx_source),
                str(sphinx_source),
                str(workspace / "output"),
                str(workspace / "doctrees"),
                "dummy",
                status=status,
                warning=warnings,
                freshenv=True,
                warningiserror=False,
            )

        def capture_signature(
            app: Any,
            what: str,
            name: str,
            obj: Any,
            options: Any,
            signature: str | None,
            return_annotation: str | None,
        ) -> None:
            current = getattr(app.env, "current_document", None)
            docname = getattr(current, "docname", None)
            if not docname:
                docname = app.env.temp_data.get("docname", "")
            runtime_path: str | None = None
            runtime_line: int | None = None
            try:
                runtime_path = inspect.getsourcefile(obj) or inspect.getfile(obj)
            except (OSError, TypeError):
                pass
            try:
                from sage.misc.sageinspect import sage_getsourcelines

                _, runtime_line = sage_getsourcelines(obj)
            except (ImportError, OSError, TypeError, ValueError):
                try:
                    _, runtime_line = inspect.getsourcelines(obj)
                except (OSError, TypeError):
                    pass
            signature_events[(docname, name, what)].append(
                {
                    "signature": stable_signature(signature),
                    "returnAnnotation": stable_signature(return_annotation),
                    "definitionSource": normalize_runtime_source(runtime_path, source),
                    "definitionLine": runtime_line,
                }
            )

        app.connect("autodoc-process-signature", capture_signature)
        with (
            suppress_native_output(),
            redirect_stdout(status),
            redirect_stderr(warnings),
        ):
            app.build(force_all=True)

        objects: list[dict[str, Any]] = []
        for docname, module in sorted(document_to_module.items()):
            doctree = app.env.get_doctree(docname)
            for description in doctree.findall(addnodes.desc):
                if description.get("domain") != "py":
                    continue
                object_type = description.get("objtype")
                for node in description.children:
                    if not isinstance(node, addnodes.desc_signature):
                        continue
                    qualified = ".".join(
                        part
                        for part in (node.get("module"), node.get("fullname"))
                        if part
                    )
                    event_key = (docname, qualified, object_type)
                    event_values = signature_events.get(event_key, [])
                    event = event_values.pop(0) if event_values else None
                    rendered_source = str(node.source) if node.source else None
                    if rendered_source:
                        rendered_source = rendered_source.replace(
                            str(workspace), "<workspace>"
                        )
                    objects.append(
                        {
                            "name": qualified,
                            "objectType": object_type,
                            "signature": stable_signature(node.astext()),
                            "nodeIds": list(node.get("ids", [])),
                            "documentedByModule": module,
                            "documentationLocations": module_records[module][
                                "documentationLocations"
                            ],
                            "directiveProvenance": {
                                "kind": "sage-generated-automodule",
                                "options": [
                                    "members",
                                    "undoc-members",
                                    "show-inheritance",
                                ],
                                "generatedDocument": docname,
                                "generatedDirectiveLine": 4,
                            },
                            "renderedSource": rendered_source,
                            "renderedSourceLine": node.line,
                            "autodocEvent": event,
                        }
                    )

        objects.sort(key=record_key)
        registry = sorted(
            (
                {
                    "name": name,
                    "displayName": display_name,
                    "objectType": object_type,
                    "documentedByModule": document_to_module.get(docname),
                    "generatedDocument": docname,
                    "nodeId": node_id,
                    "priority": priority,
                }
                for name, display_name, object_type, docname, node_id, priority in app.env.domains[
                    "py"
                ].get_objects()
            ),
            key=record_key,
        )
        ansi = re.compile(r"\x1b\[[0-9;]*m")
        warning_text = ansi.sub("", warnings.getvalue()).replace(
            str(workspace), "<workspace>"
        )
        warning_lines = [
            line.strip() for line in warning_text.splitlines() if line.strip()
        ]
        warning_samples = sorted(
            {line for line in warning_lines if "WARNING:" in line or "ERROR:" in line}
        )[:100]
        module_to_document = {
            module: docname for docname, module in document_to_module.items()
        }
        import_failure_pattern = re.compile(
            r"WARNING: autodoc: failed to import "
            r"(?P<kind>module|class|function|method|attribute) "
            r"['\"](?P<target>[^'\"]+)['\"] from module "
            r"['\"](?P<sourceModule>[^'\"]+)['\"];[^\n]*"
        )
        import_failures = []
        for match in import_failure_pattern.finditer(warning_text):
            source_module = match.group("sourceModule")
            docname = module_to_document.get(source_module)
            attribution = "exact-generated-document"
            if docname is None and len(document_to_module) == 1:
                docname, documented_module = next(iter(document_to_module.items()))
                attribution = "single-document-worker"
            else:
                documented_module = document_to_module.get(docname)
            import_failures.append(
                {
                    "documentedModule": documented_module,
                    "generatedDocument": docname,
                    "kind": match.group("kind"),
                    "target": match.group("target"),
                    "sourceModule": source_module,
                    "normalizedWarning": match.group(0),
                    "attribution": attribution,
                }
            )
        import_failures.sort(key=record_key)
        module_indices = sorted(record["moduleIndex"] for record in modules)
        worker_log = {
            "moduleIndexStart": module_indices[0],
            "moduleIndexEndExclusive": module_indices[-1] + 1,
            "moduleCount": len(module_indices),
            "firstModule": modules[0]["module"],
            "lastModule": modules[-1]["module"],
            "sha256": sha256(warning_text.encode("utf-8")),
        }
        imported_sage = importlib.import_module("sage.version")
        runtime_version = imported_sage.version
        matching_sources = [
            value["autodocEvent"]["definitionSource"]["matchesPinnedSource"]
            for value in objects
            if value["autodocEvent"]
            and value["autodocEvent"]["definitionSource"]
            and "matchesPinnedSource" in value["autodocEvent"]["definitionSource"]
        ]
        matched_events = sum(value["autodocEvent"] is not None for value in objects)
        pinned_authoritative = bool(objects) and matched_events == len(objects)
        pinned_authoritative = pinned_authoritative and len(matching_sources) == len(
            objects
        )
        pinned_authoritative = pinned_authoritative and all(matching_sources)
        return {
            "authority": {
                "moduleDirectives": "authoritative-lexical-pinned-source",
                "pythonDomainObjects": "authoritative-for-recorded-sphinx-runtime",
                "pinnedSageObjects": (
                    "authoritative"
                    if pinned_authoritative
                    else "candidate-runtime-does-not-fully-match-pinned-source"
                ),
                "definitionSource": "runtime-introspection-with-pinned-hash-comparison",
            },
            "environment": {
                "python": sys.version.split()[0],
                "sphinx": sphinx.__version__,
                "sageRuntime": runtime_version,
                "sageAutodocSha256": sha256(Path(extension.__file__).read_bytes()),
                "sageAutodocCommit": EXPECTED_SAGE_COMMIT,
                "builder": "dummy",
            },
            "objects": objects,
            "pythonDomainRegistrations": registry,
            "warningEvidence": {
                "importFailures": import_failures,
                "workerLog": worker_log,
                "samples": warning_samples,
            },
            "summary": {
                "documentedModules": len(modules),
                "pythonDomainOccurrences": len(objects),
                "pythonDomainRegistrations": len(registry),
                "signatureEventsMatched": matched_events,
                "definitionSourcesCompared": len(matching_sources),
                "definitionSourcesMatchingPinned": sum(matching_sources),
                "warningOrErrorLines": sum(
                    "WARNING:" in line or "ERROR:" in line for line in warning_lines
                ),
                "importFailures": len(import_failures),
                "sphinxStatus": app.statuscode,
            },
        }
    finally:
        if workspace_owner is not None:
            workspace_owner.cleanup()


def build_sphinx_batched(
    source: Path,
    modules: list[dict[str, Any]],
    *,
    batch_size: int,
    module_start: int,
    jobs: int,
) -> dict[str, Any]:
    """Run isolated Sphinx workers, bisecting crashes down to one module."""

    results: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []

    def run(start: int, count: int) -> None:
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--sage-source",
            str(source),
            "--mode",
            "sphinx-worker",
            "--module-start",
            str(module_start + start),
            "--module-limit",
            str(count),
        ]
        process = subprocess.run(command, capture_output=True)
        try:
            child = json.loads(process.stdout)
        except (UnicodeDecodeError, json.JSONDecodeError):
            child = None
        if process.returncode == 0 and child is not None:
            if count > 1 and child["sphinx"]["summary"]["importFailures"]:
                left = count // 2
                run(start, left)
                run(start + left, count - left)
                return
            results.append(child["sphinx"])
            return
        if count > 1:
            left = count // 2
            run(start, left)
            run(start + left, count - left)
            return
        stderr = process.stderr.decode("utf-8", errors="replace")
        stdout = process.stdout.decode("utf-8", errors="replace")
        failed.append(
            {
                "module": modules[start]["module"],
                "moduleIndex": modules[start]["moduleIndex"],
                "generatedDocument": f"modules/m{modules[start]['moduleIndex']:04d}",
                "returnCode": process.returncode,
                "stderrSha256": sha256(stderr.encode()),
                "stdoutSha256": sha256(stdout.encode()),
                "stderrTail": stderr.splitlines()[-20:],
            }
        )

    batches = [
        (start, min(batch_size, len(modules) - start))
        for start in range(0, len(modules), batch_size)
    ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as executor:
        futures = [executor.submit(run, start, count) for start, count in batches]
        for future in futures:
            future.result()

    objects = sorted(
        (item for result in results for item in result["objects"]), key=record_key
    )
    objects = [
        {"occurrenceIndex": index, **value} for index, value in enumerate(objects)
    ]
    registrations = sorted(
        (item for result in results for item in result["pythonDomainRegistrations"]),
        key=record_key,
    )
    registrations = [
        {"registrationIndex": index, **value}
        for index, value in enumerate(registrations)
    ]
    import_failures = sorted(
        (
            item
            for result in results
            for item in result["warningEvidence"]["importFailures"]
        ),
        key=record_key,
    )
    import_failures = [
        {"failureIndex": index, **value} for index, value in enumerate(import_failures)
    ]
    warning_samples = sorted(
        {item for result in results for item in result["warningEvidence"]["samples"]}
    )[:100]
    environments = [result["environment"] for result in results]
    if environments and any(value != environments[0] for value in environments):
        fail("isolated Sphinx workers reported inconsistent environments")
    compared = sum(result["summary"]["definitionSourcesCompared"] for result in results)
    matching = sum(
        result["summary"]["definitionSourcesMatchingPinned"] for result in results
    )
    matched_events = sum(
        result["summary"]["signatureEventsMatched"] for result in results
    )
    processed = sum(result["summary"]["documentedModules"] for result in results)
    return {
        "authority": {
            "moduleDirectives": "authoritative-lexical-pinned-source",
            "pythonDomainObjects": "authoritative-for-recorded-sphinx-runtime",
            "pinnedSageObjects": (
                "authoritative"
                if objects
                and matched_events == len(objects)
                and compared == len(objects)
                and matching == compared
                and not failed
                and not import_failures
                else "candidate-runtime-does-not-fully-match-pinned-source"
            ),
            "definitionSource": "runtime-introspection-with-pinned-hash-comparison",
            "batching": "isolated-workers-with-recursive-crash-bisection",
        },
        "environment": environments[0] if environments else None,
        "objects": objects,
        "pythonDomainRegistrations": registrations,
        "warningEvidence": {
            "importFailures": import_failures,
            "samples": warning_samples,
            "workerLogs": sorted(
                (result["warningEvidence"]["workerLog"] for result in results),
                key=record_key,
            ),
        },
        "failedWorkers": sorted(failed, key=record_key),
        "summary": {
            "documentedModules": len(modules),
            "processedModules": processed,
            "failedWorkerModules": len(failed),
            "pythonDomainOccurrences": len(objects),
            "pythonDomainRegistrations": len(registrations),
            "signatureEventsMatched": matched_events,
            "definitionSourcesCompared": compared,
            "definitionSourcesMatchingPinned": matching,
            "importFailures": len(import_failures),
            "uniqueImportFailureTargets": len(
                {(value["kind"], value["target"]) for value in import_failures}
            ),
            "workerBatches": len(results),
        },
    }


def json_lines(values: list[dict[str, Any]]) -> str:
    return "".join(
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
        for value in values
    )


def deterministic_gzip(content: bytes) -> bytes:
    buffer = io.BytesIO()
    with gzip.GzipFile(
        filename="", fileobj=buffer, mode="wb", compresslevel=9, mtime=0
    ) as stream:
        stream.write(content)
    return buffer.getvalue()


def write_artifacts(
    output: Path, result: dict[str, Any], *, check: bool
) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    artifacts: dict[str, str] = {
        "documented-module-directives.jsonl": json_lines(result["modules"]),
    }
    sphinx_result = result.get("sphinx")
    if sphinx_result:
        objects = [
            {
                key: value
                for key, value in record.items()
                if key != "documentationLocations"
            }
            for record in sphinx_result["objects"]
        ]
        artifacts["documented-python-domain-objects.jsonl"] = json_lines(objects)
        artifacts["documented-python-domain-registrations.jsonl"] = json_lines(
            sphinx_result["pythonDomainRegistrations"]
        )
    artifact_metadata = []
    compressed_artifacts: dict[str, bytes] = {}
    for name, content in sorted(artifacts.items()):
        uncompressed = content.encode("utf-8")
        compressed_name = f"{name}.gz"
        compressed = deterministic_gzip(uncompressed)
        compressed_artifacts[compressed_name] = compressed
        artifact_metadata.append(
            {
                "name": compressed_name,
                "compression": "gzip-level-9-mtime-0-empty-filename",
                "compressedBytes": len(compressed),
                "compressedSha256": sha256(compressed),
                "uncompressedBytes": len(uncompressed),
                "uncompressedSha256": sha256(uncompressed),
                "rows": content.count("\n"),
            }
        )
    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "sageCommit": result["sageCommit"],
        "completeModuleFrame": result["completeModuleFrame"],
        "execution": result.get("execution"),
        "authority": result["authority"],
        "summary": result["summary"],
        "sphinx": (
            {
                key: value
                for key, value in sphinx_result.items()
                if key not in {"objects", "pythonDomainRegistrations"}
            }
            if sphinx_result
            else None
        ),
        "artifacts": artifact_metadata,
    }
    manifest_content = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    if check:
        for name, content in compressed_artifacts.items():
            path = output / name
            if not path.is_file() or path.read_bytes() != content:
                fail(f"generated Sphinx artifact differs: {path}")
        manifest_path = output / "sphinx-manifest.json"
        if not manifest_path.is_file() or manifest_path.read_text() != manifest_content:
            fail(f"generated Sphinx manifest differs: {manifest_path}")
    else:
        for name, content in compressed_artifacts.items():
            (output / name).write_bytes(content)
        for name in artifacts:
            (output / name).unlink(missing_ok=True)
        (output / "sphinx-manifest.json").write_text(manifest_content, encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sage-source", required=True, type=Path)
    parser.add_argument(
        "--mode",
        choices=("directives", "sphinx", "sphinx-worker"),
        default="directives",
    )
    parser.add_argument("--module-start", type=int, default=0, help=argparse.SUPPRESS)
    parser.add_argument(
        "--batch-size", type=int, default=64, help="modules per isolated Sphinx worker"
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=1,
        help="isolated Sphinx workers to run concurrently",
    )
    parser.add_argument(
        "--module-limit",
        type=int,
        help="diagnostic only; marks the result incomplete and selects the first modules",
    )
    parser.add_argument(
        "--keep-workspace",
        type=Path,
        help="keep generated Sphinx input and doctrees at this new path",
    )
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    source = args.sage_source.resolve()
    validate_source(source)
    modules = documented_modules(source)
    complete = args.module_limit is None and args.module_start == 0
    if args.module_start < 0 or args.module_start >= len(modules):
        fail("--module-start is outside the documented-module frame")
    modules = modules[args.module_start :]
    if args.module_limit is not None:
        if args.module_limit < 1:
            fail("--module-limit must be positive")
        modules = modules[: args.module_limit]
    sources = source_candidates(source, modules)
    result: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "sageCommit": EXPECTED_SAGE_COMMIT,
        "mode": args.mode,
        "completeModuleFrame": complete,
        "authority": {
            "moduleDirectives": "authoritative-lexical-pinned-source",
            "sourceResolution": "candidate-path-resolution",
        },
        "modules": [
            {**record, "sourceCandidate": sources[record["module"]]}
            for record in modules
        ],
    }
    if args.mode == "sphinx-worker":
        result["mode"] = "sphinx"
        result["sphinx"] = build_sphinx_worker(
            source, modules, keep_workspace=args.keep_workspace
        )
    elif args.mode == "sphinx":
        if args.keep_workspace:
            fail("--keep-workspace is supported only by internal Sphinx workers")
        if args.batch_size < 1 or args.jobs < 1:
            fail("--batch-size and --jobs must be positive")
        result["sphinx"] = build_sphinx_batched(
            source,
            modules,
            batch_size=args.batch_size,
            module_start=args.module_start,
            jobs=args.jobs,
        )
    result["summary"] = {
        "documentedModules": len(modules),
        "uniqueSourceCandidates": sum(
            value["resolution"] == "unique-tracked-source-candidate"
            for value in sources.values()
        ),
        "unresolvedSourceCandidates": sum(
            value["resolution"] == "unresolved" for value in sources.values()
        ),
    }
    result["execution"] = {
        "batchSize": args.batch_size if args.mode == "sphinx" else None,
        "isolatedWorkerJobs": args.jobs if args.mode == "sphinx" else None,
        "signatureNormalization": "native-runtime-addresses-replaced",
    }
    if args.output_dir:
        manifest = write_artifacts(args.output_dir.resolve(), result, check=args.check)
        print(json.dumps(manifest, sort_keys=True, separators=(",", ":")))
    elif args.check:
        fail("--check requires --output-dir")
    else:
        print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
