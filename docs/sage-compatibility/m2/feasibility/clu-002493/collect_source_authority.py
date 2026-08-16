#!/usr/bin/env python3
"""Collect exact Sage 10.9 source boundaries for ``clu-002493``."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def declaration(line: str) -> tuple[int, str, str] | None:
    match = re.match(
        r"^(?P<indent>\s*)(?P<kind>def|class|cdef\s+class)\s+"
        r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)\b",
        line,
    )
    if not match:
        return None
    return len(match.group("indent")), match.group("kind"), match.group("name")


def boundary(
    lines: list[str], public_name: str, module: str
) -> tuple[int, int, str, list[dict[str, Any]]]:
    parts = public_name.split(".")
    selected_name = parts[-1]
    relative_parts = public_name.removeprefix(module + ".").split(".")
    owner = relative_parts[-2] if len(relative_parts) > 1 else None
    declarations = [
        (index, *parsed)
        for index, line in enumerate(lines)
        if (parsed := declaration(line)) is not None
    ]
    candidates = []
    for position, (index, indent, kind, name) in enumerate(declarations):
        if name != selected_name:
            continue
        if owner is None and indent != 0:
            continue
        if owner is not None:
            enclosing = [
                row
                for row in declarations[:position]
                if row[1] < indent and row[2].endswith("class")
            ]
            if not enclosing or enclosing[-1][3] != owner:
                continue
        candidates.append((position, index, indent, kind))
    if len(candidates) != 1:
        raise RuntimeError(
            f"expected one source declaration for {public_name}: {candidates}"
        )
    position, index, indent, kind = candidates[0]
    start = index
    while start > 0 and re.match(rf"^ {{{indent}}}@", lines[start - 1]):
        start -= 1
    end = len(lines)
    for next_index, next_indent, _next_kind, _next_name in declarations[position + 1 :]:
        if next_indent <= indent:
            end = next_index
            break
    body = "".join(lines[start:end])
    mentions = [
        {"line": line_number, "text": lines[line_number - 1].strip()}
        for line_number in range(start + 1, end + 1)
        if re.search(r"\b(?:libgap|gap)\b", lines[line_number - 1], re.IGNORECASE)
    ]
    return start + 1, end, kind, mentions


def collect(
    source_root: Path, scope_path: Path, candidates_path: Path
) -> dict[str, Any]:
    scope = json.loads(scope_path.read_text())
    selected = scope["selectedPublicNames"]
    operation_modules = {
        row["operation"]["publicName"]: row["operation"]["module"]
        for row in scope["operationBindings"]
    }
    modules = set(operation_modules.values())
    candidates = {}
    for line in candidates_path.read_text().splitlines():
        row = json.loads(line)
        if row["module"] in modules:
            candidates[row["module"]] = row
    if set(candidates) != modules:
        raise RuntimeError("public-symbol source authority is incomplete")

    files = {}
    texts = {}
    for module, row in sorted(candidates.items()):
        path = source_root / Path(row["path"]).relative_to("src")
        raw = path.read_bytes()
        if digest(raw) != row["sourceSha256"]:
            raise RuntimeError(f"pinned source hash mismatch: {row['path']}")
        lines = raw.decode().splitlines(keepends=True)
        files[row["path"]] = {
            "module": module,
            "bytes": len(raw),
            "lineCount": len(lines),
            "sha256": digest(raw),
        }
        texts[row["path"]] = lines

    definitions = {}
    for name in selected:
        module = operation_modules[name]
        row = candidates[module]
        lines = texts[row["path"]]
        start, end, kind, mentions = boundary(lines, name, module)
        body = "".join(lines[start - 1 : end]).encode()
        definitions[name] = {
            "sourcePath": row["path"],
            "declarationKind": kind,
            "lineStart": start,
            "lineEnd": end,
            "bytes": len(body),
            "sha256": digest(body),
            "lexicalGapMentions": mentions,
        }

    clue_dispositions = []
    for clue in scope["staticHistoricalClues"]:
        source = files.get(clue["path"])
        if source is None or source["sha256"] != clue["sourceBlob"]["sha256"]:
            raise RuntimeError(f"clue source authority mismatch: {clue['clueId']}")
        matches = [
            name
            for name, row in definitions.items()
            if row["sourcePath"] == clue["path"]
            and row["lineStart"] <= clue["line"] <= row["lineEnd"]
        ]
        if matches:
            smallest = min(
                matches,
                key=lambda name: (
                    definitions[name]["lineEnd"] - definitions[name]["lineStart"]
                ),
            )
            disposition = "inside-selected-definition"
            selected_definitions = [smallest]
        else:
            disposition = "selected-module-neighbor"
            selected_definitions = []
        clue_dispositions.append(
            {
                "clueId": clue["clueId"],
                "providerId": clue["providerId"],
                "sourcePath": clue["path"],
                "line": clue["line"],
                "disposition": disposition,
                "selectedDefinitions": selected_definitions,
            }
        )

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-designs-source-authority",
        "clusterId": "clu-002493",
        "sageVersion": "10.9",
        "sageGitCommit": SAGE_COMMIT,
        "sourceRoot": str(source_root),
        "files": files,
        "selectedDefinitions": definitions,
        "staticClueDispositions": clue_dispositions,
        "gates": {
            "allModulesBound": len(files) == 12,
            "allDefinitionsBound": len(definitions) == len(selected) == 29,
            "allCluesBound": len(clue_dispositions) == 58,
            "allClueSourcesExact": True,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--scope", type=Path, required=True)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    value = collect(args.source_root, args.scope, args.candidates)
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
