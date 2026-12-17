#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""Compile, round-trip and run Gossip's SCRAWL decision programs on the real rosetta 1.4.0 VM.

  python3 scrawl/check_scrawl.py [--rust rust/target/release/gossip] [--write-frames] [--json]

1. Every program: 'rosetta check' (no compiler notes), compile to frames/<name>.syn, decompile and
   recompile (the bytes must be identical), the committed frame must match, and the sample inputs
   in the file must give the yields its header documents.
2. Every case of the five tables (1,928 cases) runs on the VM and is compared with gossip.py and,
   with --rust, with 'gossip policy-table' from the Rust edition.
3. 400 extra random cases with inputs from 0 to 255 are compared with gossip.py.
Exits 1 on any mismatch, 2 if rosetta is missing.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import gossip as G  # noqa: E402
from scrawl_vm import PROGRAM_DIR, PROGRAMS, VM, RosettaMissingError, run, yielded  # noqa: E402

NAMES = {
    "line_escape": lambda v: G.escape_policy(*v),
    "name_gate": lambda v: G.name_policy(*v),
    "entry_gate": lambda v: G.entry_policy(*v),
    "extract_gate": lambda v: G.extract_policy(*v),
    "exit_code": lambda v: G.exit_policy(*v),
}


def bits(n: int, i: int) -> list[int]:
    return [(i >> (n - 1 - b)) & 1 for b in range(n)]


def domain() -> list[tuple[str, list[int]]]:
    """The same cases, in the same order, as policy_table() in rust/src/policy.rs."""
    out: list[tuple[str, list[int]]] = [("line_escape", [c]) for c in range(256)]
    out += [("name_gate", bits(7, i)) for i in range(128)]
    for i in range(128):
        b = bits(7, i)
        for name in range(10):
            out.append(("entry_gate", [b[0], b[1], name, b[2], b[3], b[4], b[5], b[6]]))
    out += [("extract_gate", bits(3, i)) for i in range(8)]
    out += [("exit_code", [k]) for k in range(256)]
    return out


def extra_cases() -> list[tuple[str, list[int]]]:
    rng = random.Random(1217)
    sizes = {"line_escape": 1, "name_gate": 7, "entry_gate": 8, "extract_gate": 3, "exit_code": 1}
    vals = [0, 1, 2, 3, 4, 7, 8, 9, 127, 254, 255]
    out = []
    for name, n in sizes.items():
        for _ in range(80):
            out.append((name, [rng.choice(vals) for _ in range(n)]))
    return out


def documented_sample(src: str) -> list[int]:
    m = re.search(r"sample inputs yield \[(.*?)\]", src)
    return [int(x) for x in m.group(1).split(",") if x.strip()] if m else [-1]


def check_program(rosetta: str, name: str, write: bool) -> dict[str, Any]:
    path = PROGRAM_DIR / name
    frame_path = HERE / "frames" / name.replace(".scrawl", ".syn")
    check = run(rosetta, "check", str(path))
    original = run(rosetta, "compile", str(path)).stdout.split()
    frame = bytes.fromhex("".join(original)) if original else b""
    if write:
        frame_path.parent.mkdir(exist_ok=True)
        frame_path.write_bytes(frame)
    committed = frame_path.read_bytes() if frame_path.is_file() else b""
    decompiled = run(rosetta, "decompile", str(frame_path)).stdout if committed else ""
    fd, tmp = tempfile.mkstemp(suffix=".scrawl")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(decompiled)
    again = run(rosetta, "compile", tmp).stdout.split()
    os.unlink(tmp)
    round_trip = bool(original) and again == original and committed == frame
    sample = run(rosetta, "run", str(path))
    want = documented_sample(path.read_text(encoding="utf-8"))
    ok = check.returncode == 0 and not check.stderr.strip() and round_trip and sample.returncode == 0 and yielded(sample.stdout) == want
    return {
        "program": name,
        "ok": ok,
        "check": check.stdout.strip().replace(str(PROGRAM_DIR) + os.sep, ""),
        "notes": check.stderr.strip(),
        "frame_bytes": len(frame),
        "round_trip": round_trip,
        "sample_yields": yielded(sample.stdout),
        "documented": want,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rust", help="the Rust 'gossip' binary, for the three-way table check")
    ap.add_argument("--write-frames", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        vm = VM()
    except RosettaMissingError as e:
        print(e, file=sys.stderr)
        return 2
    programs = [check_program(vm.rosetta, n, a.write_frames) for n in PROGRAMS]
    cases = domain()
    extra = extra_cases()

    def on_vm(c: tuple[str, list[int]]) -> list[int]:
        return vm.call(c[0] + ".scrawl", c[1])

    with ThreadPoolExecutor(max_workers=8) as ex:
        vm_out = list(ex.map(on_vm, cases + extra))
    rust_rows: list[dict[str, Any]] | None = None
    if a.rust:
        p = subprocess.run([a.rust, "policy-table"], capture_output=True, text=True, timeout=120, check=True)
        rust_rows = [json.loads(x) for x in p.stdout.splitlines() if x.strip()]
    mismatches = []
    for i, (name, inp) in enumerate(cases + extra):
        want = [NAMES[name](inp)]
        got = vm_out[i]
        rust = None
        if rust_rows is not None and i < len(cases):
            row = rust_rows[i] if i < len(rust_rows) else {}
            rust = row.get("yields") if row.get("program") == name and row.get("inputs") == inp else "row mismatch"
        if got != want or (rust is not None and rust != want):
            mismatches.append({"program": name, "inputs": inp, "python": want, "scrawl": got, "rust": rust})
    if rust_rows is not None and len(rust_rows) != len(cases):
        mismatches.append({"rust_rows": len(rust_rows), "expected": len(cases)})
    report = {
        "rosetta": run(vm.rosetta, "--version").stdout.strip(),
        "programs": programs,
        "domain_cases": len(cases),
        "extra_cases": len(extra),
        "vm_runs": vm.runs,
        "rust_compared": rust_rows is not None,
        "mismatches": mismatches[:20],
        "mismatch_count": len(mismatches),
    }
    ok = all(p["ok"] for p in programs) and not mismatches
    if a.json:
        print(json.dumps(report, indent=2))
    else:
        print(report["rosetta"])
        for p in programs:
            status = "ok" if p["ok"] else "FAIL"
            print(f"  {status}  {p['program']}: {p['frame_bytes']} byte frame, round trip {p['round_trip']}, sample {p['sample_yields']}")
        rust_note = ", Rust policy-table compared" if rust_rows is not None else ""
        print(
            f"  {len(cases)} table cases + {len(extra)} extra cases on the VM ({vm.runs} VM runs){rust_note}: "
            f"{len(mismatches)} mismatches"
        )
        for m in mismatches[:20]:
            print("   ", m)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
