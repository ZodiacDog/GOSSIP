#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""Cross-edition parity: Python, Rust, SCRAWL and the browser tool must agree byte for byte.

  python3 scripts/parity.py [--rust PATH] [--skip-rust] [--skip-scrawl] [--skip-browser] [--random N]

For every good record (hand-picked edge cases plus seeded random ones), in both JSON and text form,
and for every "odd" input (BOM, CRLF, lone surrogates, 3.0 sizes, ...), each command-line edition
runs 'convert --to json', 'convert --to txt', 'info' and 'resume --target claude'; stdout and the
exit code must match the Python edition exactly. Every bad input runs 'validate', and the exit code
and error message must match. Attachments are extracted by every edition and compared. 'create'
with fixed ids and attachments must write identical files. The browser tool (Gossip.html in headless
Chrome, through tests/browser/parity_dump.mjs) must produce the same JSON, text, resume prompt,
info and error messages.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import corpus  # noqa: E402
import gossip as G  # noqa: E402


def run(cmd: list[str], cwd: str | None = None) -> tuple[int, bytes, bytes]:
    p = subprocess.run(cmd, capture_output=True, timeout=300, cwd=cwd)
    return p.returncode, p.stdout, p.stderr


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rust", default=os.environ.get("GOSSIP_RUST_BIN", str(ROOT / "rust/target/release/gossip")))
    ap.add_argument("--skip-rust", action="store_true")
    ap.add_argument("--skip-scrawl", action="store_true")
    ap.add_argument("--skip-browser", action="store_true")
    ap.add_argument("--random", type=int, default=30)
    a = ap.parse_args()

    editions: dict[str, list[str]] = {"python": [sys.executable, str(ROOT / "gossip.py")]}
    if not a.skip_rust:
        if not os.path.isfile(a.rust):
            print(f"Rust binary not found at {a.rust} (build it: cargo build --release --manifest-path rust/Cargo.toml)", file=sys.stderr)
            return 2
        editions["rust"] = [a.rust]
    if not a.skip_scrawl:
        editions["scrawl"] = [sys.executable, str(ROOT / "scrawl" / "gossip_scrawl.py")]

    work = Path(tempfile.mkdtemp(prefix="gossip-parity-"))
    files: list[tuple[str, Path, str]] = []  # (id, path, kind)
    records = corpus.good_records(a.random)
    for r in records:
        v = G.validate_record(r)
        for suffix, content in (("gossip", G.render_json(v)), ("gossip.txt", G.render_text(v))):
            p = work / f"good_{r['gossip_id']}.{suffix}"
            p.write_bytes(content.encode("utf-8"))
            files.append((p.name, p, "good"))
    for name, data in corpus.odd_inputs():
        p = work / f"odd_{name}"
        p.write_bytes(data)
        files.append((p.name, p, "odd"))
    bad = []
    for name, data in corpus.bad_inputs():
        p = work / f"bad_{name}"
        p.write_bytes(data)
        bad.append((p.name, p))

    jobs: list[tuple[str, str, tuple[str, ...]]] = []
    for fid, p, _ in files:
        for ed in editions:
            for op in (("convert", str(p), "--to", "json"), ("convert", str(p), "--to", "txt"), ("info", str(p)), ("resume", str(p), "--target", "claude")):
                jobs.append((ed, fid, op))
    for fid, p in bad:
        for ed in editions:
            jobs.append((ed, fid, ("validate", str(p))))

    def do(job: tuple[str, str, tuple[str, ...]]) -> tuple[tuple[str, str, tuple[str, ...]], tuple[int, bytes, bytes]]:
        ed, _, op = job
        return job, run(editions[ed] + list(op))

    with ThreadPoolExecutor(max_workers=8) as ex:
        results = dict(ex.map(do, jobs))

    failures: list[str] = []
    checks = 0
    for (ed, fid, op), res in results.items():
        if ed == "python":
            continue
        ref = results[("python", fid, op)]
        checks += 1
        if res != ref:
            failures.append(f"{ed} differs from python on {fid} {op[0]} {' '.join(op[2:])}: exit {res[0]} vs {ref[0]}; stderr {res[2][:200]!r} vs {ref[2][:200]!r}")
    py_ok = 0
    for fid, p, kind in files:
        code, out, err = results[("python", fid, ("convert", str(p), "--to", "json"))]
        if code != 0:
            failures.append(f"python could not load {kind} input {fid}: {err!r}")
        else:
            py_ok += 1
    for fid, p in bad:
        code, _, err = results[("python", fid, ("validate", str(p)))]
        if code != 4 or not err.startswith(b"gossip: error: "):
            failures.append(f"bad input {fid} was not rejected cleanly: exit {code} {err!r}")

    # extraction: every attachment of every good JSON record, by every edition
    extract_checks = 0
    for r in records:
        if not r["files"]:
            continue
        src = work / f"good_{r['gossip_id']}.gossip"
        for f in r["files"]:
            digests = {}
            for ed in editions:
                out_dir = work / f"x_{ed}_{r['gossip_id']}"
                out_dir.mkdir(exist_ok=True)
                code, _, err = run(editions[ed] + ["extract", str(src), f["name"], "--out-dir", str(out_dir)])
                target = out_dir / f["name"]
                digests[ed] = (code, hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None)
            want = hashlib.sha256(G.base64.b64decode(f["data"])).hexdigest()
            extract_checks += 1
            if any(d != (0, want) for d in digests.values()):
                failures.append(f"extract {r['gossip_id']}/{f['name']}: {digests}")

    # create: same arguments, same bytes (and the same failure when an attachment is missing)
    att_dir = work / "att"
    att_dir.mkdir()
    (att_dir / "notes.txt").write_bytes(b"line one\nline two\n")
    (att_dir / "pic.PNG").write_bytes(bytes(range(200)))
    create_cases = [
        ["--topic", "Create test", "--summary", "Sum\n## mary", "--source-ai", "grok", "--key-point", "a\nb", "--keypoints", "c, d",
         "--question", "q?", "--continuation", "next", "--id", "gossip_create_1", "--created", "2026-12-17T04:23:42.317Z",
         "--files", str(att_dir / "notes.txt"), str(att_dir / "pic.PNG")],
        ["--topic", "Bad attach", "--summary", "S", "--id", "gossip_create_2", "--created", "2026-12-17T04:23:42Z", "--files", str(att_dir / "missing.pdf")],
        ["--topic", "Bad time", "--summary", "S", "--created", "yesterday"],
        ["--topic", "Bad id", "--summary", "S", "--id", "has space"],
        ["--topic", "", "--summary", "S"],
    ]
    create_checks = 0
    for i, args in enumerate(create_cases):
        outs = {}
        for fmt in ("gossip", "gossip.txt"):
            for ed in editions:
                out = work / f"create_{i}_{ed}.{fmt}"
                code, stdout, err = run(editions[ed] + ["create", *args, "--output", str(out)])
                outs[(ed, fmt)] = (code, out.read_bytes() if out.exists() else None, err.replace(str(out).encode(), b"OUT"))
            ref = outs[("python", fmt)]
            for ed in editions:
                create_checks += 1
                if outs[(ed, fmt)] != ref:
                    failures.append(f"create case {i} ({fmt}): {ed} {outs[(ed, fmt)][0]} {outs[(ed, fmt)][2]!r} vs python {ref[0]} {ref[2]!r}")

    browser_checks = 0
    if not a.skip_browser:
        node = shutil.which("node")
        dump = ROOT / "tests" / "browser" / "parity_dump.mjs"
        if not node:
            print("node not found (use --skip-browser)", file=sys.stderr)
            return 2
        manifest = work / "manifest.json"
        manifest.write_text(json.dumps([{"id": fid, "path": str(p)} for fid, p, _ in files] + [{"id": fid, "path": str(p)} for fid, p in bad]))
        out_json = work / "browser.json"
        code, _, err = run([node, str(dump), str(manifest), str(out_json)], cwd=str(ROOT / "tests" / "browser"))
        if code != 0:
            print(err.decode(errors="replace"), file=sys.stderr)
            return 1
        browser = json.loads(out_json.read_text(encoding="utf-8"))
        for fid, p, _ in files:
            b = browser[fid]
            ref_json = results[("python", fid, ("convert", str(p), "--to", "json"))][1].decode()
            ref_txt = results[("python", fid, ("convert", str(p), "--to", "txt"))][1].decode()
            ref_info = results[("python", fid, ("info", str(p)))][1].decode()
            ref_resume = results[("python", fid, ("resume", str(p), "--target", "claude"))][1].decode()
            for label, got, want in (("json", b.get("json"), ref_json), ("txt", b.get("text"), ref_txt), ("info", b.get("info"), ref_info), ("resume", b.get("resume"), ref_resume)):
                browser_checks += 1
                if got != want:
                    failures.append(f"browser differs from python on {fid} {label}: {str(b.get('error'))[:200]}")
        for fid, p in bad:
            _, _, err = results[("python", fid, ("validate", str(p)))]
            want = err.decode().strip().removeprefix("gossip: error: ").removeprefix(f"{p}: ")
            browser_checks += 1
            if browser[fid].get("error") != want:
                failures.append(f"browser error differs on {fid}: {browser[fid].get('error')!r} vs {want!r}")

    names = ", ".join(editions) + ("" if a.skip_browser else ", browser")
    print(f"editions: {names}")
    print(f"inputs: {len(records)} good records x 2 forms, {len(corpus.odd_inputs())} odd inputs ({py_ok} of {len(files)} good and odd files load in Python), {len(bad)} bad inputs")
    print(f"command runs: {len(jobs)}; cross-edition comparisons: {checks} CLI, {extract_checks} extract, {create_checks} create, {browser_checks} browser")
    if failures:
        print(f"FAILED: {len(failures)} mismatches")
        for f in failures[:40]:
            print("  " + f)
        print(f"(work dir kept: {work})")
        return 1
    shutil.rmtree(work, ignore_errors=True)
    print("parity: all editions agree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
