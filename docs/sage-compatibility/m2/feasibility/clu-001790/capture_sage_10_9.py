#!/usr/bin/env python3
"""Capture the exact selected Sage 10.9 doctest frame and execute its sources."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import platform
import re
import resource
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable

from sage.doctest.parsing import SageDocTestParser
from sage.version import version as sage_version


CLUSTER_ID = "clu-001790"
SOURCE_PREFIX = "src/"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_text(value: str) -> str:
    return sha256_bytes(value.encode())


def doc_nodes(tree: ast.AST) -> Iterable[ast.AST]:
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if ast.get_docstring(node, clean=False) is not None:
                yield node


def qualified_name(module: str, node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    names = []
    cursor = node
    while not isinstance(cursor, ast.Module):
        if isinstance(cursor, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            names.append(cursor.name)
        cursor = parents[cursor]
    return ".".join([module, *reversed(names)])


def docstring_start(node: ast.AST) -> int:
    body = getattr(node, "body", None)
    if not body or not isinstance(body[0], ast.Expr):
        raise ValueError("documented node has no leading docstring expression")
    return body[0].lineno


def extract_examples(
    source_root: Path, source_authority: list[dict[str, Any]]
) -> tuple[dict[tuple[str, int, str], dict[str, Any]], list[dict[str, Any]]]:
    parser = SageDocTestParser(optional_tags=True, long=True)
    indexed: dict[tuple[str, int, str], dict[str, Any]] = {}
    source_receipts = []
    for authority in source_authority:
        relative = authority["path"]
        if not relative.startswith(SOURCE_PREFIX):
            raise ValueError(f"unexpected source path: {relative}")
        path = source_root / relative.removeprefix(SOURCE_PREFIX)
        raw = path.read_bytes()
        if sha256_bytes(raw) != authority["sourceSha256"]:
            raise ValueError(f"pinned source drift: {path}")
        text = raw.decode()
        tree = ast.parse(text, filename=str(path))
        parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        module = authority["module"]
        example_count = 0
        for node in doc_nodes(tree):
            docstring = ast.get_docstring(node, clean=False)
            assert docstring is not None
            start = docstring_start(node)
            owner = qualified_name(module, node, parents)
            for piece in parser.parse(docstring):
                if not hasattr(piece, "sage_source"):
                    continue
                sage_source = piece.sage_source
                line = start + piece.lineno
                key = (relative, line, sha256_text(sage_source))
                if key in indexed:
                    raise ValueError(f"duplicate parsed example: {key}")
                indexed[key] = {
                    "doctestName": owner,
                    "path": relative,
                    "line": line,
                    "sageSource": sage_source,
                    "sageSourceSha256": key[2],
                    "preparsedSource": piece.source,
                    "preparsedSourceSha256": sha256_text(piece.source),
                    "want": piece.want,
                    "wantSha256": sha256_text(piece.want),
                    "expectedException": piece.exc_msg,
                    "options": {str(key): value for key, value in sorted(piece.options.items())},
                    "optionalTags": sorted(piece.optional_tags),
                }
                example_count += 1
        source_receipts.append(
            {
                "module": module,
                "path": relative,
                "absolutePath": str(path),
                "sha256": sha256_bytes(raw),
                "bytes": len(raw),
                "parsedExamples": example_count,
            }
        )
    return indexed, source_receipts


def run_source_doctests(source_receipts: list[dict[str, Any]]) -> dict[str, Any]:
    command = [
        sys.executable,
        "-m",
        "sage.doctest",
        "-l",
        "--hide",
        "sage.plot",
        "--warn-long",
        "30",
        "-p",
        str(min(4, os.cpu_count() or 1)),
        *[row["absolutePath"] for row in source_receipts],
    ]
    completed = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = completed.stdout
    per_file = re.findall(r"\[(\d+) tests?, [^\]]+\]", output)
    failures = re.findall(r"(?:Failed example|Tests run before process).*", output)
    return {
        "command": command,
        "exitCode": completed.returncode,
        "tests": sum(map(int, per_file)) if per_file else None,
        "files": len(per_file) if per_file else None,
        "hiddenFeatures": ["sage.plot"],
        "output": output,
        "outputSha256": sha256_text(output),
        "failureLines": failures,
        "interpretation": (
            "This executes the four complete pinned source files, a strict superset of the selected "
            "108 examples. sage.plot is hidden because an unrelated ChowGroup degree example calls "
            "show3d(), whose external tachyon renderer is absent on the oracle host."
        ),
    }


def capture(scope_path: Path, source_root: Path) -> dict[str, Any]:
    scope_raw = scope_path.read_bytes()
    scope = json.loads(scope_raw)
    if scope["clusterId"] != CLUSTER_ID:
        raise ValueError("wrong scope")
    indexed, source_receipts = extract_examples(source_root, scope["sourceAuthority"])
    operation_by_occurrence = {
        occurrence_id: operation["id"]
        for operation in scope["operations"]
        for occurrence_id in operation["occurrenceIds"]
    }
    selected = []
    missing = []
    for occurrence in scope["occurrences"]:
        key = (occurrence["path"], occurrence["line"], occurrence["sourceSha256"])
        parsed = indexed.get(key)
        if parsed is None:
            missing.append(occurrence["id"])
            continue
        selected.append(
            {
                "occurrenceId": occurrence["id"],
                "operationId": operation_by_occurrence[occurrence["id"]],
                "canonicalDoctestName": next(
                    operation["doctestName"]
                    for operation in scope["operations"]
                    if operation["id"] == operation_by_occurrence[occurrence["id"]]
                ),
                "groupStartLine": occurrence["groupStartLine"],
                "endLine": occurrence["endLine"],
                **parsed,
            }
        )
    selected.sort(key=lambda row: row["occurrenceId"])
    source_run = run_source_doctests(source_receipts)
    selected_operations = {row["operationId"] for row in selected}
    selected_tags = sorted({tag for row in selected for tag in row["optionalTags"]})
    gates = {
        "exactScopeBound": sha256_bytes(scope_raw) == sha256_bytes(scope_path.read_bytes()),
        "allSelectedOccurrencesMapped": len(selected) == 108 and not missing,
        "allSelectedOperationsMapped": len(selected_operations) == 17,
        "selectedOccurrenceIdsExact": {row["occurrenceId"] for row in selected}
        == {row["id"] for row in scope["occurrences"]},
        "selectedDoctestOwnersExact": all(
            row["canonicalDoctestName"]
            in {row["doctestName"], f'{row["doctestName"]}.?', row["doctestName"].removesuffix(".__init__") + ".?"}
            for row in selected
        ),
        "selectedTagsAreExecutedByCommand": set(selected_tags) <= {"long time"}
        and "-l" in source_run["command"],
        "fullPinnedSourceSupersetPassed": source_run["exitCode"] == 0
        and source_run["files"] == 4
        and source_run["tests"] is not None
        and source_run["tests"] >= 108,
    }
    if not all(gates.values()):
        raise ValueError({"gates": gates, "missing": missing, "selectedTags": selected_tags})
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-doctest-oracle",
        "clusterId": CLUSTER_ID,
        "runtime": {
            "sageVersion": sage_version,
            "pythonVersion": platform.python_version(),
            "executable": sys.executable,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "logicalCpuCount": os.cpu_count(),
        },
        "inputs": {
            "captureScriptSha256": sha256_bytes(Path(__file__).read_bytes()),
            "scopePath": str(scope_path),
            "scopeSha256": sha256_bytes(scope_raw),
            "sourceRoot": str(source_root),
            "sources": source_receipts,
        },
        "caseContract": {
            "selectedOccurrenceCount": len(selected),
            "selectedOperationCount": len(selected_operations),
            "comparisonAuthority": (
                "Exact original Sage prompt, preparsed source, expected output or exception, options, "
                "and optional tags for every frozen occurrence."
            ),
            "executionAuthority": (
                "The complete pinned source files pass Sage's doctest runner; this is an execution "
                "superset of all mapped selected examples."
            ),
            "timingsAreInformational": True,
        },
        "selectedExamples": selected,
        "sourceDoctestRun": source_run,
        "resources": {"captureMaxRssKilobytes": usage.ru_maxrss},
        "gates": gates,
    }


def semantic_view(value: dict[str, Any]) -> dict[str, Any]:
    return {
        "clusterId": value["clusterId"],
        "inputs": value["inputs"],
        "caseContract": value["caseContract"],
        "selectedExamples": value["selectedExamples"],
        "sourceDoctestPassed": value["sourceDoctestRun"]["exitCode"] == 0,
        "sourceDoctestTests": value["sourceDoctestRun"]["tests"],
        "sourceDoctestFiles": value["sourceDoctestRun"]["files"],
        "gates": value["gates"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scope", type=Path, default=Path(__file__).with_name("scope.json"))
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("sage-10.9-oracle.json"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    observed = capture(args.scope.resolve(), args.source_root.resolve())
    if args.check:
        expected = json.loads(args.output.read_text())
        if semantic_view(observed) != semantic_view(expected):
            raise SystemExit("pinned Sage doctest oracle drift")
        return 0
    args.output.write_text(json.dumps(observed, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
