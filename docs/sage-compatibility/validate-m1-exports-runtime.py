#!/usr/bin/env python3
"""Test the static export resolver and compare it with the local Sage 10.9 runtime."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path


EXPECTED_SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
EXPECTED_RUNTIME_VERSION = "10.9.post1"
EXPECTED_PINNED_ROOT_HASH = (
    "92aa73f2b7f266e0834cec06e3036a655ca743b1983d9995f30e531fe26be542"
)
EXPECTED_RUNTIME_ROOT_HASH = (
    "12b0620207763f348ed026b040fb63a4cf1fac78829e80aa96e50a7751518072"
)
EXPECTED_UNAVAILABLE = {
    "module": "sage.libs.eclib.all",
    "error": "ModuleNotFoundError",
    "missingModule": "sage.libs.eclib.mwrank",
}


def fail(message: str) -> None:
    raise SystemExit(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_extractor():
    path = Path(__file__).with_name("extract-m1-exports.py")
    spec = importlib.util.spec_from_file_location("extract_m1_exports", path)
    if spec is None or spec.loader is None:
        fail(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf8")


def self_test() -> dict:
    """Exercise ordering, ordinary-source stars, explicit all, and lazy aliases."""

    extractor = load_extractor()
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        write(
            root / "src/sage/all.py",
            "from sage.first.all import *\nfrom sage.explicit import *\n"
            "if sys.platform != 'win32':\n"
            "    from sage.conditional import conditional_name\n",
        )
        write(
            root / "src/sage/first/all.py",
            """from sage.base import *
del restored
from sage.later.all import *
from sage.base import removed
del removed
from sage.misc.lazy_import import lazy_import
lazy_import('sage.target', ['source_a', 'source_b'], as_=['alias_a', 'alias_b'])
del lazy_import
""",
        )
        write(root / "src/sage/later/all.py", "from sage.base import restored\n")
        write(root / "src/sage/base.py", "restored = 1\nordinary = 2\n_private = 3\n")
        write(
            root / "src/sage/explicit.py",
            "selected = 1\nignored = 2\n__all__ = ['selected']\n",
        )
        write(root / "src/sage/conditional.py", "conditional_name = 1\n")
        result = extractor.extract(root)
    by_module = {record["module"]: record for record in result["records"]}
    root_names = by_module["sage.all"]["resolvedPublicNames"]
    expected = [
        "alias_a",
        "alias_b",
        "conditional_name",
        "ordinary",
        "restored",
        "selected",
    ]
    if root_names != expected:
        fail(f"export resolver self-test failed: {root_names} != {expected}")
    provenance = {
        item["name"]: item for item in by_module["sage.all"]["resolvedPublicBindings"]
    }
    restored = provenance["restored"]
    if restored["origin"]["module"] != "sage.later.all":
        fail(f"ordered reintroduction provenance is wrong: {restored}")
    if [edge["module"] for edge in restored["starImportPath"]] != [
        "sage.first.all",
        "sage.all",
    ]:
        fail(f"star provenance path is wrong: {restored}")
    conditional = provenance["conditional_name"]["origin"]
    if conditional["conditional"] is not True or conditional["conditions"] != [
        "sys.platform != 'win32'"
    ]:
        fail(f"direct conditional provenance is wrong: {conditional}")
    return {
        "resolvedRootNames": len(root_names),
        "directConditionalProvenance": True,
        "orderedDeleteThenStarReintroduction": True,
        "deleteAfterBinding": True,
        "explicitAll": True,
        "lazyAliases": True,
        "provenancePath": True,
    }


def validate_runtime(sage_source: Path, artifact: Path) -> dict:
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=sage_source,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if head != EXPECTED_SAGE_COMMIT:
        fail(f"expected pinned Sage commit {EXPECTED_SAGE_COMMIT}; found {head}")
    records = [
        json.loads(line) for line in artifact.read_text(encoding="utf8").splitlines()
    ]
    if len(records) != 171:
        fail(f"expected 171 all.py records; found {len(records)}")

    import sage
    import sage.version

    if sage.version.version != EXPECTED_RUNTIME_VERSION:
        fail(
            f"runtime must be Sage {EXPECTED_RUNTIME_VERSION}; found {sage.version.version}"
        )
    if not sys.platform.startswith("linux") or hasattr(sys, "gettotalrefcount"):
        fail("runtime validation requires the Linux non-pydebug CPython profile")
    runtime_root = Path(sage.__file__).parent
    exact_files = []
    mismatched_files = []
    for record in records:
        source_path = sage_source / record["path"]
        runtime_path = runtime_root.parent / record["path"].removeprefix("src/")
        if not runtime_path.is_file():
            fail(f"runtime source is missing {runtime_path}")
        if sha256(source_path) == sha256(runtime_path):
            exact_files.append(record["path"])
        else:
            mismatched_files.append(record["path"])
    if mismatched_files != ["src/sage/all.py"] or len(exact_files) != 170:
        fail(
            "runtime source identity changed: "
            f"{len(exact_files)} exact files; mismatches={mismatched_files}"
        )
    pinned_root = sage_source / "src/sage/all.py"
    installed_root = runtime_root / "all.py"
    if sha256(pinned_root) != EXPECTED_PINNED_ROOT_HASH:
        fail("pinned sage/all.py hash changed")
    if sha256(installed_root) != EXPECTED_RUNTIME_ROOT_HASH:
        fail("approved private-only runtime sage/all.py patch changed")

    warnings.filterwarnings("ignore", category=FutureWarning)
    sage_all = importlib.import_module("sage.all")
    conditional = ["alarm", "cancel_alarm", "deprecationWarning"]
    absent_conditionals = [name for name in conditional if not hasattr(sage_all, name)]
    if absent_conditionals:
        fail(f"Linux release profile is missing conditionals {absent_conditionals}")

    mismatches = []
    unavailable = []
    validated = 0
    for record in records:
        try:
            module = importlib.import_module(record["module"])
        except BaseException as error:
            unavailable.append(
                {
                    "module": record["module"],
                    "error": type(error).__name__,
                    "missingModule": getattr(error, "name", None),
                    "message": str(error),
                }
            )
            continue
        actual = {name for name in vars(module) if not name.startswith("_")}
        expected = set(record["resolvedPublicNames"])
        if actual != expected:
            mismatches.append(
                {
                    "module": record["module"],
                    "missingFromStatic": sorted(actual - expected),
                    "extraInStatic": sorted(expected - actual),
                }
            )
        else:
            validated += 1
    normalized_unavailable = [
        {key: item[key] for key in ("module", "error", "missingModule")}
        for item in unavailable
    ]
    if normalized_unavailable != [EXPECTED_UNAVAILABLE]:
        fail(f"unexpected unavailable runtime modules: {unavailable}")
    if mismatches:
        fail(f"runtime export mismatch: {json.dumps(mismatches, indent=2)}")
    if validated != 170:
        fail(f"expected 170 runtime-validated modules; found {validated}")
    return {
        "sageVersion": sage.version.version,
        "sageCommit": head,
        "profile": "linux-cpython-release",
        "sourceIdentity": {
            "byteIdenticalAllModules": len(exact_files),
            "approvedPrivateOnlyRootPatch": mismatched_files,
        },
        "conditionalBindingsPresent": conditional,
        "conditionalVariants": {
            "windowsCpythonReleaseAbsent": ["alarm", "cancel_alarm"],
            "linuxCpythonPydebugAbsent": ["deprecationWarning"],
        },
        "runtimeValidatedModules": validated,
        "runtimeUnavailableModules": unavailable,
        "nameMismatches": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-source", type=Path)
    parser.add_argument("--artifact", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--self-test-only", action="store_true")
    args = parser.parse_args()
    report = {"selfTest": self_test()}
    if not args.self_test_only:
        if args.sage_source is None or args.artifact is None:
            parser.error(
                "--sage-source and --artifact are required unless --self-test-only is used"
            )
        report["runtime"] = validate_runtime(args.sage_source, args.artifact)
    content = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.check and args.output is None:
        parser.error("--check requires --output")
    if args.output is not None:
        if args.check:
            if not args.output.is_file() or args.output.read_text() != content:
                fail(f"runtime validation receipt drift: {args.output}")
        else:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(content)
    print(content, end="")


if __name__ == "__main__":
    main()
