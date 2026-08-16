#!/usr/bin/env python3
"""Focused regression tests for the static backend attribution extractor."""

from __future__ import annotations

import hashlib
import gzip
import json
import tempfile
import unittest
from pathlib import Path

import extract


DECISIONS = {
    rule.provider: {
        "id": rule.provider,
        "category": "historical-sage-backend-and-oracle"
        if rule.forbidden
        else "focused-library",
        "decision": "offline-oracle-and-source-only"
        if rule.forbidden
        else "test-decision",
        **({"runtimePolicy": "forbidden"} if rule.forbidden else {}),
    }
    for rule in extract.RULES
}
LEDGER = [{"id": "number-theory", "sageSourceRoots": ["sage.rings"]}]


def fixture(content: str) -> list[dict]:
    raw = content.encode()
    record = {"path": "src/sage/rings/example.py", "oid": "0" * 40, "mode": "100644"}
    return extract.extract_file_clues(record, raw, {}, LEDGER, DECISIONS)


class ExtractTests(unittest.TestCase):
    def test_comments_and_strings_are_not_clues(self) -> None:
        clues = fixture(
            "# from sage.libs.pari.all import pari\n"
            "text = 'sage.libs.gap.libgap'\n"
            'doc = """from sage.interfaces.maxima import maxima"""\n'
            + "continued = 'still a string \\"
            + "\n"
            + "sage.libs.singular.function'\n"
        )
        self.assertEqual(clues, [])

    def test_import_alias_and_uses(self) -> None:
        clues = fixture(
            "from sage.libs.pari.all import pari as engine\n"
            "value = engine(17)\n"
            "kind = engine.some_attribute\n"
        )
        self.assertEqual(
            [row["kind"] for row in clues], ["import", "call", "attribute-access"]
        )
        self.assertTrue(all(row["provider"]["id"] == "pari" for row in clues))
        self.assertTrue(all(row["binding"] == "engine" for row in clues))

    def test_all_same_line_bound_uses_are_retained(self) -> None:
        clues = fixture(
            "from sage.libs.pari.all import pari as engine\n"
            "value = engine(1) + engine.foo() + engine(2)\n"
        )
        self.assertEqual(
            [row["kind"] for row in clues],
            ["import", "call", "attribute-access", "call"],
        )

    def test_explicit_dynamic_import_but_not_docstring_text(self) -> None:
        clues = fixture(
            "lazy_import('sage.interfaces.maxima', 'maxima')\n"
            "value = maxima(x)\n"
            "lazy_import(\n"
            "    'sage.interfaces.maxima_lib', 'maxima_lib'\n"
            ")\n"
            "text = \"lazy_import('sage.libs.gap.libgap', 'libgap')\"\n"
        )
        self.assertEqual(
            [row["kind"] for row in clues], ["dynamic-import", "call", "dynamic-import"]
        )
        self.assertTrue(all(row["provider"]["id"] == "maxima" for row in clues))

    def test_lazy_import_class_uses_assignment_binding(self) -> None:
        clues = fixture(
            "engine = LazyImport('sage.libs.pari.all', 'pari', as_name='engine')\n"
            "value = engine(11)\n"
        )
        self.assertEqual([row["kind"] for row in clues], ["dynamic-import", "call"])
        self.assertTrue(all(row["binding"] == "engine" for row in clues))

    def test_lazy_import_literal_lists_and_aliases(self) -> None:
        clues = fixture(
            "lazy_import('PyNormaliz', ['NmzCone', 'NmzResult'], "
            "as_=['Cone', 'Result'])\n"
            "cone = Cone()\n"
            "value = Result.some_property\n"
        )
        self.assertEqual(len(clues), 4)
        self.assertEqual({row["binding"] for row in clues[:2]}, {"Cone", "Result"})
        self.assertEqual(
            [row["kind"] for row in clues[2:]], ["call", "attribute-access"]
        )

    def test_lazy_import_scalar_alias(self) -> None:
        clues = fixture(
            "lazy_import('mpmath', 'ellipfun', as_='_mpmath_ellipfun')\n"
            "value = _mpmath_ellipfun('sn')\n"
        )
        self.assertEqual([row["kind"] for row in clues], ["dynamic-import", "call"])
        self.assertTrue(all(row["binding"] == "_mpmath_ellipfun" for row in clues))

    def test_relative_provider_import_is_resolved(self) -> None:
        imports = extract.parse_import_bindings(
            "from . import msolve", "sage.rings.polynomial.multi_polynomial_ideal"
        )
        self.assertEqual(
            [(rule.provider, binding, module) for rule, binding, module in imports],
            [("msolve", "msolve", "sage.rings.polynomial.msolve")],
        )
        self.assertEqual(
            extract.provider_for_module(
                "sage.geometry.polyhedron.backend_cdd_rdf"
            ).provider,
            "cddlib",
        )

    def test_multiline_import_bindings_are_retained(self) -> None:
        clues = fixture(
            "from sage.libs.gap.libgap import (\n"
            "    libgap as engine,\n"
            ")\n"
            "value = engine(5)\n"
        )
        self.assertEqual([row["kind"] for row in clues], ["import", "call"])
        self.assertTrue(all(row["binding"] == "engine" for row in clues))

    def test_function_local_alias_does_not_escape_scope(self) -> None:
        clues = fixture(
            "def local():\n"
            "    from sage.libs.pari.all import pari as engine\n"
            "    return engine(5)\n"
            "value = engine(7)\n"
        )
        self.assertEqual([row["kind"] for row in clues], ["import", "call"])

    def test_class_alias_does_not_propagate_into_method(self) -> None:
        clues = fixture(
            "class C:\n"
            "    from sage.libs.pari.all import pari as engine\n"
            "    def method(self):\n"
            "        return engine(5)\n"
        )
        self.assertEqual([row["kind"] for row in clues], ["import"])

    def test_clear_rebinding_invalidates_alias(self) -> None:
        clues = fixture(
            "from sage.libs.pari.all import pari as engine\n"
            "engine = lambda value: value\n"
            "value = engine(5)\n"
        )
        self.assertEqual([row["kind"] for row in clues], ["import"])

    def test_parameter_shadowing_invalidates_alias(self) -> None:
        clues = fixture(
            "from sage.libs.pari.all import pari as engine\n"
            "def local(engine):\n"
            "    return engine(5)\n"
        )
        self.assertEqual([row["kind"] for row in clues], ["import"])

    def test_python_package_requires_import_provenance(self) -> None:
        clues = fixture(
            "unproven = scipy.linalg\nimport scipy\nproven = scipy.linalg\n"
        )
        self.assertEqual([row["kind"] for row in clues], ["import", "attribute-access"])
        self.assertTrue(all(row["provider"]["id"] == "scipy" for row in clues))

    def test_scope_attribution_and_unresolved_ownership(self) -> None:
        clues = fixture(
            "from sage.libs.gap.libgap import libgap\n"
            "class GroupThing:\n"
            "    def order(self):\n"
            "        return libgap.Size(self)\n"
        )
        use = clues[-1]
        self.assertEqual(
            use["ownership"]["lexicalScope"]["qualifiedName"],
            "sage.rings.example.GroupThing.order",
        )
        self.assertEqual(use["ownership"]["status"], "lexical-only-undocumented-symbol")
        self.assertEqual(use["portfolioOwnership"]["portfolioIds"], ["number-theory"])

    def test_cython_extension_class_scope(self) -> None:
        clues = fixture(
            "cdef class SageObject:\n"
            "    def _gap_(self):\n"
            "        from sage.libs.gap.libgap import libgap\n"
            "        return libgap(self)\n"
        )
        self.assertEqual(
            clues[-1]["ownership"]["lexicalScope"]["qualifiedName"],
            "sage.rings.example.SageObject._gap_",
        )

    def test_snippet_and_source_hashes(self) -> None:
        content = "from sage.libs.singular.function import singular_function\n"
        clues = fixture(content)
        self.assertEqual(
            clues[0]["snippetSha256"],
            hashlib.sha256(content.rstrip("\n").encode()).hexdigest(),
        )
        self.assertEqual(
            clues[0]["sourceBlob"]["sha256"],
            hashlib.sha256(content.encode()).hexdigest(),
        )

    def test_deterministic_gzip(self) -> None:
        rows = [{"z": 2, "a": 1}]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = extract.write_jsonl_gzip(root, "first.gz", rows)
            second = extract.write_jsonl_gzip(root, "second.gz", rows)
            self.assertEqual(
                (root / "first.gz").read_bytes(), (root / "second.gz").read_bytes()
            )
            self.assertEqual(first["compressedSha256"], second["compressedSha256"])

    def test_replacement_queue_fails_closed(self) -> None:
        route = {
            "historicalProvider": "pari",
            "replacementRoute": {
                "selectedRuntimeProvider": "pari",
                "prohibitedRuntimeProviders": ["pari"],
            },
        }
        with self.assertRaises(SystemExit):
            extract.ensure_queue_fail_closed([route], DECISIONS)

    def test_manifest_is_canonical_json_compatible(self) -> None:
        encoded = extract.canonical_json({"b": 2, "a": 1})
        self.assertEqual(encoded, '{"a":1,"b":2}')
        self.assertEqual(json.loads(encoded), {"a": 1, "b": 2})

    def test_generated_artifacts_match_manifest_and_policy(self) -> None:
        root = (
            Path(__file__).resolve().parents[1]
            / "generated/sage-10.9/backend-attribution"
        )
        manifest = json.loads((root / "manifest.json").read_text())
        self.assertEqual(
            manifest["frameCounts"]["rawDirectReferenceFiles"],
            extract.EXPECTED_RAW_FILE_COUNTS,
        )
        self.assertTrue(all(manifest["policyGates"].values()))
        self.assertEqual(
            manifest["inputs"].get("extractor", {}).get("sha256"),
            hashlib.sha256(Path(extract.__file__).read_bytes()).hexdigest(),
        )
        for artifact in manifest["artifacts"]:
            compressed = (root / artifact["name"]).read_bytes()
            raw = gzip.decompress(compressed)
            self.assertEqual(
                hashlib.sha256(compressed).hexdigest(), artifact["compressedSha256"]
            )
            self.assertEqual(
                hashlib.sha256(raw).hexdigest(), artifact["uncompressedSha256"]
            )
            self.assertEqual(len(raw.splitlines()), artifact["rows"])


if __name__ == "__main__":
    unittest.main()
