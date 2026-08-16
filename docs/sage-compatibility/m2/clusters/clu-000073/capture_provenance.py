#!/usr/bin/env python3
"""Capture deterministic package, data, and license provenance."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.resources
import json
import lzma
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
UPSTREAM_REPOSITORY = "https://github.com/sagemath/conway-polynomials"
UPSTREAM_TAG = "0.10"
UPSTREAM_COMMIT = "2f61f5026ef7224e66dc5c78721efbed614e1cb9"
UPSTREAM_DATA_BLOB = "b0a6b9769275896aeba5a66788299c2be5ddb3b8"
UPSTREAM_TAG_OBJECT = "2cdffd01c76f8bf416ed7895e2fd796df4ff78ec"
PYPI_WHEEL_SHA256 = "a354b4ac0a9985da75e2ac6ec6d7de2902396eff48913eeed86a962486171c28"
PYPI_SDIST_SHA256 = "4f619f64f81a3eb16c4e26c5a284feeec27a6f4aad647643e79af289801ae0f3"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def package_file(distribution: importlib.metadata.Distribution, filename: str) -> Path:
    matches = [
        Path(distribution.locate_file(path))
        for path in distribution.files or []
        if Path(path).name == filename and ".dist-info" in str(Path(path).parent)
    ]
    if len(matches) != 1:
        raise RuntimeError(f"expected one dist-info file named {filename!r}")
    return matches[0]


def git(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(repo), *args])


def git_text(repo: Path, *args: str) -> str:
    return git(repo, *args).decode().strip()


def capture(upstream_repo: Path, wheel_path: Path, sdist_path: Path) -> dict[str, Any]:
    import conway_polynomials

    distribution = importlib.metadata.distribution("conway-polynomials")
    module_path = Path(conway_polynomials.__file__)
    data_resource = importlib.resources.files("conway_polynomials").joinpath(
        "CPimport.txt.xz"
    )
    with importlib.resources.as_file(data_resource) as resource_path:
        compressed = resource_path.read_bytes()
    uncompressed = lzma.decompress(compressed)
    copying_path = package_file(distribution, "COPYING")
    license_path = package_file(distribution, "LICENSE")
    copying = copying_path.read_bytes()
    license_text = license_path.read_bytes()
    upstream_copying = git(upstream_repo, "show", f"{UPSTREAM_COMMIT}:COPYING")
    upstream_license = git(upstream_repo, "show", f"{UPSTREAM_COMMIT}:LICENSE")
    upstream_data = git(
        upstream_repo,
        "show",
        f"{UPSTREAM_COMMIT}:src/conway_polynomials/CPimport.txt",
    )
    tag_object = git_text(upstream_repo, "rev-parse", f"refs/tags/{UPSTREAM_TAG}")
    peeled_commit = git_text(
        upstream_repo, "rev-parse", f"refs/tags/{UPSTREAM_TAG}^{{}}"
    )
    data_blob = git_text(
        upstream_repo,
        "rev-parse",
        f"{UPSTREAM_COMMIT}:src/conway_polynomials/CPimport.txt",
    )
    wheel = wheel_path.read_bytes()
    sdist = sdist_path.read_bytes()
    database = conway_polynomials.database()
    records = sum(len(degrees) for degrees in database.values())
    coefficient_count = sum(
        len(coefficients)
        for degrees in database.values()
        for coefficients in degrees.values()
    )
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-conway-upstream-provenance",
        "clusterId": "clu-000073",
        "package": {
            "distribution": "conway-polynomials",
            "version": distribution.version,
            "pythonModule": "conway_polynomials",
            "repository": UPSTREAM_REPOSITORY,
            "tag": UPSTREAM_TAG,
            "tagCommit": UPSTREAM_COMMIT,
            "requiresPython": distribution.metadata.get("Requires-Python"),
            "moduleBytes": module_path.stat().st_size,
            "moduleSha256": digest(module_path.read_bytes()),
        },
        "releaseArtifacts": {
            "index": "Python Package Index",
            "wheelFilename": wheel_path.name,
            "wheelBytes": len(wheel),
            "wheelSha256": digest(wheel),
            "sdistFilename": sdist_path.name,
            "sdistBytes": len(sdist),
            "sdistSha256": digest(sdist),
        },
        "gitAuthority": {
            "tagObject": tag_object,
            "tagObjectType": git_text(upstream_repo, "cat-file", "-t", tag_object),
            "peeledCommit": peeled_commit,
            "peeledCommitType": git_text(
                upstream_repo, "cat-file", "-t", peeled_commit
            ),
            "dataBlob": data_blob,
            "dataBlobType": git_text(upstream_repo, "cat-file", "-t", data_blob),
        },
        "data": {
            "resource": "src/conway_polynomials/CPimport.txt",
            "gitBlobOid": UPSTREAM_DATA_BLOB,
            "compressedFormat": "xz",
            "compressedBytes": len(compressed),
            "compressedSha256": digest(compressed),
            "uncompressedBytes": len(uncompressed),
            "uncompressedSha256": digest(uncompressed),
            "primeCount": len(database),
            "recordCount": records,
            "coefficientCount": coefficient_count,
            "minimumPrime": min(database),
            "maximumPrime": max(database),
        },
        "license": {
            "upstreamSpdx": "GPL-3.0-or-later",
            "sageJsSpdx": "GPL-3.0-only",
            "compatibleBySelectingVersion3": True,
            "copyingBytes": len(copying),
            "copyingSha256": digest(copying),
            "licenseBytes": len(license_text),
            "licenseSha256": digest(license_text),
            "installedCopyingMatchesGit": copying == upstream_copying,
            "installedLicenseMatchesGit": license_text == upstream_license,
            "redistributionRequirements": [
                "Preserve the upstream copyright and GPL-3.0-or-later notice.",
                "Ship the GPL version 3 license text with the data snapshot.",
                "Identify the pinned tag, commit, data blob, and any transformed format.",
                "Provide the preferred source form and deterministic conversion recipe.",
            ],
        },
        "integrityGates": {
            "versionIsPinned": distribution.version == UPSTREAM_TAG,
            "annotatedTagIsPinned": tag_object == UPSTREAM_TAG_OBJECT,
            "tagPeelsToPinnedCommit": peeled_commit == UPSTREAM_COMMIT,
            "dataBlobIsPinned": data_blob == UPSTREAM_DATA_BLOB,
            "recordCountIs47090": records == 47090,
            "sourceDataMatchesTag": uncompressed == upstream_data,
            "copyingMatchesTag": digest(copying)
            == "c35c4803a28e23c137940749e5a90626796dd83b48e0956a0d2e8b3208b248c5",
            "wheelMatchesPypi": digest(wheel) == PYPI_WHEEL_SHA256,
            "sdistMatchesPypi": digest(sdist) == PYPI_SDIST_SHA256,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--upstream-repo", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--sdist", type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, default=HERE / "upstream-provenance.json"
    )
    args = parser.parse_args()
    result = capture(args.upstream_repo, args.wheel, args.sdist)
    if not all(result["integrityGates"].values()):
        raise SystemExit("upstream provenance gate failed")
    encoded = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit("upstream-provenance.json is stale")
    else:
        args.output.write_text(encoded, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
