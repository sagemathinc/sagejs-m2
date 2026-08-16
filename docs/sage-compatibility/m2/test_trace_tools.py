#!/usr/bin/env python3

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent


def load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError(filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


worker = load("m2_sage_trace_worker", "sage-trace-worker.py")
runner = load("m2_trace_runner", "run-pilot-traces.py")
builder = load("m2_provider_interposer", "build-provider-interposer.py")


class TraceToolTests(unittest.TestCase):
    def test_provider_classification_is_exact(self):
        self.assertEqual(worker.provider_for_module("cypari2.gen"), "pari")
        self.assertEqual(
            worker.provider_for_module("sage.libs.singular.function"), "singular"
        )
        self.assertEqual(worker.provider_for_module("sage.libs.gap.libgap"), "gap")
        self.assertEqual(
            worker.provider_for_module("sage.interfaces.maxima_lib"), "maxima"
        )
        self.assertIsNone(worker.provider_for_module("sage.libs.parity"))
        self.assertIsNone(worker.provider_for_module("sage.interfaces.gapless"))

    def test_source_execution_preserves_last_expression(self):
        namespace = {}
        self.assertEqual(
            worker.execute_source("x = 5\nx + 7\n", "<test>", namespace), 12
        )
        self.assertEqual(namespace["x"], 5)
        self.assertIsNone(worker.execute_source("y = x * 2\n", "<test>", namespace))
        self.assertEqual(namespace["y"], 10)

    def test_interposer_preserves_arguments_and_tail_jumps(self):
        symbols = [
            {
                "symbolId": index,
                "providerId": provider,
                "symbol": function,
                "providerLibrary": f"lib/{provider}.so",
            }
            for index, (provider, function) in enumerate(
                (("pari", "factor0"), ("singular", "kStd"), ("gap", "GAP_SUM"))
            )
        ]
        assembly = builder.assembly_source(symbols)
        source = builder.c_source(symbols)
        self.assertEqual(assembly.count("call m2_trace_before@PLT"), 3)
        self.assertEqual(assembly.count("jmp *%r11"), 3)
        self.assertIn("movdqu %xmm7, 112(%rsp)", assembly)
        self.assertIn("dlopen(m2_symbols[id].library, RTLD_LAZY | RTLD_LOCAL)", source)
        self.assertIn('"/sage-prefix/lib/pari.so"', source)
        self.assertIn("m2_is_provider_caller", source)
        self.assertIn("m2_trace_set_token", source)

    def test_interposer_parser_preserves_initialization_events(self):
        symbols = {
            0: {
                "symbolId": 0,
                "providerId": "pari",
                "symbol": "factor0",
                "providerLibrary": "lib/libpari.so",
            },
            1: {
                "symbolId": 1,
                "providerId": "singular",
                "symbol": "kStd",
                "providerLibrary": "lib/libSingular.so",
            },
            2: {
                "symbolId": 2,
                "providerId": "gap",
                "symbol": "GAP_SUM",
                "providerLibrary": "lib/libgap.so",
            },
        }
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "native.tsv.123"
            path.write_text(
                "m2c000734\t0\t/home/user/opt/sage/lib/cypari.so\t0x123\t3\n"
                "m2i000734\t2\t/home/user/opt/sage/lib/gap.so\t0x456\t2\n"
                "m2c001790\t1\t/home/user/opt/sage/lib/singular.so\t0x789\t1\n"
            )
            rows, normalized = runner.parse_interposer(
                [path],
                {
                    "m2c000734": "workflow-a",
                    "m2i000734": "workflow-a",
                    "m2c001790": "workflow-b",
                },
                symbols,
                Path("/home/user"),
                Path("/home/user/opt/sage"),
                Path("/home/user/repos/sagejs"),
            )
        self.assertEqual(len(rows), 3)
        by_token = {row["traceToken"]: row for row in rows}
        self.assertEqual(by_token["m2c000734"]["workflowId"], "workflow-a")
        self.assertEqual(by_token["m2c000734"]["providerId"], "pari")
        self.assertEqual(by_token["m2c000734"]["count"], 3)
        self.assertEqual(by_token["m2i000734"]["workflowId"], "workflow-a")
        self.assertEqual(by_token["m2i000734"]["tracePhase"], "initialization")
        self.assertNotIn(b"/home/user", normalized)

    def test_process_parser_normalizes_persistent_paths(self):
        with tempfile.TemporaryDirectory() as raw:
            temporary = Path(raw)
            trace = temporary / "strace.12"
            trace.write_text(
                '123.0 [pid 12<m2c000734>] execve("/home/user/opt/sage/bin/maxima", '
                '["maxima", "--very-quiet"], 0x0) = 0\n',
                encoding="utf-8",
            )
            rows, normalized = runner.parse_strace(
                [trace],
                Path("/home/user"),
                Path("/home/user/opt/sage"),
                Path("/home/user/repos/sagejs"),
                {"m2c000734": "workflow-a"},
            )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["workflowId"], "workflow-a")
        self.assertEqual(rows[0]["executable"], "$SAGE_PREFIX/bin/maxima")
        self.assertNotIn(b"/home/user", normalized)

    def test_deterministic_gzip_has_a_stable_header(self):
        first = runner.gzip_bytes(b"evidence\n")
        second = runner.gzip_bytes(b"evidence\n")
        self.assertEqual(first, second)
        self.assertEqual(first[:4], b"\x1f\x8b\x08\x00")

    def test_hard_timeout_is_an_explicit_complete_frame_record(self):
        workflow = {
            "workflowId": "workflow-a",
            "clusterId": "clu-000734",
            "portfolioId": "number-theory",
            "coverageKind": "risk-trace",
        }
        row = runner.hard_timeout_record(workflow, 20, 90)
        self.assertEqual(row["traceToken"], "m2c000734")
        self.assertEqual(row["status"], "hard-timeout")
        self.assertEqual(row["hardTimeoutSeconds"], 90)
        self.assertEqual(row["statementResults"], [])


if __name__ == "__main__":
    unittest.main()
