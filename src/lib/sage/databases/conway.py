"""Frank Lübeck's tables of Conway polynomials over finite fields.

Copyright 2005-2006 William Stein, 2010 Alexandru Ghitza, and 2013
R. Andrew Ohana.  This adapter is distributed under GPL-2.0-or-later.
The separately packaged table and loader retain their GPL-3.0-or-later notice.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Iterator, cast


def _database() -> dict[int, dict[int, tuple[int, ...]]]:
    import conway_polynomials

    return conway_polynomials.database()


class DictInMapping(Mapping[Any, Any]):
    """A live non-assignable mapping view of a dictionary."""

    def __init__(self, dictionary: dict[Any, Any]) -> None:
        self._store = dictionary

    def __getitem__(self, key: Any) -> Any:
        return self._store[key]

    def __setitem__(self, key: Any, value: Any) -> None:
        raise TypeError("'DictInMapping' object does not support item assignment")

    def __len__(self) -> int:
        return len(self._store)

    def __iter__(self) -> Iterator[Any]:
        return iter(self._store)

    def __contains__(self, key: Any) -> bool:
        return key in self._store

    def __repr__(self) -> str:
        return repr(self._store)

    def keys(self) -> Any:
        return self._store.keys()

    def items(self) -> Any:
        return self._store.items()

    def values(self) -> Any:
        return self._store.values()

    def get(self, key: Any, default: Any = None) -> Any:
        return self._store.get(key, default)

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, DictInMapping):
            return self._store == other._store
        if isinstance(other, dict):
            return self._store == other
        return False


class ConwayPolynomials(Mapping[tuple[int, int], tuple[int, ...]]):
    """The complete pinned Conway polynomial coefficient database."""

    def __init__(self) -> None:
        # Load eagerly like Sage, but keep the 47,090 records module-owned so
        # session synchronization never copies the whole table between cells.
        _database()

    def __repr__(self) -> str:
        return "Frank Lübeck's database of Conway polynomials"

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, list) and not isinstance(key, tuple):
            # CPython dictionaries reject list keys before Sage's KeyError
            # fallback can interpret a two-item sequence.
            raise TypeError("unhashable type: 'list'")
        store = _database()
        try:
            return DictInMapping(store[cast(int, key)])
        except KeyError as original_error:
            try:
                if isinstance(key, (tuple, list)) and len(key) == 2:
                    return store[key[0]][key[1]]
            except KeyError:
                pass
            raise original_error

    def __len__(self) -> int:
        try:
            return self._len
        except AttributeError:
            pass
        self._len = sum(len(degrees) for degrees in _database().values())
        return self._len

    def __iter__(self) -> Iterator[tuple[int, int]]:
        for prime, degrees in _database().items():
            for degree in degrees:
                yield prime, degree

    def __contains__(self, key: Any) -> bool:
        try:
            self[key]
            return True
        except KeyError:
            return False

    def keys(self) -> Any:
        return list(iter(self))

    def items(self) -> Any:
        return [(key, self[key]) for key in self]

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, ConwayPolynomials):
            return False
        return _database() == _database()

    def polynomial(self, p: Any, n: Any) -> tuple[int, ...]:
        """Return coefficients, or raise Sage's exact missing-entry error."""
        try:
            return self[p, n]
        except KeyError:
            raise RuntimeError(
                "Conway polynomial over F_%s of degree %s not in database." % (p, n)
            )

    def has_polynomial(self, p: Any, n: Any) -> bool:
        return (p, n) in self

    def primes(self) -> Any:
        return _database().keys()

    def degrees(self, p: Any) -> list[int]:
        store = _database()
        if p not in store:
            return []
        return list(store[p])

    def __reduce__(self) -> tuple[Any, tuple[()]]:
        return ConwayPolynomials, ()

    def __reduce_ex__(self, protocol: Any) -> tuple[Any, tuple[()]]:
        # Sage's result is independent of the pickle protocol.  Declaring the
        # hook directly also avoids a compiled-runtime detour through the large
        # Mapping state before it reaches ``__reduce__``.
        return self.__reduce__()

    def __getstate__(self) -> dict[Any, Any]:
        # Sage.js's compact pickle format uses explicit state hooks rather than
        # CPython's reduction protocol.  The database is immutable package data
        # from the object's perspective, so no per-instance state is needed.
        return {}

    def __setstate__(self, state: dict[Any, Any]) -> None:
        _database()


__all__ = ["ConwayPolynomials", "DictInMapping"]
