#!/usr/bin/env python3
"""Extend the shared provider interposer with FLINT and GMP coverage."""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--output-directory", type=Path, required=True)
    args = parser.parse_args()
    shared = (
        args.repo_root.resolve()
        / "docs/sage-compatibility/m2/build-provider-interposer.py"
    )
    spec = importlib.util.spec_from_file_location("shared_provider_interposer", shared)
    module = importlib.util.module_from_spec(spec)
    if spec.loader is None:
        raise RuntimeError(f"cannot load {shared}")
    spec.loader.exec_module(module)
    module.PROVIDER_LIBRARIES.update(
        {
            "flint": "libflint.so",
            "gmp": "libgmp.so",
        }
    )
    return module.main(
        [
            "--sage-prefix",
            str(args.sage_prefix.resolve()),
            "--output-directory",
            str(args.output_directory.resolve()),
        ]
    )


if __name__ == "__main__":
    raise SystemExit(main())
