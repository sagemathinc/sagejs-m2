#!/usr/bin/env python3
"""Build the deterministic M1 static historical-backend attribution census.

This is deliberately a lexical census, not a dynamic call graph.  Source bytes
are read from exact Git blobs at the frozen Sage commit.  Comments and string
literals are masked before clues are recognized.  The broader raw-reference
frame is retained separately so it exactly reproduces the baseline lower-bound
counts, including references that are not executable code.
"""

from __future__ import annotations

import argparse
import bisect
import gzip
import hashlib
import io
import json
import re
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


SCHEMA_VERSION = 1
SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
SOURCE_PREFIX = "src/sage/"
SOURCE_SUFFIXES = (".py", ".pyx", ".pxd")
EXPECTED_RAW_FILE_COUNTS = {"pari": 313, "singular": 160, "gap": 194, "maxima": 21}


@dataclass(frozen=True)
class ProviderRule:
    provider: str
    module_pattern: str
    rule_id: str
    confidence: str = "high"
    forbidden: bool = False

    @property
    def regex(self) -> re.Pattern[str]:
        return re.compile(self.module_pattern)


# These are module/package identities, not guesses based on generic function
# names.  Add a rule only when the lexical namespace reliably identifies the
# historical backend or focused library.
RULES = (
    ProviderRule(
        "pari",
        r"sage\.(?:libs\.pari|interfaces\.gp)[A-Za-z0-9_]*(?:\.[A-Za-z_][\w]*)*",
        "sage-module-pari",
        forbidden=True,
    ),
    ProviderRule(
        "singular",
        r"sage\.(?:libs\.singular|interfaces\.singular)[A-Za-z0-9_]*(?:\.[A-Za-z_][\w]*)*",
        "sage-module-singular",
        forbidden=True,
    ),
    ProviderRule(
        "gap",
        r"sage\.(?:libs\.gap|interfaces\.gap)[A-Za-z0-9_]*(?:\.[A-Za-z_][\w]*)*",
        "sage-module-gap",
        forbidden=True,
    ),
    ProviderRule(
        "maxima",
        r"sage\.interfaces\.maxima[A-Za-z0-9_]*(?:\.[A-Za-z_][\w]*)*",
        "sage-module-maxima",
        forbidden=True,
    ),
    ProviderRule("gmp", r"sage\.libs\.gmp(?:\.[A-Za-z_][\w]*)*", "sage-module-gmp"),
    ProviderRule("mpfr", r"sage\.libs\.mpfr(?:\.[A-Za-z_][\w]*)*", "sage-module-mpfr"),
    ProviderRule("mpc", r"sage\.libs\.mpc(?:\.[A-Za-z_][\w]*)*", "sage-module-mpc"),
    ProviderRule(
        "flint", r"sage\.libs\.flint(?:\.[A-Za-z_][\w]*)*", "sage-module-flint"
    ),
    ProviderRule("m4ri", r"sage\.libs\.m4ri(?:\.[A-Za-z_][\w]*)*", "sage-module-m4ri"),
    ProviderRule("igraph", r"igraph(?:\.[A-Za-z_][\w]*)*", "python-package-igraph"),
    ProviderRule(
        "msolve",
        r"sage\.(?:rings\.polynomial|features)\.msolve(?:\.[A-Za-z_][\w]*)*",
        "sage-module-msolve",
    ),
    ProviderRule(
        "normaliz",
        r"PyNormaliz(?:\.[A-Za-z_][\w]*)*",
        "python-package-PyNormaliz",
    ),
    ProviderRule(
        "cddlib",
        r"sage\.geometry\.polyhedron\.backend_cdd(?:_rdf)?(?:\.[A-Za-z_][\w]*)*",
        "sage-module-cddlib",
    ),
    ProviderRule(
        "eclib", r"sage\.libs\.eclib(?:\.[A-Za-z_][\w]*)*", "sage-module-eclib"
    ),
    ProviderRule("fplll", r"fpylll(?:\.[A-Za-z_][\w]*)*", "python-package-fpylll"),
    ProviderRule(
        "primecount",
        r"primecountpy(?:\.[A-Za-z_][\w]*)*",
        "python-package-primecountpy",
    ),
    ProviderRule("ntl", r"sage\.libs\.ntl(?:\.[A-Za-z_][\w]*)*", "sage-module-ntl"),
    ProviderRule(
        "linbox", r"sage\.libs\.linbox(?:\.[A-Za-z_][\w]*)*", "sage-module-linbox"
    ),
    ProviderRule("gsl", r"sage\.libs\.gsl(?:\.[A-Za-z_][\w]*)*", "sage-module-gsl"),
    ProviderRule("ppl", r"ppl(?:\.[A-Za-z_][\w]*)*", "python-package-ppl"),
    ProviderRule("ecm", r"sage\.libs\.libecm(?:\.[A-Za-z_][\w]*)*", "sage-module-ecm"),
    ProviderRule(
        "brial",
        r"sage\.rings\.polynomial\.pbori(?:\.[A-Za-z_][\w]*)*",
        "sage-module-brial",
        "medium",
    ),
    ProviderRule("scipy", r"scipy(?:\.[A-Za-z_][\w]*)*", "python-package-scipy"),
    ProviderRule("mpmath", r"mpmath(?:\.[A-Za-z_][\w]*)*", "python-package-mpmath"),
)

RULE_BY_PROVIDER = {rule.provider: rule for rule in RULES}
COMPILED_RULES = {rule.provider: re.compile(rule.module_pattern) for rule in RULES}
RAW_PATTERNS = {
    "pari": re.compile(rb"sage\.(?:libs\.pari|interfaces\.gp)"),
    "singular": re.compile(rb"sage\.(?:libs\.singular|interfaces\.singular)"),
    "gap": re.compile(rb"sage\.(?:libs\.gap|interfaces\.gap)"),
    "maxima": re.compile(rb"sage\.interfaces\.maxima"),
}


def fail(message: str) -> None:
    raise SystemExit(message)


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_docs_path(path: Path) -> str:
    parts = path.resolve().parts
    try:
        index = parts.index("docs")
    except ValueError:
        return path.name
    return "/".join(parts[index:])


def git(repository: Path, *args: str, input_bytes: bytes | None = None) -> bytes:
    return subprocess.check_output(
        ["git", "-C", str(repository), *args], input=input_bytes
    )


def git_tree(repository: Path) -> list[dict[str, str]]:
    raw = git(
        repository, "ls-tree", "-r", "-z", "--full-tree", SAGE_COMMIT, "--", "src/sage"
    )
    records: list[dict[str, str]] = []
    for item in raw.rstrip(b"\0").split(b"\0"):
        if not item:
            continue
        metadata, raw_path = item.split(b"\t", 1)
        mode, kind, oid = metadata.decode("ascii").split()
        path = raw_path.decode("utf-8")
        if kind == "blob" and path.endswith(SOURCE_SUFFIXES):
            records.append({"mode": mode, "oid": oid, "path": path})
    return sorted(records, key=lambda value: value["path"])


def git_blobs(repository: Path, records: list[dict[str, str]]) -> dict[str, bytes]:
    process = subprocess.run(
        ["git", "-C", str(repository), "cat-file", "--batch"],
        input="".join(f"{record['oid']}\n" for record in records).encode("ascii"),
        stdout=subprocess.PIPE,
        check=True,
    )
    output = process.stdout
    cursor = 0
    result: dict[str, bytes] = {}
    for record in records:
        header_end = output.index(b"\n", cursor)
        header = output[cursor:header_end].decode("ascii").split()
        cursor = header_end + 1
        if len(header) != 3 or header[1] != "blob":
            fail(f"could not read exact blob {record['oid']}")
        size = int(header[2])
        result[record["oid"]] = output[cursor : cursor + size]
        cursor += size
        if output[cursor : cursor + 1] != b"\n":
            fail(f"malformed cat-file response for {record['oid']}")
        cursor += 1
    return result


def mask_comments_and_strings(text: str) -> str:
    """Return text with comments/string contents blanked, preserving layout."""

    chars = list(text)
    state = "code"
    quote = ""
    triple = False
    escaped = False
    index = 0
    while index < len(chars):
        char = chars[index]
        if state == "comment":
            if char == "\n":
                state = "code"
            else:
                chars[index] = " "
            index += 1
            continue
        if state == "string":
            if char == "\n":
                # A backslash-newline continues a non-triple Python/Cython
                # string.  Keep the string state so code-looking text on the
                # following physical line remains masked.
                if escaped:
                    escaped = False
                elif not triple:
                    state = "code"
                index += 1
                continue
            if escaped:
                chars[index] = " "
                escaped = False
                index += 1
                continue
            if char == "\\":
                chars[index] = " "
                escaped = True
                index += 1
                continue
            if triple and text[index : index + 3] == quote * 3:
                chars[index : index + 3] = [" ", " ", " "]
                index += 3
                state = "code"
                continue
            if not triple and char == quote:
                chars[index] = " "
                index += 1
                state = "code"
                continue
            chars[index] = " "
            index += 1
            continue

        if char == "#":
            chars[index] = " "
            state = "comment"
            index += 1
            continue
        if char in "'\"":
            quote = char
            triple = text[index : index + 3] == char * 3
            count = 3 if triple else 1
            chars[index : index + count] = [" "] * count
            index += count
            state = "string"
            escaped = False
            continue
        index += 1
    return "".join(chars)


def mask_comments_only(text: str) -> str:
    """Mask comments while retaining string literals for explicit import APIs."""

    chars = list(text)
    quote = ""
    triple = False
    escaped = False
    in_string = False
    index = 0
    while index < len(chars):
        char = chars[index]
        if in_string:
            if escaped:
                escaped = False
                index += 1
                continue
            if char == "\\":
                escaped = True
                index += 1
                continue
            if triple and text[index : index + 3] == quote * 3:
                index += 3
                in_string = False
                continue
            if not triple and char == quote:
                index += 1
                in_string = False
                continue
            index += 1
            continue
        if char == "#":
            while index < len(chars) and chars[index] != "\n":
                chars[index] = " "
                index += 1
            continue
        if char in "'\"":
            quote = char
            triple = text[index : index + 3] == char * 3
            index += 3 if triple else 1
            in_string = True
            escaped = False
            continue
        index += 1
    return "".join(chars)


PY_DEF = re.compile(
    r"^(?P<indent>\s*)(?:(?:async\s+)?def|class)\s+(?P<name>[A-Za-z_]\w*)\b"
)
CY_CLASS = re.compile(
    r"^(?P<indent>\s*)cdef\s+(?:public\s+|api\s+)*class\s+"
    r"(?P<name>[A-Za-z_]\w*)\b"
)
CY_DEF = re.compile(
    r"^(?P<indent>\s*)(?:cdef|cpdef)\s+(?:public\s+|api\s+|inline\s+)*"
    r"(?:(?:[A-Za-z_]\w*(?:\.[A-Za-z_]\w*|\[[^\]]+\]|\s*\*)*\s+)+)?(?P<name>[A-Za-z_]\w*)\s*\("
)


def source_module(path: str) -> str:
    stem = path.removeprefix("src/")
    for suffix in SOURCE_SUFFIXES:
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    if stem.endswith("/__init__"):
        stem = stem[: -len("/__init__")]
    return stem.replace("/", ".")


def lexical_scopes(masked: str, module: str) -> list[dict[str, Any]]:
    scopes: list[dict[str, Any]] = []
    stack: list[dict[str, Any]] = []
    for line_number, line in enumerate(masked.splitlines(), 1):
        if not line.strip():
            scopes.append(
                stack[-1]
                if stack
                else {"kind": "module", "qualifiedName": module, "startLine": 1}
            )
            continue
        indent = len(line) - len(line.lstrip(" \t"))
        while stack and indent <= stack[-1]["indent"]:
            stack.pop()
        owner = (
            stack[-1]
            if stack
            else {"kind": "module", "qualifiedName": module, "startLine": 1}
        )
        scopes.append({key: value for key, value in owner.items() if key != "indent"})
        match = PY_DEF.match(line) or CY_CLASS.match(line) or CY_DEF.match(line)
        if match:
            parent = stack[-1]["qualifiedName"] if stack else module
            kind = "class" if re.match(r"\s*(?:cdef\s+)?class\b", line) else "function"
            stack.append(
                {
                    "kind": kind,
                    "name": match.group("name"),
                    "qualifiedName": f"{parent}.{match.group('name')}",
                    "startLine": line_number,
                    "indent": indent,
                }
            )
    return scopes


IMPORT_FROM = re.compile(
    r"\bfrom\s+(?P<module>[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s+(?:cimport|import)\s+(?P<names>[^;]+)"
)
RELATIVE_IMPORT_FROM = re.compile(
    r"\bfrom\s+(?P<dots>\.+)(?P<module>[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)?\s+"
    r"(?:cimport|import)\s+(?P<names>[^;]+)"
)
MULTILINE_IMPORT_FROM = re.compile(
    r"\bfrom\s+(?P<module>[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s+"
    r"(?:cimport|import)\s*\((?P<body>[^)]*)\)"
)
IMPORT_MODULE = re.compile(r"(?<!from\s)\b(?:cimport|import)\s+(?P<modules>[^;]+)")
DYNAMIC_IMPORT = re.compile(
    r"\b(?P<api>lazy_import|LazyImport|import_module)\s*\(\s*(?:[rubfRUBF]*)"
    r"(?P<quote>['\"])(?P<module>[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)(?P=quote)"
    r"(?P<tail>[^)]*)\)"
)
DYNAMIC_BINDING = re.compile(
    r"^\s*,\s*(?:[rubfRUBF]*)(?P<quote>['\"])(?P<name>[A-Za-z_]\w*)(?P=quote)"
)
DYNAMIC_BINDING_LIST = re.compile(r"^\s*,\s*[\[(](?P<body>[^\])]*?)[\])]")
DYNAMIC_AS_LIST = re.compile(r"\bas_\s*=\s*[\[(](?P<body>[^\])]*?)[\])]")
DYNAMIC_AS_SINGLE = re.compile(
    r"\bas_\s*=\s*(?:[rubfRUBF]*)(?P<quote>['\"])(?P<name>[A-Za-z_]\w*)(?P=quote)"
)
LITERAL_IDENTIFIER = re.compile(
    r"(?:[rubfRUBF]*)(?P<quote>['\"])(?P<name>[A-Za-z_]\w*)(?P=quote)"
)
DYNAMIC_LHS = re.compile(r"(?P<name>[A-Za-z_]\w*)\s*=\s*$")


def dynamic_bindings(api: str, tail: str, lhs: str | None) -> list[str | None]:
    if api == "LazyImport" and lhs:
        return [lhs]
    single = DYNAMIC_BINDING.match(tail)
    if single:
        alias = DYNAMIC_AS_SINGLE.search(tail)
        return [alias.group("name") if alias else single.group("name")]
    names_match = DYNAMIC_BINDING_LIST.match(tail)
    if not names_match:
        return [None]
    names = [
        match.group("name")
        for match in LITERAL_IDENTIFIER.finditer(names_match.group("body"))
    ]
    aliases_match = DYNAMIC_AS_LIST.search(tail)
    aliases = (
        [
            match.group("name")
            for match in LITERAL_IDENTIFIER.finditer(aliases_match.group("body"))
        ]
        if aliases_match
        else []
    )
    if aliases and len(aliases) == len(names):
        return aliases
    return names or [None]


def provider_for_module(module: str) -> ProviderRule | None:
    candidates = [
        rule for rule in RULES if COMPILED_RULES[rule.provider].fullmatch(module)
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda rule: len(rule.module_pattern))


def parse_import_bindings(
    line: str, current_module: str
) -> list[tuple[ProviderRule, str | None, str]]:
    """Return (provider rule, local binding, imported module) for one line."""

    result: list[tuple[ProviderRule, str | None, str]] = []
    relative_match = RELATIVE_IMPORT_FROM.search(line)
    if relative_match:
        package = current_module.rsplit(".", 1)[0]
        level = len(relative_match.group("dots"))
        parts = package.split(".")
        base_parts = parts[: max(1, len(parts) - level + 1)]
        explicit_module = relative_match.group("module")
        if explicit_module:
            base_parts.extend(explicit_module.split("."))
        names = relative_match.group("names").strip("() ").split(",")
        for raw_name in names:
            fields = raw_name.strip().split()
            if not fields or fields[0] == "*":
                continue
            candidate = ".".join(base_parts + ([] if explicit_module else [fields[0]]))
            rule = provider_for_module(candidate)
            if rule:
                binding = (
                    fields[-1] if len(fields) >= 3 and fields[-2] == "as" else fields[0]
                )
                result.append((rule, binding, candidate))
        return result
    from_match = IMPORT_FROM.search(line)
    if from_match:
        module = from_match.group("module")
        rule = provider_for_module(module)
        if rule:
            before = len(result)
            for raw_name in from_match.group("names").strip("() ").split(","):
                fields = raw_name.strip().split()
                if not fields or fields[0] == "*":
                    continue
                binding = (
                    fields[-1] if len(fields) >= 3 and fields[-2] == "as" else fields[0]
                )
                result.append((rule, binding, module))
            if len(result) == before:
                result.append((rule, None, module))
        return result
    match = IMPORT_MODULE.search(line)
    if not match:
        return result
    for raw_module in match.group("modules").split(","):
        fields = raw_module.strip().split()
        if not fields:
            continue
        module = fields[0]
        rule = provider_for_module(module)
        if rule:
            # A plain ``import a.b`` binds only ``a``, which is not specific
            # enough to attribute later ``a.*`` uses to this provider.  An
            # explicit alias remains reliable.
            binding = (
                fields[-1]
                if len(fields) >= 3 and fields[-2] == "as"
                else module
                if "." not in module
                else None
            )
            result.append((rule, binding, module))
    return result


def clearly_rebinds(line: str, binding: str) -> bool:
    """Recognize clear writes that invalidate a provider-bound name.

    This intentionally prefers false negatives: once a clear write is seen,
    the binding is no longer attributed anywhere later in the file.
    """

    name = re.escape(binding)
    patterns = (
        rf"^\s*(?:async\s+)?(?:def|class)\s+{name}\b",
        rf"^\s*(?:(?:async\s+)?def\s+\w+|(?:cdef|cpdef)\b[^()]*)\s*\([^)]*\b{name}\b",
        rf"^\s*{name}\s*(?::[^=]+)?(?:=|\+=|-=|\*=|/=|//=|%=|\*\*=|&=|\|=|\^=|>>=|<<=)",
        rf"^\s*(?:\([^=]*\b{name}\b[^=]*\)|[^=]*,\s*\b{name}\b[^=]*)\s*=",
        rf"^\s*(?:async\s+)?for\s+{name}\s+in\b",
        rf"\bas\s+{name}\s*(?::|,|$)",
    )
    return any(re.search(pattern, line) for pattern in patterns)


def stable_id(prefix: str, *parts: Any) -> str:
    digest = sha256("\0".join(str(part) for part in parts).encode("utf-8"))[:24]
    return f"{prefix}:{digest}"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def verified_gzip_jsonl(path: Path, artifact: dict[str, Any]) -> list[dict[str, Any]]:
    compressed = path.read_bytes()
    if sha256(compressed) != artifact["compressedSha256"]:
        fail(f"Sphinx artifact digest mismatch: {path}")
    raw = gzip.decompress(compressed)
    if sha256(raw) != artifact["uncompressedSha256"]:
        fail(f"Sphinx uncompressed artifact digest mismatch: {path}")
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line]
    if len(rows) != artifact["rows"]:
        fail(f"Sphinx artifact row mismatch: {path}")
    return rows


def load_sphinx(
    sphinx_manifest_path: Path,
) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    manifest_bytes = sphinx_manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    manifest_commit = manifest.get("sageCommit") or manifest.get("target", {}).get(
        "sageCommit"
    )
    if manifest_commit != SAGE_COMMIT:
        fail("Sphinx source commit differs from frozen Sage commit")
    artifact = next(
        item
        for item in manifest["artifacts"]
        if item["name"] == "documented-python-domain-objects.jsonl.gz"
    )
    rows = verified_gzip_jsonl(sphinx_manifest_path.parent / artifact["name"], artifact)
    by_path: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        definition = (row.get("autodocEvent") or {}).get("definitionSource")
        if not definition or not definition.get("matchesPinnedSource"):
            continue
        path = definition.get("pinnedPathCandidate")
        if path:
            by_path[path].append(row)
    for records in by_path.values():
        records.sort(
            key=lambda value: (value["name"], value.get("occurrenceIndex", -1))
        )
    input_record = {
        "path": stable_docs_path(sphinx_manifest_path),
        "bytes": len(manifest_bytes),
        "sha256": sha256(manifest_bytes),
        "artifact": artifact,
    }
    return input_record, by_path


def portfolio_index(ledger_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    raw = ledger_path.read_bytes()
    content = json.loads(raw)
    rows = content.get("records") if isinstance(content, dict) else content
    if not isinstance(rows, list):
        fail("capability ledger must contain a records array")
    return {
        "path": stable_docs_path(ledger_path),
        "bytes": len(raw),
        "sha256": sha256(raw),
    }, rows


def portfolios_for_module(module: str, ledger: list[dict[str, Any]]) -> dict[str, Any]:
    matches: list[tuple[int, str]] = []
    for row in ledger:
        for root in row.get("sageSourceRoots", []):
            if module == root or module.startswith(root + "."):
                matches.append((len(root), row["id"]))
    if not matches:
        return {"status": "unresolved-no-source-root", "portfolioIds": []}
    longest = max(length for length, _ in matches)
    ids = sorted({identifier for length, identifier in matches if length == longest})
    return {
        "status": "assigned-longest-source-root"
        if len(ids) == 1
        else "unresolved-equal-specificity",
        "portfolioIds": ids,
    }


def ownership_for(
    path: str,
    module: str,
    scope: dict[str, Any],
    sphinx_by_path: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    qualified = scope["qualifiedName"]
    matches = [row for row in sphinx_by_path.get(path, []) if row["name"] == qualified]
    modules = sorted(
        {row["documentedByModule"] for row in sphinx_by_path.get(path, [])}
    )
    if len(matches) == 1:
        status = "documented-unique"
    elif matches:
        status = "unresolved-documented-multiple-occurrences"
    elif scope["kind"] == "module" and modules:
        status = "documented-module-no-symbol-scope"
    elif scope["kind"] == "module":
        status = "unresolved-undocumented-module-scope"
    else:
        status = "lexical-only-undocumented-symbol"
    return {
        "status": status,
        "lexicalScope": scope,
        "sourceModule": module,
        "documentedModules": modules,
        "documentedSymbols": [
            {
                "name": row["name"],
                "objectType": row["objectType"],
                "occurrenceIndex": row["occurrenceIndex"],
                "definitionLine": (row.get("autodocEvent") or {}).get("definitionLine"),
                "pinnedSourceSha256": (
                    (row.get("autodocEvent") or {}).get("definitionSource") or {}
                ).get("pinnedSha256"),
            }
            for row in matches
        ],
    }


def clue_record(
    *,
    provider: ProviderRule,
    kind: str,
    path: str,
    oid: str,
    source_sha: str,
    line_number: int,
    column: int,
    raw_line: str,
    match_rule: str,
    matched_text: str,
    binding: str | None,
    ownership: dict[str, Any],
    portfolios: dict[str, Any],
    provider_decision: dict[str, Any],
) -> dict[str, Any]:
    snippet_hash = sha256(raw_line.encode("utf-8"))
    clue_id = stable_id(
        "backend-clue",
        provider.provider,
        path,
        line_number,
        column,
        match_rule,
        snippet_hash,
        binding or "",
    )
    return {
        "schemaVersion": SCHEMA_VERSION,
        "clueId": clue_id,
        "provider": {
            "id": provider.provider,
            "category": provider_decision["category"],
            "decision": provider_decision["decision"],
            "runtimePolicy": provider_decision.get(
                "runtimePolicy", "eligible-subject-to-decision"
            ),
        },
        "kind": kind,
        "path": path,
        "sourceBlob": {"gitOid": oid, "sha256": source_sha},
        "line": line_number,
        "column": column,
        "snippetSha256": snippet_hash,
        "matchedTextSha256": sha256(matched_text.encode("utf-8")),
        "matchRule": match_rule,
        "confidence": provider.confidence,
        "binding": binding,
        "ownership": ownership,
        "portfolioOwnership": portfolios,
        "interpretation": "static-lexical-clue-not-dynamic-call-proof",
    }


def extract_file_clues(
    record: dict[str, str],
    content: bytes,
    sphinx_by_path: dict[str, list[dict[str, Any]]],
    ledger: list[dict[str, Any]],
    provider_decisions: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    text = content.decode("utf-8", errors="surrogateescape")
    masked = mask_comments_and_strings(text)
    comments_only = mask_comments_only(text)
    raw_lines = text.splitlines()
    masked_lines = masked.splitlines()
    module = source_module(record["path"])
    scopes = lexical_scopes(masked, module)
    portfolios = portfolios_for_module(module, ledger)
    aliases: dict[str, tuple[ProviderRule, str, str]] = {}
    clues: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    newline_offsets = [index for index, char in enumerate(text) if char == "\n"]
    dynamic_by_line: dict[
        int, list[tuple[re.Match[str], ProviderRule, list[str | None], int]]
    ] = defaultdict(list)
    multiline_import_by_line: dict[int, list[tuple[ProviderRule, str, str, int]]] = (
        defaultdict(list)
    )
    multiline_import_header_lines: set[int] = set()
    for match in MULTILINE_IMPORT_FROM.finditer(masked):
        provider = provider_for_module(match.group("module"))
        if not provider:
            continue
        header_line = bisect.bisect_left(newline_offsets, match.start("module")) + 1
        multiline_import_header_lines.add(header_line)
        body_start = match.start("body")
        for name_match in re.finditer(
            r"\b(?P<name>[A-Za-z_]\w*)(?:\s+as\s+(?P<alias>[A-Za-z_]\w*))?",
            match.group("body"),
        ):
            binding = name_match.group("alias") or name_match.group("name")
            absolute = body_start + name_match.start("name")
            line_number = bisect.bisect_left(newline_offsets, absolute) + 1
            previous_newline = (
                newline_offsets[line_number - 2] if line_number > 1 else -1
            )
            column = absolute - previous_newline - 1
            multiline_import_by_line[line_number].append(
                (provider, binding, match.group("module"), column)
            )
    for match in DYNAMIC_IMPORT.finditer(comments_only):
        # The API token must survive the comment/string mask.  This rejects
        # examples written inside docstrings while preserving the module-name
        # string argument of a real explicit import API.
        if masked[match.start("api") : match.end("api")] != match.group("api"):
            continue
        provider = provider_for_module(match.group("module"))
        if not provider:
            continue
        line_start = text.rfind("\n", 0, match.start("api")) + 1
        lhs_match = DYNAMIC_LHS.search(comments_only[line_start : match.start("api")])
        bindings = dynamic_bindings(
            match.group("api"),
            match.group("tail"),
            lhs_match.group("name") if lhs_match else None,
        )
        line_number = bisect.bisect_left(newline_offsets, match.start("module")) + 1
        previous_newline = newline_offsets[line_number - 2] if line_number > 1 else -1
        column = match.start("module") - previous_newline - 1
        dynamic_by_line[line_number].append((match, provider, bindings, column))

    def add(
        provider: ProviderRule,
        kind: str,
        line_number: int,
        column: int,
        rule: str,
        matched: str,
        binding: str | None,
    ) -> None:
        key = (provider.provider, kind, line_number, column, rule, binding)
        if key in seen:
            return
        seen.add(key)
        raw_line = raw_lines[line_number - 1] if line_number <= len(raw_lines) else ""
        scope = (
            scopes[line_number - 1]
            if line_number <= len(scopes)
            else {"kind": "module", "qualifiedName": module, "startLine": 1}
        )
        clues.append(
            clue_record(
                provider=provider,
                kind=kind,
                path=record["path"],
                oid=record["oid"],
                source_sha=sha256(content),
                line_number=line_number,
                column=column,
                raw_line=raw_line,
                match_rule=rule,
                matched_text=matched,
                binding=binding,
                ownership=ownership_for(record["path"], module, scope, sphinx_by_path),
                portfolios=portfolios,
                provider_decision=provider_decisions[provider.provider],
            )
        )

    for line_number, line in enumerate(masked_lines, 1):
        line_identifiers = set(re.findall(r"\b[A-Za-z_]\w*\b", line))
        current_scope = (
            scopes[line_number - 1]
            if line_number <= len(scopes)
            else {"qualifiedName": module}
        )
        for binding in sorted(set(aliases).intersection(line_identifiers)):
            if clearly_rebinds(line, binding):
                del aliases[binding]
        for provider, binding, imported_module, column in multiline_import_by_line.get(
            line_number, []
        ):
            aliases[binding] = (
                provider,
                current_scope["qualifiedName"],
                current_scope["kind"],
            )
            add(
                provider,
                "import",
                line_number,
                column,
                f"{provider.rule_id}:multiline-import-binding",
                imported_module,
                binding,
            )
        for dynamic, provider, bindings, column in dynamic_by_line.get(line_number, []):
            for binding in bindings:
                if binding:
                    aliases[binding] = (
                        provider,
                        current_scope["qualifiedName"],
                        current_scope["kind"],
                    )
                add(
                    provider,
                    "dynamic-import",
                    line_number,
                    column,
                    f"{provider.rule_id}:explicit-{dynamic.group('api')}",
                    dynamic.group("module"),
                    binding,
                )
        imported = (
            parse_import_bindings(line, module)
            if "import" in line and line_number not in multiline_import_header_lines
            else []
        )
        for provider, binding, imported_module in imported:
            if binding:
                aliases[binding] = (
                    provider,
                    current_scope["qualifiedName"],
                    current_scope["kind"],
                )
            column = max(0, line.find(imported_module))
            add(
                provider,
                "import",
                line_number,
                column,
                f"{provider.rule_id}:import-binding",
                imported_module,
                binding,
            )

        import_spans: list[tuple[int, int]] = []
        for match in (
            IMPORT_FROM.search(line),
            RELATIVE_IMPORT_FROM.search(line),
            IMPORT_MODULE.search(line),
        ):
            if match:
                import_spans.append(match.span())
        if "sage." in line or "scipy" in line or "mpmath" in line:
            for provider in RULES:
                if provider.rule_id.startswith("python-package-"):
                    continue
                for match in COMPILED_RULES[provider.provider].finditer(line):
                    if any(start <= match.start() < end for start, end in import_spans):
                        continue
                    add(
                        provider,
                        "module-reference",
                        line_number,
                        match.start(),
                        f"{provider.rule_id}:qualified-reference",
                        match.group(0),
                        None,
                    )

        if imported:
            continue
        for binding in sorted(set(aliases).intersection(line_identifiers)):
            provider, import_scope, import_scope_kind = aliases[binding]
            use_scope = current_scope["qualifiedName"]
            if import_scope_kind == "class" and use_scope != import_scope:
                continue
            if use_scope != import_scope and not use_scope.startswith(
                import_scope + "."
            ):
                continue
            uses = re.compile(rf"\b{re.escape(binding)}\s*(?P<operator>[.(])")
            for use in uses.finditer(line):
                kind = "call" if use.group("operator") == "(" else "attribute-access"
                add(
                    provider,
                    kind,
                    line_number,
                    use.start(),
                    f"{provider.rule_id}:bound-name-use",
                    use.group(0),
                    binding,
                )

    return sorted(
        clues,
        key=lambda value: (
            value["path"],
            value["line"],
            value["column"],
            value["provider"]["id"],
            value["matchRule"],
            value["clueId"],
        ),
    )


SEAM_RULES: dict[str, tuple[tuple[str, str], ...]] = {
    "pari": (
        (
            r"number_field|number_fields|class_group|unit_group",
            "number-field ideals, class groups, and unit groups",
        ),
        (r"galois", "Galois groups and field automorphisms"),
        (r"padic|local", "p-adic and local-field arithmetic"),
        (r"elliptic", "elliptic-curve arithmetic and invariants"),
        (r"modular|modform", "modular forms and modular-symbol arithmetic"),
    ),
    "singular": (
        (r"multi_polynomial|groebner|ideal", "Groebner bases, ideals, and elimination"),
        (r"module|syzyg|resolution", "polynomial modules, syzygies, and resolutions"),
        (
            r"scheme|algebraic_geometry",
            "computational algebraic-geometry ideal operations",
        ),
    ),
    "gap": (
        (r"permutation|perm_gps", "permutation groups, actions, stabilizers, and BSGS"),
        (r"finitely_presented|free_group", "finitely presented groups and rewriting"),
        (r"matrix_gps|matrix_group", "matrix-group construction and recognition"),
        (
            r"character|class_function|representation",
            "characters, class functions, and representations",
        ),
        (r"abelian|polycyclic", "abelian and polycyclic group algorithms"),
    ),
    "maxima": (
        (r"integral|integration", "symbolic integration"),
        (r"limit", "symbolic limits"),
        (r"solve|equation", "symbolic equation solving"),
        (r"calculus|derivative", "symbolic calculus"),
        (r"symbolic|expression|simpl", "expression simplification and assumptions"),
    ),
}


def seam_for(provider: str, module: str) -> tuple[str, str, str]:
    for pattern, description in SEAM_RULES[provider]:
        if re.search(pattern, module):
            return pattern, description, "low"
    return (
        "provider-specific-unclassified",
        f"unclassified {provider.upper()}-backed algorithm or data seam",
        "low",
    )


def build_replacement_queue(clues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(
        list
    )
    focused_by_path: dict[str, set[str]] = defaultdict(set)
    for clue in clues:
        provider = clue["provider"]["id"]
        if provider not in RAW_PATTERNS:
            focused_by_path[clue["path"]].add(provider)
    for clue in clues:
        provider = clue["provider"]["id"]
        if provider not in RAW_PATTERNS:
            continue
        module = clue["ownership"]["sourceModule"]
        pattern, description, confidence = seam_for(provider, module)
        portfolio_ids = clue["portfolioOwnership"]["portfolioIds"] or ["unresolved"]
        for portfolio_id in portfolio_ids:
            groups[(provider, portfolio_id, pattern, description, confidence)].append(
                clue
            )
    result: list[dict[str, Any]] = []
    for (
        provider,
        portfolio_id,
        pattern,
        description,
        confidence,
    ), rows in sorted(groups.items()):
        paths = sorted({row["path"] for row in rows})
        documented = sorted(
            {
                symbol["name"]
                for row in rows
                for symbol in row["ownership"]["documentedSymbols"]
            }
        )
        focused = sorted({item for path in paths for item in focused_by_path[path]})
        result.append(
            {
                "schemaVersion": SCHEMA_VERSION,
                "workItemId": stable_id(
                    "backend-replacement",
                    provider,
                    portfolio_id,
                    pattern,
                    description,
                ),
                "historicalProvider": provider,
                "portfolioId": portfolio_id,
                "candidateAlgorithmDataSeam": {
                    "description": description,
                    "classificationRule": f"source-module-regex:{pattern}",
                    "confidence": confidence,
                    "status": "unreviewed-heuristic-do-not-schedule",
                },
                "evidence": {
                    "clues": len(rows),
                    "sourceFiles": paths,
                    "documentedSymbols": documented,
                    "observedFocusedProvidersInSameFiles": focused,
                },
                "replacementRoute": {
                    "status": "unresolved-requires-algorithm-and-data-boundary-review",
                    "selectedRuntimeProvider": None,
                    "requiredArchitecture": "Sage.js-owned representations and algorithms, optionally using an eligible focused library after provider review",
                    "prohibitedRuntimeProviders": sorted(RAW_PATTERNS),
                    "nextEvidence": [
                        "identify the exact algorithm and publication/source provenance",
                        "specify Sage.js-owned input/output representations and certificates",
                        "establish differential oracles and a representative benchmark ladder",
                        "select typed Python, @native, or an independently eligible focused library",
                    ],
                },
                "interpretation": "replacement planning queue, not permission to depend on the historical backend",
            }
        )
    return result


def summarize(
    clues: list[dict[str, Any]], raw_counts: dict[str, int]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    provider_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    module_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    portfolio_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for clue in clues:
        provider_groups[clue["provider"]["id"]].append(clue)
        module_groups[clue["ownership"]["sourceModule"]].append(clue)
        ids = clue["portfolioOwnership"]["portfolioIds"] or ["unresolved"]
        for identifier in ids:
            portfolio_groups[identifier].append(clue)

    def summary(
        identifier: str, rows: list[dict[str, Any]], dimension: str
    ) -> dict[str, Any]:
        providers = Counter(row["provider"]["id"] for row in rows)
        return {
            "schemaVersion": SCHEMA_VERSION,
            dimension: identifier,
            "clues": len(rows),
            "sourceFiles": len({row["path"] for row in rows}),
            "providers": dict(sorted(providers.items())),
            "documentedSymbols": len(
                {
                    symbol["name"]
                    for row in rows
                    for symbol in row["ownership"]["documentedSymbols"]
                }
            ),
            "unresolvedOwnershipClues": sum(
                1 for row in rows if row["ownership"]["status"].startswith("unresolved")
            ),
        }

    provider_summary = []
    for provider in sorted(RULE_BY_PROVIDER):
        rows = provider_groups[provider]
        row = summary(provider, rows, "providerId")
        row["rawDirectReferenceFileLowerBound"] = raw_counts.get(provider)
        provider_summary.append(row)
    return (
        provider_summary,
        [
            summary(module, rows, "module")
            for module, rows in sorted(module_groups.items())
        ],
        [
            summary(portfolio, rows, "portfolioId")
            for portfolio, rows in sorted(portfolio_groups.items())
        ],
    )


def gzip_bytes(data: bytes) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=output, compresslevel=9, mtime=0
    ) as stream:
        stream.write(data)
    return output.getvalue()


def write_jsonl_gzip(
    output: Path, name: str, rows: Iterable[dict[str, Any]]
) -> dict[str, Any]:
    ordered = list(rows)
    raw = "".join(canonical_json(row) + "\n" for row in ordered).encode("utf-8")
    compressed = gzip_bytes(raw)
    path = output / name
    path.write_bytes(compressed)
    return {
        "name": name,
        "rows": len(ordered),
        "compressedBytes": len(compressed),
        "compressedSha256": sha256(compressed),
        "uncompressedBytes": len(raw),
        "uncompressedSha256": sha256(raw),
        "compression": "gzip-level-9-mtime-0-empty-filename",
    }


def providers_input(path: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    raw = path.read_bytes()
    content = json.loads(raw)
    decisions = {row["id"]: row for row in content["decisions"]}
    for rule in RULES:
        if rule.provider not in decisions:
            fail(f"provider rule has no providers.json decision: {rule.provider}")
        decision = decisions[rule.provider]
        if rule.forbidden and decision.get("runtimePolicy") != "forbidden":
            fail(
                f"historical provider is not fail-closed in providers.json: {rule.provider}"
            )
    if set(content.get("forbiddenRuntimeProviders", [])) != set(RAW_PATTERNS):
        fail("providers.json forbidden runtime set differs from extractor policy")
    return {
        "path": stable_docs_path(path),
        "bytes": len(raw),
        "sha256": sha256(raw),
    }, decisions


def ensure_queue_fail_closed(
    queue: list[dict[str, Any]], decisions: dict[str, dict[str, Any]]
) -> None:
    for row in queue:
        provider = row["historicalProvider"]
        route = row["replacementRoute"]
        if decisions[provider].get("runtimePolicy") != "forbidden":
            fail(f"replacement queue provider is not forbidden: {provider}")
        if route["selectedRuntimeProvider"] in RAW_PATTERNS:
            fail(f"replacement queue selects forbidden runtime provider: {provider}")
        if set(route["prohibitedRuntimeProviders"]) != set(RAW_PATTERNS):
            fail(
                "replacement queue does not prohibit every forbidden runtime provider: "
                f"{provider}"
            )


def generate(repository: Path, docs_root: Path, output: Path) -> dict[str, Any]:
    if git(repository, "cat-file", "-t", SAGE_COMMIT).strip() != b"commit":
        fail(f"Sage repository lacks frozen commit {SAGE_COMMIT}")
    providers_record, decisions = providers_input(docs_root / "providers.json")
    extractor_path = Path(__file__).resolve()
    extractor_bytes = extractor_path.read_bytes()
    extractor_record = {
        "path": stable_docs_path(extractor_path),
        "bytes": len(extractor_bytes),
        "sha256": sha256(extractor_bytes),
    }
    ledger_record, ledger = portfolio_index(docs_root / "capability-ledger.seed.json")
    sphinx_record, sphinx_by_path = load_sphinx(
        docs_root / "generated/sage-10.9/sphinx/sphinx-manifest.json"
    )
    tree = git_tree(repository)
    blobs = git_blobs(repository, tree)
    raw_files: dict[str, list[str]] = {provider: [] for provider in RAW_PATTERNS}
    clues: list[dict[str, Any]] = []
    file_rows: list[dict[str, Any]] = []
    for record in tree:
        content = blobs[record["oid"]]
        raw_providers = sorted(
            provider
            for provider, pattern in RAW_PATTERNS.items()
            if pattern.search(content)
        )
        for provider in raw_providers:
            raw_files[provider].append(record["path"])
        file_clues = extract_file_clues(
            record, content, sphinx_by_path, ledger, decisions
        )
        clues.extend(file_clues)
        if raw_providers or file_clues:
            file_rows.append(
                {
                    "schemaVersion": SCHEMA_VERSION,
                    "path": record["path"],
                    "sourceModule": source_module(record["path"]),
                    "sourceBlob": {"gitOid": record["oid"], "sha256": sha256(content)},
                    "rawDirectReferenceProviders": raw_providers,
                    "lexicalClueCounts": dict(
                        sorted(
                            Counter(row["provider"]["id"] for row in file_clues).items()
                        )
                    ),
                    "portfolioOwnership": portfolios_for_module(
                        source_module(record["path"]), ledger
                    ),
                }
            )
    raw_counts = {provider: len(paths) for provider, paths in raw_files.items()}
    if raw_counts != EXPECTED_RAW_FILE_COUNTS:
        fail(
            f"raw direct-reference lower bounds changed: {raw_counts} != {EXPECTED_RAW_FILE_COUNTS}"
        )
    clues.sort(
        key=lambda value: (
            value["path"],
            value["line"],
            value["column"],
            value["provider"]["id"],
            value["matchRule"],
            value["clueId"],
        )
    )
    queue = build_replacement_queue(clues)
    ensure_queue_fail_closed(queue, decisions)
    provider_summary, module_summary, portfolio_summary = summarize(clues, raw_counts)

    output.mkdir(parents=True, exist_ok=True)
    for old in output.glob("*.jsonl.gz"):
        old.unlink()
    artifacts = [
        write_jsonl_gzip(output, "backend-clues.jsonl.gz", clues),
        write_jsonl_gzip(output, "backend-files.jsonl.gz", file_rows),
        write_jsonl_gzip(output, "replacement-work-queue.jsonl.gz", queue),
        write_jsonl_gzip(output, "summary-by-provider.jsonl.gz", provider_summary),
        write_jsonl_gzip(output, "summary-by-module.jsonl.gz", module_summary),
        write_jsonl_gzip(output, "summary-by-portfolio.jsonl.gz", portfolio_summary),
    ]
    kinds = Counter(row["kind"] for row in clues)
    ownership = Counter(row["ownership"]["status"] for row in clues)
    provider_clues = Counter(row["provider"]["id"] for row in clues)
    historical_clues = [row for row in clues if row["provider"]["id"] in RAW_PATTERNS]
    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "artifactKind": "m1-static-historical-backend-attribution",
        "target": {"sageVersion": "10.9", "sageCommit": SAGE_COMMIT},
        "authority": {
            "source": "exact Git tree and blob objects at target.sageCommit",
            "rawReferenceFrame": "exact baseline-compatible literal lower bound over src/sage .py/.pyx/.pxd",
            "clues": "conservative lexical import/call/attribute evidence after masking comments and strings",
            "nonClaim": "not an executed, transitive, or complete dynamic call graph",
            "replacementQueue": "generated low-confidence candidate seams requiring human source/algorithm review before scheduling",
        },
        "inputs": {
            "extractor": extractor_record,
            "providers": providers_record,
            "portfolioLedger": ledger_record,
            "sphinx": sphinx_record,
        },
        "providerRules": [
            {
                "providerId": rule.provider,
                "modulePattern": rule.module_pattern,
                "matchRule": rule.rule_id,
                "confidence": rule.confidence,
                "forbidden": rule.forbidden,
            }
            for rule in RULES
        ],
        "frameCounts": {
            "sourceFilesPyPyxPxd": len(tree),
            "rawDirectReferenceFiles": raw_counts,
            "rawDirectReferenceFileUnion": len(
                {path for paths in raw_files.values() for path in paths}
            ),
            "filesWithAnyRetainedLexicalClue": len({row["path"] for row in clues}),
            "filesWithHistoricalBackendClue": len(
                {row["path"] for row in historical_clues}
            ),
        },
        "counts": {
            "clues": len(clues),
            "historicalBackendClues": len(historical_clues),
            "focusedLibraryClues": len(clues) - len(historical_clues),
            "cluesByProvider": dict(sorted(provider_clues.items())),
            "cluesByKind": dict(sorted(kinds.items())),
            "cluesByOwnership": dict(sorted(ownership.items())),
            "fileRecords": len(file_rows),
            "replacementWorkItems": len(queue),
            "providerSummaries": len(provider_summary),
            "moduleSummaries": len(module_summary),
            "portfolioSummaries": len(portfolio_summary),
        },
        "policyGates": {
            "forbiddenProvidersMatchProvidersJson": True,
            "replacementQueueSelectsNoForbiddenRuntime": True,
            "allRulesHaveProviderDecisions": True,
            "rawLowerBoundsMatchFrozenBaseline": True,
        },
        "limitations": [
            "Lexical evidence misses dynamic dispatch, aliases imported through unrelated facade modules, generated code, and runtime-selected providers.",
            "A retained clue establishes only that source mentions or uses a provider-bound name; it does not establish that every execution reaches the provider.",
            "Cython/Python indentation supplies conservative lexical scope ownership; unmatched local scopes remain explicitly lexical-only or unresolved.",
            "Portfolio ownership uses the longest explicit capability-ledger source-root prefix and remains unresolved on absent or tied roots.",
            "Focused-library clues are restricted to provider-identifying namespaces; generic mathematical names are never attributed.",
            "A clear rebinding invalidates a provider alias for the remainder of its file; this conservative rule can omit later uses after unrelated nested-scope writes.",
            "Replacement seam labels are low-confidence source-module heuristics, explicitly unreviewed, and may describe conversions or data adapters rather than algorithms.",
        ],
        "artifacts": artifacts,
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode(
        "utf-8"
    )
    (output / "manifest.json").write_bytes(manifest_bytes)
    return manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-repository", type=Path, required=True)
    parser.add_argument(
        "--docs-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1]
        / "generated/sage-10.9/backend-attribution",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    manifest = generate(
        args.sage_repository.resolve(), args.docs_root.resolve(), args.output.resolve()
    )
    print(
        canonical_json(
            {
                "output": str(args.output),
                "frameCounts": manifest["frameCounts"],
                "counts": manifest["counts"],
            }
        )
    )


if __name__ == "__main__":
    main()
