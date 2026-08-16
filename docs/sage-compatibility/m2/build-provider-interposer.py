#!/usr/bin/env python3
"""Build an x86-64 ELF interposer for Sage's historical provider boundary."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any


PROVIDER_LIBRARIES = {
    "pari": "libpari.so",
    "singular": "libSingular.so",
    "gap": "libgap.so",
}
SYMBOL_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dynamic_symbols(path: Path, defined: bool) -> set[str]:
    output = subprocess.check_output(
        [
            "nm",
            "-D",
            "--defined-only" if defined else "--undefined-only",
            str(path),
        ],
        text=True,
        encoding="utf-8",
        errors="replace",
        stderr=subprocess.DEVNULL,
    )
    symbols = set()
    for line in output.splitlines():
        fields = line.split()
        if not fields:
            continue
        if defined and len(fields) >= 2 and fields[-2].upper() not in {"T", "W"}:
            continue
        symbol = fields[-1].split("@@", 1)[0].split("@", 1)[0]
        if SYMBOL_PATTERN.fullmatch(symbol):
            symbols.add(symbol)
    return symbols


def referenced_symbols(sage_prefix: Path) -> list[dict[str, Any]]:
    site_packages = sorted(
        {path.resolve() for path in (sage_prefix / "lib").glob("python*/site-packages")}
    )
    if len(site_packages) != 1:
        raise RuntimeError(
            f"expected one Sage site-packages directory, found {site_packages}"
        )
    undefined = set()
    source_objects = 0
    for path in sorted(site_packages[0].rglob("*.so")):
        symbols = dynamic_symbols(path, defined=False)
        if symbols:
            source_objects += 1
            undefined.update(symbols)
    records = []
    for provider, library_name in sorted(PROVIDER_LIBRARIES.items()):
        library = sage_prefix / "lib" / library_name
        exported = dynamic_symbols(library, defined=True)
        for symbol in sorted(undefined & exported):
            records.append(
                {
                    "symbolId": len(records),
                    "providerId": provider,
                    "symbol": symbol,
                    "providerLibrary": library.relative_to(sage_prefix).as_posix(),
                }
            )
    if {row["providerId"] for row in records} != set(PROVIDER_LIBRARIES):
        raise RuntimeError("interposer symbol frame does not cover every provider")
    if len({row["symbol"] for row in records}) != len(records):
        raise RuntimeError("a native symbol is ambiguously owned by multiple providers")
    return records


def c_string(value: str) -> str:
    return json.dumps(value)


def c_source(symbols: list[dict[str, Any]], sage_prefix: Path | None = None) -> str:
    prefix = sage_prefix or Path("/sage-prefix")
    metadata = ",\n".join(
        "    {"
        f"{c_string(row['providerId'])}, "
        f"{c_string(row['symbol'])}, "
        f"{c_string(str(prefix / row['providerLibrary']))}"
        "}"
        for row in symbols
    )
    return f"""#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define M2_SYMBOL_COUNT {len(symbols)}u
#define M2_TABLE_SIZE (1u << 18)

struct m2_symbol_meta {{
    const char *provider;
    const char *symbol;
    const char *library;
}};

struct m2_entry {{
    _Atomic uint64_t key;
    uint32_t symbol_id;
    uint64_t caller_offset;
    char token[16];
    char caller[224];
    _Atomic uint64_t count;
}};

static const struct m2_symbol_meta m2_symbols[M2_SYMBOL_COUNT] = {{
{metadata}
}};
static _Atomic(void *) m2_targets[M2_SYMBOL_COUNT];
static struct m2_entry m2_entries[M2_TABLE_SIZE];
static _Thread_local char m2_token[16] = "initialization";
static _Thread_local int m2_inside_trace = 0;
static int m2_output_fd = -1;

static uint64_t m2_hash(uint32_t id, uintptr_t caller, const char *token) {{
    uint64_t value = UINT64_C(1469598103934665603);
    value = (value ^ id) * UINT64_C(1099511628211);
    for (unsigned shift = 0; shift < 64; shift += 8)
        value = (value ^ ((caller >> shift) & 0xffu)) * UINT64_C(1099511628211);
    for (size_t index = 0; index < 16 && token[index]; ++index)
        value = (value ^ (unsigned char)token[index]) * UINT64_C(1099511628211);
    value |= UINT64_C(2);
    return value;
}}

static int m2_is_provider_caller(const char *path) {{
    const char *name = strrchr(path, '/');
    name = name ? name + 1 : path;
    return strncmp(name, "libpari", 7) == 0 ||
           strncmp(name, "libSingular", 11) == 0 ||
           strncmp(name, "libgap", 6) == 0;
}}

void m2_trace_set_token(const char *token) {{
    if (!token) return;
    size_t length = strnlen(token, sizeof(m2_token) - 1);
    memcpy(m2_token, token, length);
    m2_token[length] = '\\0';
}}

static void m2_record(uint32_t id, void *return_address) {{
    Dl_info info;
    if (m2_output_fd < 0 || !dladdr(return_address, &info) || !info.dli_fname)
        return;
    if (m2_is_provider_caller(info.dli_fname))
        return;
    uintptr_t caller_offset = (uintptr_t)return_address - (uintptr_t)info.dli_fbase;
    uint64_t key = m2_hash(id, caller_offset, m2_token);
    uint32_t slot = (uint32_t)key & (M2_TABLE_SIZE - 1u);
    for (uint32_t attempt = 0; attempt < M2_TABLE_SIZE; ++attempt) {{
        struct m2_entry *entry = &m2_entries[(slot + attempt) & (M2_TABLE_SIZE - 1u)];
        uint64_t observed = atomic_load_explicit(&entry->key, memory_order_acquire);
        if (observed == key && entry->symbol_id == id &&
            entry->caller_offset == caller_offset &&
            strncmp(entry->token, m2_token, sizeof(entry->token)) == 0) {{
            atomic_fetch_add_explicit(&entry->count, 1, memory_order_relaxed);
            return;
        }}
        if (observed == 0) {{
            uint64_t expected = 0;
            if (!atomic_compare_exchange_strong(&entry->key, &expected, 1))
                continue;
            entry->symbol_id = id;
            entry->caller_offset = caller_offset;
            strncpy(entry->token, m2_token, sizeof(entry->token) - 1);
            strncpy(entry->caller, info.dli_fname, sizeof(entry->caller) - 1);
            atomic_store_explicit(&entry->count, 1, memory_order_relaxed);
            atomic_store_explicit(&entry->key, key, memory_order_release);
            return;
        }}
    }}
    _exit(126);
}}

void *m2_trace_before(uint32_t id, void *return_address) {{
    void *target = atomic_load_explicit(&m2_targets[id], memory_order_acquire);
    if (!target) {{
        m2_inside_trace = 1;
        void *handle = dlopen(m2_symbols[id].library, RTLD_LAZY | RTLD_LOCAL);
        target = handle ? dlsym(handle, m2_symbols[id].symbol) : NULL;
        if (!target) {{
            const char *error = dlerror();
            dprintf(STDERR_FILENO, "M2_INTERPOSER_RESOLVE_FAILED\\t%u\\t%s\\t%s\\n",
                    id, m2_symbols[id].symbol, error ? error : "unknown");
            _exit(125);
        }}
        atomic_store_explicit(&m2_targets[id], target, memory_order_release);
        m2_inside_trace = 0;
    }}
    if (!m2_inside_trace) {{
        m2_inside_trace = 1;
        m2_record(id, return_address);
        m2_inside_trace = 0;
    }}
    return target;
}}

__attribute__((constructor)) static void m2_trace_open(void) {{
    const char *path = getenv("M2_NATIVE_TRACE_RAW");
    if (!path || !*path) _exit(124);
    const char *initial_token = getenv("M2_NATIVE_TRACE_INITIAL_TOKEN");
    if (initial_token && *initial_token) m2_trace_set_token(initial_token);
    char process_path[4096];
    int length = snprintf(process_path, sizeof(process_path), "%s.%ld", path,
                          (long)getpid());
    if (length < 1 || (size_t)length >= sizeof(process_path)) _exit(122);
    m2_output_fd = open(process_path,
                        O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (m2_output_fd < 0) _exit(123);
}}

__attribute__((destructor)) static void m2_trace_close(void) {{
    if (m2_output_fd < 0) return;
    for (uint32_t index = 0; index < M2_TABLE_SIZE; ++index) {{
        struct m2_entry *entry = &m2_entries[index];
        uint64_t key = atomic_load_explicit(&entry->key, memory_order_acquire);
        if (key < 2) continue;
        dprintf(m2_output_fd, "%s\\t%u\\t%s\\t0x%llx\\t%llu\\n",
                entry->token, entry->symbol_id, entry->caller,
                (unsigned long long)entry->caller_offset,
                (unsigned long long)atomic_load(&entry->count));
    }}
    close(m2_output_fd);
    m2_output_fd = -1;
}}
"""


def assembly_source(symbols: list[dict[str, Any]]) -> str:
    wrappers = []
    for row in symbols:
        symbol = row["symbol"]
        symbol_id = row["symbolId"]
        wrappers.append(
            f"""\n.globl {symbol}
.type {symbol}, @function
{symbol}:
    pushq %rax
    pushq %rdi
    pushq %rsi
    pushq %rdx
    pushq %rcx
    pushq %r8
    pushq %r9
    subq $144, %rsp
    movdqu %xmm0, 0(%rsp)
    movdqu %xmm1, 16(%rsp)
    movdqu %xmm2, 32(%rsp)
    movdqu %xmm3, 48(%rsp)
    movdqu %xmm4, 64(%rsp)
    movdqu %xmm5, 80(%rsp)
    movdqu %xmm6, 96(%rsp)
    movdqu %xmm7, 112(%rsp)
    movl ${symbol_id}, %edi
    movq 200(%rsp), %rsi
    call m2_trace_before@PLT
    movq %rax, 128(%rsp)
    movdqu 0(%rsp), %xmm0
    movdqu 16(%rsp), %xmm1
    movdqu 32(%rsp), %xmm2
    movdqu 48(%rsp), %xmm3
    movdqu 64(%rsp), %xmm4
    movdqu 80(%rsp), %xmm5
    movdqu 96(%rsp), %xmm6
    movdqu 112(%rsp), %xmm7
    movq 128(%rsp), %r11
    addq $144, %rsp
    popq %r9
    popq %r8
    popq %rcx
    popq %rdx
    popq %rsi
    popq %rdi
    popq %rax
    jmp *%r11
.size {symbol}, .-{symbol}
"""
        )
    return (
        ".text\n.extern m2_trace_before\n"
        + "".join(wrappers)
        + '\n.section .note.GNU-stack,"",@progbits\n'
    )


def build(sage_prefix: Path, output_directory: Path) -> dict[str, Any]:
    symbols = referenced_symbols(sage_prefix)
    output_directory.mkdir(parents=True, exist_ok=True)
    c_path = output_directory / "provider-interposer.c"
    assembly_path = output_directory / "provider-interposer.S"
    library_path = output_directory / "libm2-provider-trace.so"
    symbol_path = output_directory / "provider-symbols.json"
    c_path.write_text(c_source(symbols, sage_prefix), encoding="utf-8")
    assembly_path.write_text(assembly_source(symbols), encoding="utf-8")
    symbol_path.write_text(json.dumps(symbols, indent=2) + "\n", encoding="utf-8")
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-O2",
            "-fPIC",
            "-shared",
            "-Wl,-z,relro,-z,now",
            "-o",
            str(library_path),
            str(c_path),
            str(assembly_path),
            "-ldl",
        ],
        check=True,
    )
    exported = dynamic_symbols(library_path, defined=True)
    missing = {row["symbol"] for row in symbols} - exported
    if missing:
        raise RuntimeError(f"interposer omitted {len(missing)} symbols")
    files = {}
    for path in (c_path, assembly_path, library_path, symbol_path):
        data = path.read_bytes()
        files[path.name] = {"bytes": len(data), "sha256": sha256(data)}
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-native-provider-interposer",
        "architecture": "x86_64-sysv-elf",
        "symbolCount": len(symbols),
        "symbolsByProvider": dict(
            sorted(Counter(row["providerId"] for row in symbols).items())
        ),
        "symbolFrameSha256": sha256(canonical_json(symbols).encode()),
        "files": files,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--output-directory", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest = build(args.sage_prefix.resolve(), args.output_directory.resolve())
    path = args.output_directory.resolve() / "manifest.json"
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
