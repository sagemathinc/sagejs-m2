#!/usr/bin/env python3
"""Extract the Sage 10.9 doctest census without executing Sage source files.

The extractor deliberately observes both sides of ``SageDocTestParser``:

* the standard-library parser stream, before Sage drops special examples; and
* the native Sage result, after tags, preparsing, and tolerances are applied.

Coordinator mode runs bounded subprocess workers and writes deterministic,
content-sharded JSONL artifacts.  Worker mode is private to this script.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import doctest
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from typing import Any, Iterable


SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
SCHEMA_VERSION = 1
ELIGIBLE_SUFFIXES = (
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
MAX_SHARD_UNCOMPRESSED_BYTES = 32 * 1024 * 1024
GZIP_COMPRESSION_LEVEL = 9
WORKER_FILE_COUNT = 128
EXPECTED_COUNTS = {
    "eligibleTrackedFiles": 4_308,
    "parsedFiles": 4_308,
    "examples": 448_828,
    "directives": 5_683,
    "failures": 0,
    "sageExamples": 448_797,
    "pythonExamples": 31,
    "runnableExamples": 447_485,
    "runnableSageExamples": 447_454,
    "runnablePythonExamples": 31,
    "specialExcludedExamples": 1_343,
    "wantEllipsisValuesRestored": 12_718,
    "exceptionEllipsisValuesRestored": 27,
    "lexicalSagePromptLines": 455_260,
    "lexicalPythonPromptLines": 31,
    "nativeExamplePromptLines": 448_797,
    "nativeDirectivePromptLines": 4_659,
    "nativeCommentPromptLines": 289,
    "notRecognizedByNativeParserLines": 1_515,
    "nativePromptStartsNotLexicalLines": 0,
    "nativePythonExamplePromptLines": 31,
    "pythonNotRecognizedByNativeParserLines": 0,
    "nativePythonPromptStartsNotLexicalLines": 0,
}
PINNED_MODULE_HASHES = {
    "sage/doctest/parsing.py": "e1867901508146833b15406b63e642bf913b18f785ca3189ed1b9c775ff2b347",
    "sage/doctest/sources.py": "3d5ea9e91219a7f116b16a96f63b9f5fcbada60d0c4100b6c82d533861384ac3",
    "sage/doctest/marked_output.py": "227b3e8803c263b17dca848c6a60c41e05a38587ce62c98e4c1641b492cf6dc7",
    "sage/doctest/check_tolerance.py": "94d99b2a23f99b8152e8b0e536bd87701672001f805f63a69d0a8efe25e864f8",
    "sage/doctest/rif_tol.py": "7f18ff9559f10b797ab121be44c85eb944b428b45fbdd91f60693e1a34ec1fc6",
}


def sha256(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def json_line(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def git(source: Path, *arguments: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(source), *arguments], text=True
    ).strip()


def tracked_eligible_files(source: Path) -> list[str]:
    entries = git(source, "ls-tree", "-r", "HEAD", "--", "src").splitlines()
    result = []
    for entry in entries:
        metadata, name = entry.split("\t", 1)
        mode, kind, _object_id = metadata.split()
        if not name.endswith(ELIGIBLE_SUFFIXES):
            continue
        # Symlinks are aliases, not independent doctest sources.  The exact
        # Sage 10.9 Git tree contains 4,308 eligible regular blobs and 78
        # eligible symlinks.
        if kind == "blob" and mode != "120000":
            result.append(name)
    return sorted(result)


def materialize_git_frame(source: Path, destination: Path, paths: list[str]) -> None:
    """Materialize exact regular blobs from ``HEAD`` without using the worktree."""
    wanted = set(paths)
    destination.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen(
        ["git", "-C", str(source), "archive", "--format=tar", "HEAD", "--", "src"],
        stdout=subprocess.PIPE,
    )
    assert process.stdout is not None
    extracted = set()
    try:
        with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
            for member in archive:
                if member.name not in wanted or not member.isfile():
                    continue
                stream = archive.extractfile(member)
                if stream is None:
                    raise RuntimeError(f"cannot read archived Git blob {member.name}")
                target = destination / member.name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(stream.read())
                extracted.add(member.name)
    finally:
        process.stdout.close()
    status = process.wait()
    if status:
        raise subprocess.CalledProcessError(status, process.args)
    if extracted != wanted:
        missing = sorted(wanted - extracted)
        extra = sorted(extracted - wanted)
        raise RuntimeError(
            f"Git frame materialization mismatch: missing={missing[:20]!r}, extra={extra[:20]!r}"
        )


def check_source(source: Path) -> None:
    if not (source / ".git").exists():
        raise SystemExit(f"not a Git checkout: {source}")
    head = git(source, "rev-parse", "HEAD")
    if head != SAGE_COMMIT:
        raise SystemExit(f"Sage source must be exact {SAGE_COMMIT}; found {head}")
    if git(source, "status", "--porcelain"):
        raise SystemExit("Sage source checkout must be clean")


def tag_records(tags: dict[str, str | None]) -> list[dict[str, str | None]]:
    return [{"name": name, "explanation": tags[name]} for name in sorted(tags)]


def option_records(options: dict[int, bool]) -> dict[str, bool]:
    names = {value: name for name, value in doctest.OPTIONFLAGS_BY_NAME.items()}
    return {names.get(flag, str(flag)): bool(options[flag]) for flag in sorted(options)}


def tolerance_record(marked: str) -> dict[str, Any]:
    from sage.doctest.marked_output import MarkedOutput

    if not isinstance(marked, MarkedOutput):
        return {"kind": "none", "normalized": None, "random": False}
    kinds = [("tol", marked.tol), ("abs", marked.abs_tol), ("rel", marked.rel_tol)]
    active = [(kind, value) for kind, value in kinds if value]
    if len(active) > 1:
        raise RuntimeError(f"multiple tolerance kinds: {active}")
    kind, value = active[0] if active else ("none", None)
    return {
        "kind": kind,
        "normalized": str(value) if value is not None else None,
        "random": bool(marked.random),
    }


def exact_prompt_lines(
    lines: list[str], start: int, source_line_count: int
) -> list[str]:
    if start < 1 or start > len(lines):
        return []
    end = min(len(lines), start + max(source_line_count, 1) - 1)
    return lines[start - 1 : end]


def make_id(kind: str, path: str, line: int, ordinal: int, source: str) -> str:
    payload = json.dumps(
        [SAGE_COMMIT, kind, path, line, ordinal, source],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return sha256(payload)


def file_directives(
    path: str, lines: list[str], parsing: Any
) -> tuple[dict[str, str | None], list[dict[str, Any]]]:
    effective: dict[str, str | None] = {}
    records = []
    for index, line in enumerate(lines[:11], 1):
        tags: dict[str, str | None] = {}
        directive = None
        if parsing.no_doctest_regex.match(line):
            tags["not tested"] = None
            directive = "nodoctest"
        match = parsing.optional_file_directive_regex.match(line)
        if match:
            tags.update(parsing.parse_optional_tags("#" + match.group(2)))
            directive = "sage.doctest"
        if tags:
            effective.update(tags)
            records.append(
                {
                    "schemaVersion": SCHEMA_VERSION,
                    "id": make_id("file-directive", path, index, len(records), line),
                    "kind": "file-scope",
                    "path": path,
                    "line": index,
                    "source": line,
                    "directive": directive,
                    "tags": tag_records(tags),
                }
            )
    return effective, records


def verify_imported_sage(source: Path) -> dict[str, str]:
    import sage.doctest.check_tolerance as check_tolerance
    import sage.doctest.marked_output as marked_output
    import sage.doctest.parsing as parsing
    import sage.doctest.rif_tol as rif_tol
    import sage.doctest.sources as sources

    modules = {
        "sage/doctest/parsing.py": parsing,
        "sage/doctest/sources.py": sources,
        "sage/doctest/marked_output.py": marked_output,
        "sage/doctest/check_tolerance.py": check_tolerance,
        "sage/doctest/rif_tol.py": rif_tol,
    }
    imported = {}
    for relative, module in modules.items():
        pinned_bytes = (source / "src" / relative).read_bytes()
        imported_bytes = Path(module.__file__).read_bytes()
        digest = sha256(pinned_bytes)
        if digest != PINNED_MODULE_HASHES[relative]:
            raise RuntimeError(f"unexpected pinned hash for {relative}: {digest}")
        if imported_bytes != pinned_bytes:
            raise RuntimeError(
                f"imported Sage module differs from pinned checkout: {relative} ({module.__file__})"
            )
        imported[relative] = digest
    return imported


def extract_file(
    source_root: Path, relative: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    from sage.doctest.control import DocTestDefaults
    import sage.doctest.parsing as parsing
    from sage.doctest.sources import FileDocTestSource
    from sage.repl.preparse import preparse

    path = source_root / relative
    content = path.read_bytes()
    text = content.decode("utf-8")
    physical_lines = text.splitlines()
    file_tags, directives = file_directives(relative, physical_lines, parsing)
    captures_by_doctest: dict[int, dict[str, Any]] = {}
    pending: dict[int, list[dict[str, Any]]] = {}
    original_parse = doctest.DocTestParser.parse
    original_get_doctest = doctest.DocTestParser.get_doctest

    def capture_parse(parser: Any, string: str, *args: Any) -> list[Any]:
        result = original_parse(parser, string, *args)
        if isinstance(parser, parsing.SageDocTestParser):
            sequence = []
            for item in result:
                if isinstance(item, str):
                    sequence.append({"kind": "text", "text": item})
                else:
                    sequence.append(
                        {
                            "kind": "example",
                            "object": item,
                            "objectId": id(item),
                            "source": item.source,
                            "want": item.want,
                            "lineno": item.lineno,
                            "indent": item.indent,
                            "options": dict(item.options),
                            "excMsg": item.exc_msg,
                        }
                    )
            pending.setdefault(id(parser), []).append({"sequence": sequence})
        return result

    def capture_get_doctest(
        parser: Any,
        string: str,
        globs: dict[str, Any],
        name: str,
        filename: str,
        lineno: int,
    ) -> doctest.DocTest:
        result = original_get_doctest(parser, string, globs, name, filename, lineno)
        if isinstance(parser, parsing.SageDocTestParser):
            capture = pending[id(parser)].pop()
            capture.update(
                {
                    "name": result.name,
                    "filename": result.filename,
                    "lineno": result.lineno,
                    "fileTagNames": sorted(parser.file_optional_tags),
                }
            )
            native = {}
            for example in result.examples:
                native[id(example)] = {
                    "sageSource": getattr(example, "sage_source", None),
                    "preparsedSource": example.source,
                    "want": str(example.want),
                    "excMsg": example.exc_msg,
                    "optionalTags": sorted(getattr(example, "optional_tags", ())),
                    "probedTags": sorted(getattr(example, "probed_tags", ())),
                    "warnings": list(getattr(example, "warnings", ())),
                }
            capture["native"] = native
            captures_by_doctest[id(result)] = capture
        return result

    doctest.DocTestParser.parse = capture_parse
    doctest.DocTestParser.get_doctest = capture_get_doctest
    try:
        source = FileDocTestSource(
            str(path),
            DocTestDefaults(
                optional=True,
                long=True,
                probe=True,
                force_lib=True,
                randorder=None,
                abspath=True,
            ),
        )
        returned_doctests, _extras = source.create_doctests({})
        missing_captures = [
            test.name
            for test in returned_doctests
            if id(test) not in captures_by_doctest
        ]
        if missing_captures:
            raise RuntimeError(
                f"final doctests lack parser captures: {missing_captures!r}"
            )
        captures = [captures_by_doctest[id(test)] for test in returned_doctests]
        native_file_tags = dict(source.file_optional_tags)
        if native_file_tags != file_tags:
            raise RuntimeError(
                f"file tag reconstruction differs: {file_tags!r} != {native_file_tags!r}"
            )
    finally:
        doctest.DocTestParser.parse = original_parse
        doctest.DocTestParser.get_doctest = original_get_doctest

    examples: list[dict[str, Any]] = []
    example_lines: set[int] = set()
    python_example_lines: set[int] = set()
    directive_lines: set[int] = set()
    comment_lines: set[int] = set()
    native_sage_start_lines: set[int] = set()
    native_python_start_lines: set[int] = set()
    primary_locations: set[tuple[str, int]] = set()
    ordinal = 0
    for capture in captures:
        capture_file_tags = {
            name: file_tags.get(name) for name in capture["fileTagNames"]
        }
        block_tags: dict[str, str | None] = {}
        native = capture["native"]
        for item in capture["sequence"]:
            if item["kind"] == "text":
                if "\n" in item["text"]:
                    block_tags = {}
                continue
            raw_source = item["source"]
            language = "sage" if raw_source.startswith("sage: ") else "python"
            line = capture["lineno"] + item["lineno"] + 1
            source_line_count = max(raw_source.count("\n"), 1)
            end_line = line + source_line_count - 1
            if language == "sage":
                native_sage_start_lines.add(line)
            else:
                native_python_start_lines.add(line)
            inline_tags, _, persistent = parsing.parse_optional_tags(
                raw_source, return_string_sans_tags=True
            )
            source_without_prompt = raw_source[6:] if language == "sage" else raw_source
            if language == "sage" and persistent:
                block_tags = dict(inline_tags)
                directive_lines.add(line)
                directives.append(
                    {
                        "schemaVersion": SCHEMA_VERSION,
                        "id": make_id(
                            "block-directive", relative, line, ordinal, raw_source
                        ),
                        "kind": "block-scope",
                        "path": relative,
                        "sourceSha256": sha256(content),
                        "doctestName": capture["name"],
                        "line": line,
                        "endLine": end_line,
                        "rawPromptLines": exact_prompt_lines(
                            physical_lines, line, source_line_count
                        ),
                        "sageSource": source_without_prompt,
                        "tags": tag_records(inline_tags),
                    }
                )
                ordinal += 1
                continue
            if language == "sage" and source_without_prompt.lstrip().startswith("#"):
                comment_lines.add(line)
                directives.append(
                    {
                        "schemaVersion": SCHEMA_VERSION,
                        "id": make_id(
                            "comment-prompt", relative, line, ordinal, raw_source
                        ),
                        "kind": "comment-prompt",
                        "path": relative,
                        "sourceSha256": sha256(content),
                        "doctestName": capture["name"],
                        "line": line,
                        "endLine": end_line,
                        "rawPromptLines": exact_prompt_lines(
                            physical_lines, line, source_line_count
                        ),
                        "sageSource": source_without_prompt,
                        "tags": tag_records(inline_tags),
                    }
                )
                ordinal += 1
                continue

            location = (language, line)
            if location in primary_locations:
                raise RuntimeError(
                    f"duplicate final primary prompt at {relative}:{line} ({language})"
                )
            primary_locations.add(location)
            if language == "sage":
                example_lines.add(line)
            else:
                python_example_lines.add(line)
            effective_names = sorted(
                set(capture_file_tags) | set(block_tags) | set(inline_tags)
            )
            native_record = native.get(item["objectId"])
            if native_record is not None:
                sage_source = (
                    native_record["sageSource"] if language == "sage" else None
                )
                preparsed_source = native_record["preparsedSource"]
                disposition = "runnable"
            else:
                sage_source = source_without_prompt if language == "sage" else None
                preparsed_source = (
                    preparse(source_without_prompt)
                    if language == "sage"
                    else source_without_prompt
                )
                disposition = "special-excluded"
            want = (
                native_record["want"]
                if native_record is not None
                else str(item["want"]).replace("<TEMP_ELLIPSIS_TAG>", "...")
            )
            exception_message = (
                native_record["excMsg"]
                if native_record is not None
                else (
                    item["excMsg"].replace("<TEMP_ELLIPSIS_TAG>", "...")
                    if item["excMsg"] is not None
                    else None
                )
            )
            marked = parsing.parse_tolerance(raw_source, want)
            tolerance = tolerance_record(marked)
            want_ellipsis_restored = "<TEMP_ELLIPSIS_TAG>" in str(item["want"])
            exception_ellipsis_restored = (
                item["excMsg"] is not None and "<TEMP_ELLIPSIS_TAG>" in item["excMsg"]
            )
            logical_source = (
                sage_source if language == "sage" else source_without_prompt
            )
            record = {
                "schemaVersion": SCHEMA_VERSION,
                "id": make_id("example", relative, line, ordinal, raw_source),
                "path": relative,
                "sourceSha256": sha256(content),
                "language": language,
                "promptKind": "sage" if language == "sage" else "python",
                "doctestName": capture["name"],
                "groupStartLine": capture["lineno"] + 1,
                "ordinal": ordinal,
                "line": line,
                "endLine": end_line,
                "indent": item["indent"],
                "rawPromptLines": exact_prompt_lines(
                    physical_lines, line, source_line_count
                ),
                "source": logical_source,
                "logicalSourceSha256": sha256(logical_source),
                "sageSource": sage_source,
                "sageSourceSha256": sha256(sage_source)
                if sage_source is not None
                else None,
                "preparsedSource": preparsed_source,
                "preparsedSourceSha256": sha256(preparsed_source),
                "want": want,
                "wantSha256": sha256(want),
                "exceptionMessage": exception_message,
                "ellipsisRestoration": {
                    "want": want_ellipsis_restored,
                    "exception": exception_ellipsis_restored,
                },
                "stdlibOptions": option_records(item["options"]),
                "tags": {
                    "file": tag_records(capture_file_tags),
                    "block": tag_records(block_tags),
                    "inline": tag_records(inline_tags),
                    "effective": effective_names,
                },
                "markers": {
                    "longTime": "long time" in effective_names,
                    "notTested": "not tested" in effective_names,
                    "notImplemented": "not implemented" in effective_names,
                    "knownBug": "bug" in effective_names,
                    "random": tolerance["random"],
                },
                "tolerance": tolerance,
                "nativeDisposition": disposition,
                "nativeOptionalTags": native_record["optionalTags"]
                if native_record
                else None,
                "nativeProbedTags": native_record["probedTags"]
                if native_record
                else None,
                "warnings": native_record["warnings"] if native_record else [],
            }
            if (
                disposition == "runnable"
                and record["nativeOptionalTags"] != effective_names
            ):
                raise RuntimeError(
                    f"native effective tags differ at {relative}:{line}: "
                    f"{record['nativeOptionalTags']!r} != {effective_names!r}"
                )
            examples.append(record)
            ordinal += 1

    lexical_sage = {
        index
        for index, value in enumerate(physical_lines, 1)
        if value.lstrip().startswith("sage:")
    }
    lexical_python = {
        index
        for index, value in enumerate(physical_lines, 1)
        if value.lstrip().startswith(">>> ")
    }
    example_lexical = lexical_sage & example_lines
    directive_lexical = (lexical_sage - example_lexical) & directive_lines
    comment_lexical = (
        lexical_sage - example_lexical - directive_lexical
    ) & comment_lines
    not_recognized = (
        lexical_sage - example_lexical - directive_lexical - comment_lexical
    )
    python_example_lexical = lexical_python & python_example_lines
    python_not_recognized = lexical_python - python_example_lexical
    coverage = {
        "schemaVersion": SCHEMA_VERSION,
        "path": relative,
        "sourceSha256": sha256(content),
        "lexicalSagePromptLines": sorted(lexical_sage),
        "lexicalPythonPromptLines": sorted(lexical_python),
        "nativeExamplePromptLines": sorted(example_lexical),
        "nativeDirectivePromptLines": sorted(directive_lexical),
        "nativeCommentPromptLines": sorted(comment_lexical),
        "notRecognizedByNativeParserLines": sorted(not_recognized),
        "nativePromptStartsNotLexicalLines": sorted(
            native_sage_start_lines - lexical_sage
        ),
        "nativePythonExamplePromptLines": sorted(python_example_lexical),
        "pythonNotRecognizedByNativeParserLines": sorted(python_not_recognized),
        "nativePythonPromptStartsNotLexicalLines": sorted(
            native_python_start_lines - lexical_python
        ),
    }
    if len(lexical_sage) != sum(
        len(coverage[key])
        for key in (
            "nativeExamplePromptLines",
            "nativeDirectivePromptLines",
            "nativeCommentPromptLines",
            "notRecognizedByNativeParserLines",
        )
    ):
        raise RuntimeError(f"lexical prompt partition failed for {relative}")
    if len(lexical_python) != len(python_example_lexical) + len(python_not_recognized):
        raise RuntimeError(f"lexical Python prompt partition failed for {relative}")
    return examples, directives, coverage


def worker(arguments: argparse.Namespace) -> None:
    source = Path(arguments.sage_source).resolve()
    workspace = Path(arguments.worker_output).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    imported_hashes = verify_imported_sage(source)
    relative_paths = json.loads(
        Path(arguments.worker_input).read_text(encoding="utf-8")
    )
    counts = {"files": 0, "examples": 0, "directives": 0, "failures": 0}
    failures = []
    with (
        (workspace / "examples.jsonl").open("wb") as example_file,
        (workspace / "directives.jsonl").open("wb") as directive_file,
        (workspace / "coverage.jsonl").open("wb") as coverage_file,
    ):
        for relative in relative_paths:
            try:
                examples, directives, coverage = extract_file(source, relative)
                for record in examples:
                    example_file.write(json_line(record))
                for record in directives:
                    directive_file.write(json_line(record))
                coverage_file.write(json_line(coverage))
                counts["files"] += 1
                counts["examples"] += len(examples)
                counts["directives"] += len(directives)
            except BaseException as error:
                counts["failures"] += 1
                failures.append(
                    {
                        "path": relative,
                        "type": type(error).__name__,
                        "message": str(error),
                    }
                )
    (workspace / "worker-summary.json").write_text(
        json.dumps(
            {
                "counts": counts,
                "failures": failures,
                "importedModuleHashes": imported_hashes,
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )


def copy_sharded(
    inputs: Iterable[Path], output: Path, stem: str
) -> list[dict[str, Any]]:
    artifacts = []
    index = 0
    raw_handle = None
    gzip_handle = None
    uncompressed_digest = None
    uncompressed_size = rows = 0

    def close() -> None:
        nonlocal raw_handle, gzip_handle, uncompressed_digest, uncompressed_size, rows
        if gzip_handle is None or raw_handle is None:
            return
        gzip_handle.close()
        raw_handle.close()
        name = f"{stem}-{index:03d}.jsonl.gz"
        compressed = (output / name).read_bytes()
        artifacts.append(
            {
                "name": name,
                "rows": rows,
                "compressedBytes": len(compressed),
                "compressedSha256": sha256(compressed),
                "uncompressedBytes": uncompressed_size,
                "uncompressedSha256": uncompressed_digest.hexdigest(),
            }
        )
        raw_handle = None
        gzip_handle = None

    for input_path in inputs:
        with input_path.open("rb") as source:
            for line in source:
                if gzip_handle is None or (
                    uncompressed_size
                    and uncompressed_size + len(line) > MAX_SHARD_UNCOMPRESSED_BYTES
                ):
                    close()
                    index += 1
                    target = output / f"{stem}-{index:03d}.jsonl.gz"
                    raw_handle = target.open("wb")
                    gzip_handle = gzip.GzipFile(
                        filename="",
                        mode="wb",
                        compresslevel=GZIP_COMPRESSION_LEVEL,
                        fileobj=raw_handle,
                        mtime=0,
                    )
                    uncompressed_digest = hashlib.sha256()
                    uncompressed_size = rows = 0
                gzip_handle.write(line)
                uncompressed_digest.update(line)
                uncompressed_size += len(line)
                rows += 1
    close()
    return artifacts


def produce(source: Path, destination: Path, jobs: int) -> dict[str, Any]:
    paths = tracked_eligible_files(source)
    chunks = [
        paths[index : index + WORKER_FILE_COUNT]
        for index in range(0, len(paths), WORKER_FILE_COUNT)
    ]
    destination.mkdir(parents=True, exist_ok=True)
    script = Path(__file__).resolve()
    with tempfile.TemporaryDirectory(prefix="sage-m1-doctests-") as temporary:
        temp = Path(temporary)
        git_frame = temp / "git-frame"
        materialize_git_frame(source, git_frame, paths)
        commands = []
        for index, chunk in enumerate(chunks):
            input_path = temp / f"input-{index:03d}.json"
            worker_output = temp / f"worker-{index:03d}"
            input_path.write_text(json.dumps(chunk), encoding="utf-8")
            commands.append(
                [
                    sys.executable,
                    str(script),
                    "--sage-source",
                    str(git_frame),
                    "--_worker-input",
                    str(input_path),
                    "--_worker-output",
                    str(worker_output),
                ]
            )

        def run(command: list[str]) -> None:
            subprocess.run(command, check=True)

        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as executor:
            list(executor.map(run, commands))

        worker_dirs = [temp / f"worker-{index:03d}" for index in range(len(chunks))]
        summaries = [
            json.loads((directory / "worker-summary.json").read_text(encoding="utf-8"))
            for directory in worker_dirs
        ]
        failures = [failure for summary in summaries for failure in summary["failures"]]
        if failures:
            raise RuntimeError(
                f"native doctest extraction failures ({len(failures)}): {failures[:20]}"
            )
        hashes = summaries[0]["importedModuleHashes"] if summaries else {}
        if any(summary["importedModuleHashes"] != hashes for summary in summaries):
            raise RuntimeError("workers imported different Sage parser implementations")

        artifacts = []
        for partial, stem in (
            ("examples.jsonl", "native-doctest-examples"),
            ("directives.jsonl", "native-doctest-directives"),
            ("coverage.jsonl", "doctest-prompt-coverage"),
        ):
            artifacts.extend(
                copy_sharded(
                    (directory / partial for directory in worker_dirs),
                    destination,
                    stem,
                )
            )

    counts = {
        "eligibleTrackedFiles": len(paths),
        "parsedFiles": sum(summary["counts"]["files"] for summary in summaries),
        "examples": sum(summary["counts"]["examples"] for summary in summaries),
        "directives": sum(summary["counts"]["directives"] for summary in summaries),
        "failures": 0,
    }
    lexical = recognized_examples = recognized_directives = recognized_comments = (
        unrecognized
    ) = synthetic = 0
    python = python_recognized = python_unrecognized = python_synthetic = 0
    for artifact in sorted(destination.glob("doctest-prompt-coverage-*.jsonl.gz")):
        with gzip.open(artifact, mode="rt", encoding="utf-8") as stream:
            for line in stream:
                record = json.loads(line)
                lexical += len(record["lexicalSagePromptLines"])
                python += len(record["lexicalPythonPromptLines"])
                recognized_examples += len(record["nativeExamplePromptLines"])
                recognized_directives += len(record["nativeDirectivePromptLines"])
                recognized_comments += len(record["nativeCommentPromptLines"])
                unrecognized += len(record["notRecognizedByNativeParserLines"])
                synthetic += len(record["nativePromptStartsNotLexicalLines"])
                python_recognized += len(record["nativePythonExamplePromptLines"])
                python_unrecognized += len(
                    record["pythonNotRecognizedByNativeParserLines"]
                )
                python_synthetic += len(
                    record["nativePythonPromptStartsNotLexicalLines"]
                )
    sage_examples = python_examples = runnable = special_excluded = 0
    runnable_sage = runnable_python = restored_want = restored_exception = 0
    primary_locations = set()
    for artifact in sorted(destination.glob("native-doctest-examples-*.jsonl.gz")):
        with gzip.open(artifact, mode="rt", encoding="utf-8") as stream:
            for line in stream:
                record = json.loads(line)
                language = record["language"]
                sage_examples += language == "sage"
                python_examples += language == "python"
                runnable += record["nativeDisposition"] == "runnable"
                special_excluded += record["nativeDisposition"] == "special-excluded"
                runnable_sage += (
                    language == "sage" and record["nativeDisposition"] == "runnable"
                )
                runnable_python += (
                    language == "python" and record["nativeDisposition"] == "runnable"
                )
                restored_want += record["ellipsisRestoration"]["want"]
                restored_exception += record["ellipsisRestoration"]["exception"]
                location = (record["path"], record["line"], language)
                if location in primary_locations:
                    raise RuntimeError(
                        f"duplicate primary example location: {location!r}"
                    )
                primary_locations.add(location)
                if "<TEMP_ELLIPSIS_TAG>" in record["want"] or (
                    record["exceptionMessage"] is not None
                    and "<TEMP_ELLIPSIS_TAG>" in record["exceptionMessage"]
                ):
                    raise RuntimeError(
                        f"unrestored ellipsis sentinel in {record['id']}"
                    )
    counts.update(
        {
            "sageExamples": sage_examples,
            "pythonExamples": python_examples,
            "runnableExamples": runnable,
            "runnableSageExamples": runnable_sage,
            "runnablePythonExamples": runnable_python,
            "specialExcludedExamples": special_excluded,
            "wantEllipsisValuesRestored": restored_want,
            "exceptionEllipsisValuesRestored": restored_exception,
            "lexicalSagePromptLines": lexical,
            "lexicalPythonPromptLines": python,
            "nativeExamplePromptLines": recognized_examples,
            "nativeDirectivePromptLines": recognized_directives,
            "nativeCommentPromptLines": recognized_comments,
            "notRecognizedByNativeParserLines": unrecognized,
            "nativePromptStartsNotLexicalLines": synthetic,
            "nativePythonExamplePromptLines": python_recognized,
            "pythonNotRecognizedByNativeParserLines": python_unrecognized,
            "nativePythonPromptStartsNotLexicalLines": python_synthetic,
        }
    )
    if (
        lexical
        != recognized_examples
        + recognized_directives
        + recognized_comments
        + unrecognized
    ):
        raise RuntimeError("global lexical prompt reconciliation failed")
    if python != python_recognized + python_unrecognized:
        raise RuntimeError("global lexical Python prompt reconciliation failed")
    if counts["examples"] != sage_examples + python_examples:
        raise RuntimeError("example language count reconciliation failed")
    if counts["examples"] != runnable + special_excluded:
        raise RuntimeError("example disposition count reconciliation failed")
    if counts != EXPECTED_COUNTS:
        raise RuntimeError(
            f"native doctest count drift: {counts!r} != {EXPECTED_COUNTS!r}"
        )
    summary = {
        "schemaVersion": SCHEMA_VERSION,
        "sageVersion": "10.9",
        "sageCommit": SAGE_COMMIT,
        "importedModuleHashes": hashes,
        "compression": {
            "algorithm": "gzip",
            "level": GZIP_COMPRESSION_LEVEL,
            "mtime": 0,
            "headerFilename": "",
        },
        "shardMaxUncompressedBytes": MAX_SHARD_UNCOMPRESSED_BYTES,
        "counts": counts,
        "artifacts": artifacts,
    }
    (destination / "native-doctest-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return summary


def compare_directories(expected: Path, actual: Path) -> None:
    expected_files = sorted(path.name for path in expected.iterdir())
    actual_files = sorted(
        path.name
        for path in actual.iterdir()
        if path.name == "native-doctest-summary.json"
        or path.name.startswith("native-doctest-")
        or path.name.startswith("doctest-prompt-coverage-")
    )
    if expected_files != actual_files:
        raise RuntimeError(
            f"generated doctest artifact names drift: {expected_files!r} != {actual_files!r}"
        )
    for name in expected_files:
        if (expected / name).read_bytes() != (actual / name).read_bytes():
            raise RuntimeError(f"generated doctest artifact drift: {actual / name}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-source", required=True)
    parser.add_argument("--output")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--_worker-input", dest="worker_input", help=argparse.SUPPRESS)
    parser.add_argument(
        "--_worker-output", dest="worker_output", help=argparse.SUPPRESS
    )
    arguments = parser.parse_args()
    if arguments.worker_input:
        worker(arguments)
        return
    if not arguments.output:
        parser.error("--output is required")
    if arguments.jobs < 1:
        parser.error("--jobs must be positive")
    source = Path(arguments.sage_source).resolve()
    output = Path(arguments.output).resolve()
    check_source(source)
    with tempfile.TemporaryDirectory(prefix="sage-m1-doctest-output-") as temporary:
        staging = Path(temporary)
        summary = produce(source, staging, arguments.jobs)
        if arguments.check:
            compare_directories(staging, output)
            print(
                f"M1 native doctest check passed: {summary['counts']['examples']} examples"
            )
            return
        output.mkdir(parents=True, exist_ok=True)
        for path in output.iterdir():
            if (
                path.name == "native-doctest-summary.json"
                or path.name.startswith("native-doctest-")
                or path.name.startswith("doctest-prompt-coverage-")
            ):
                path.unlink()
        for path in staging.iterdir():
            shutil.copyfile(path, output / path.name)
        print(
            f"Wrote {len(summary['artifacts']) + 1} deterministic native doctest artifacts "
            f"with {summary['counts']['examples']} examples to {output}"
        )


if __name__ == "__main__":
    main()
