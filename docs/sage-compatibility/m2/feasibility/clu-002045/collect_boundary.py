#!/usr/bin/env python3
"""Measure the Sage MPFI and current Sage.js representation boundary."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import subprocess
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(path: Path, normalized: str) -> dict[str, Any]:
    return {"path": normalized, "bytes": path.stat().st_size, "sha256": sha256(path)}


def command(*args: str) -> str:
    return subprocess.run(args, text=True, capture_output=True, check=True).stdout


def package_version(prefix: Path, package: str) -> dict[str, str]:
    matches = sorted((prefix / "conda-meta").glob(f"{package}-*.json"))
    if len(matches) != 1:
        raise RuntimeError(
            f"expected one {package} package record, found {len(matches)}"
        )
    value = json.loads(matches[0].read_text(encoding="utf-8"))
    return {"name": value["name"], "version": value["version"], "build": value["build"]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo_root.resolve()
    prefix = args.sage_prefix.resolve()
    rings = prefix / "lib/python3.12/site-packages/sage/rings"
    complex_dso = next(rings.glob("complex_interval.cpython-*-x86_64-linux-gnu.so"))
    real_dso = next(rings.glob("real_mpfi.cpython-*-x86_64-linux-gnu.so"))

    needed = re.findall(
        r"Shared library: \[([^]]+)\]", command("readelf", "-d", str(complex_dso))
    )
    ldd_paths: dict[str, Path] = {}
    for line in command("ldd", str(complex_dso)).splitlines():
        match = re.match(r"\s*(\S+) => (\S+) ", line)
        if match and match.group(2) != "not":
            ldd_paths[match.group(1)] = Path(match.group(2)).resolve()
    direct_dependencies = []
    for name in needed:
        path = ldd_paths.get(name)
        if path is None:
            direct_dependencies.append({"soname": name, "path": None})
        else:
            direct_dependencies.append(
                {
                    "soname": name,
                    **receipt(
                        path,
                        f"$SAGE_PREFIX/lib/{path.name}"
                        if prefix in path.parents
                        else str(path),
                    ),
                }
            )

    undefined = []
    for line in command("readelf", "-Ws", str(complex_dso)).splitlines():
        columns = line.split()
        if "UND" not in columns or not columns:
            continue
        symbol = columns[-1].split("@", 1)[0]
        if symbol.startswith(("mpfi_", "mpfr_", "__gmp")):
            undefined.append(symbol)
    undefined = sorted(set(undefined))

    sage_files = {
        "fieldSource": rings / "complex_interval_field.py",
        "elementSource": rings / "complex_interval.pyx",
        "complexDso": complex_dso,
        "realDso": real_dso,
    }
    normalized_sage_files = {
        key: receipt(path, f"$SAGE_PREFIX/{path.relative_to(prefix).as_posix()}")
        for key, path in sage_files.items()
    }

    sagejs_files = {
        "realComplexPython": repo / "src/baselib/real_complex.py",
        "floatingAdapter": repo / "packages/flint/src/floating.c",
        "nativeTypes": repo / "packages/flint/include/sagejs/native.h",
    }
    source_text = sagejs_files["realComplexPython"].read_text(encoding="utf-8")
    floating_text = sagejs_files["floatingAdapter"].read_text(encoding="utf-8")
    native_text = sagejs_files["nativeTypes"].read_text(encoding="utf-8")
    mpmath_root = repo / "src/lib/mpmath"
    mpmath_files = sorted(path for path in mpmath_root.rglob("*.py") if path.is_file())
    mpmath_tree = command(
        "git", "-C", str(repo), "rev-parse", "HEAD:src/lib/mpmath"
    ).strip()
    libmpi_text = (mpmath_root / "libmp/libmpi.py").read_text(encoding="utf-8")
    ctx_iv_text = (mpmath_root / "ctx_iv.py").read_text(encoding="utf-8")
    normalized_sagejs_files = {
        key: receipt(path, path.relative_to(repo).as_posix())
        for key, path in sagejs_files.items()
    }

    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-representation-boundary-measurement",
        "clusterId": "clu-002045",
        "authority": {
            "sage": "installed pinned Sage 10.9 source and ELF objects",
            "sageJs": "source inspection at the measured branch commit",
            "limitations": [
                "ELF undefined symbols establish a native library boundary, not which selected Python method caused each call.",
                "The source scan establishes absent Sage-compatible public interval parent/element APIs; it does not deny the bundled mpmath.iv interval representation.",
                "FLINT Arb/ACB use midpoint-radius balls, while Sage ComplexIntervalField elements are axis-aligned products of MPFI endpoint intervals; equivalence requires an explicit conversion and rounding contract.",
            ],
        },
        "environment": {
            "hostname": platform.node(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "sagePrefix": "$SAGE_PREFIX",
        },
        "inputs": {
            "collectorPath": Path(__file__).relative_to(repo).as_posix(),
            "collectorSha256": sha256(Path(__file__)),
            "sageJsCommit": command(
                "git", "-C", str(repo), "rev-parse", "HEAD"
            ).strip(),
        },
        "sagePackages": [
            package_version(prefix, "gmp"),
            package_version(prefix, "libflint"),
            package_version(prefix, "mpfi"),
            package_version(prefix, "mpfr"),
        ],
        "sageFiles": normalized_sage_files,
        "complexIntervalDirectNeeded": direct_dependencies,
        "complexIntervalUndefinedArithmeticSymbols": {
            "count": len(undefined),
            "symbols": undefined,
            "byPrefix": {
                "gmp": sum(name.startswith("__gmp") for name in undefined),
                "mpfi": sum(name.startswith("mpfi_") for name in undefined),
                "mpfr": sum(name.startswith("mpfr_") for name in undefined),
            },
        },
        "sageJsFiles": normalized_sagejs_files,
        "sageJsMpmathInterval": {
            "version": "1.3.0",
            "treeGitObject": mpmath_tree,
            "pythonFiles": len(mpmath_files),
            "bytes": sum(path.stat().st_size for path in mpmath_files),
            "treeContentSha256": hashlib.sha256(
                b"".join(path.read_bytes() for path in mpmath_files)
            ).hexdigest(),
            "publicIvContext": "iv = MPIntervalContext()"
            in (mpmath_root / "__init__.py").read_text(encoding="utf-8"),
            "directedEndpointArithmetic": "round_floor" in libmpi_text
            and "round_ceiling" in libmpi_text,
            "rectangularComplexType": "class ivmpc" in ctx_iv_text,
            "runtimeMeasurement": receipt(
                repo
                / "docs/sage-compatibility/m2/feasibility/clu-002045/sagejs-measurement.json",
                "sagejs-measurement.json",
            ),
        },
        "sageJsSourceFacts": {
            "realFieldClassPresent": "class RealField_class" in source_text,
            "complexFieldClassPresent": "class ComplexField_class" in source_text,
            "realIntervalFieldAbsent": "RealIntervalField" not in source_text,
            "complexIntervalFieldAbsent": "ComplexIntervalField" not in source_text,
            "nativeRealIsMpfrPoint": "mpfr_t value" in native_text,
            "nativeComplexIsMpcPoint": "mpc_t value" in native_text,
            "pointConstructionUsesRoundToNearest": "mpfr_set_str(real->value, text, 10, MPFR_RNDN)"
            in floating_text,
            "adapterIncludesArb": "#include <flint/arb.h>" in floating_text,
            "adapterIncludesAcb": "#include <flint/acb.h>" in floating_text,
            "sageCompatibleRealIntervalApiAbsent": "RealIntervalField"
            not in source_text,
            "sageCompatibleComplexIntervalApiAbsent": "ComplexIntervalField"
            not in source_text,
        },
        "conclusion": {
            "selectedParentSurfaceIsLeafImplementable": False,
            "missingPrerequisite": "Sage-compatible outward-rounded real interval and rectangular complex interval parent/element APIs with coercion, endpoints, containment, transcendental enclosures, and printing",
            "ordinaryPythonWithinCurrentRuntimeIsSufficient": True,
            "reason": "The bundled source-owned mpmath.iv context implements directed endpoint rounding and rectangular complex intervals in ordinary Python and runs in Sage.js. It is a viable fallback foundation, but no Sage-compatible parent/element/coercion/printing API exists yet and the measured 10,000-step arithmetic chain takes about 10 seconds.",
            "candidateRoutes": [
                "source-transparent same-source interval lowering once directed-rounding primitives exist",
                "a narrow cross-platform MPFI binding if it passes Windows CI",
                "an Arb/ACB adapter with a reviewed rectangular-box conversion contract",
            ],
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
