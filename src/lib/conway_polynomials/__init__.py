"""Portable loader for Frank Lübeck's Conway polynomial database.

This module is derived from ``conway-polynomials`` 0.10, copyright
2023 The Sage Developers and distributed under GPL-3.0-or-later.  The
preferred-source database and complete notices are shipped beside this file.
"""

from __future__ import annotations

import os
from typing import IO


_conway_dict: dict[int, dict[int, tuple[int, ...]]] | None = None
_UNAVAILABLE = "Conway polynomial database data is unavailable in this runtime."


def _parse_line(line: str) -> tuple[int, int, tuple[int, ...]]:
    """Parse one record from the pinned preferred-source table."""
    fields = line.replace("[", "")[:-4].split(",")
    prime = int(fields[0])
    degree = int(fields[1])
    coefficients = tuple(int(value) for value in fields[2:])
    return prime, degree, coefficients


def _open_database() -> IO[str]:
    """Open the preferred-source table or fail at the capability boundary."""
    path = os.path.join(os.path.dirname(__file__), "CPimport.txt")
    try:
        return open(path, encoding="utf-8")
    except (OSError, NotImplementedError) as error:
        raise RuntimeError(_UNAVAILABLE) from error


def database() -> dict[int, dict[int, tuple[int, ...]]]:
    """Load once and return the shared mutable Conway coefficient mapping."""
    global _conway_dict

    if _conway_dict is not None:
        return _conway_dict

    loaded: dict[int, dict[int, tuple[int, ...]]] = {}
    try:
        source = _open_database()
        with source:
            if source.readline() != "allConwayPolynomials := [\n":
                raise RuntimeError("Conway polynomial database header is invalid.")
            for line in source:
                if line == "0];\n":
                    break
                prime, degree, coefficients = _parse_line(line)
                if prime not in loaded:
                    loaded[prime] = {}
                loaded[prime][degree] = coefficients
            else:
                raise RuntimeError("Conway polynomial database terminator is missing.")
    except (OSError, NotImplementedError) as error:
        raise RuntimeError(_UNAVAILABLE) from error

    _conway_dict = loaded
    return _conway_dict


__all__ = ["database"]
