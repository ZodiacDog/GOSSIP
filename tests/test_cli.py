# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""Command-line tests: clean messages, exit codes, no tracebacks."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import corpus

ROOT = Path(__file__).resolve().parent.parent
CLI = [sys.executable, str(ROOT / "gossip.py")]


def gossip(*args, cwd=None):
    p = subprocess.run(CLI + [str(a) for a in args], capture_output=True, text=True, cwd=cwd, timeout=60)
    assert "Traceback" not in p.stderr, p.stderr
    return p


def make(tmp_path, name="a.gossip", *extra):
    out = tmp_path / name
    p = gossip("create", "--topic", "CLI test", "--summary", "Line one\n## heading-like", "--source-ai", "grok",
               "--key-point", "kp1", "--continuation", "Carry on.", "--keypoints", "kp2, kp3", "--question", "q1", "--id", "gossip_cli",
               "--created", "2026-12-17T04:23:42Z", "--output", out, *extra)
    assert p.returncode == 0, p.stderr
    return out


def test_version_and_help():
    p = gossip("--version")
    assert p.returncode == 0 and p.stdout.strip() == "gossip 1.1.0"
    p = gossip()
    assert p.returncode == 2 and "usage:" in p.stderr
    p = gossip("--help")
    assert p.returncode == 0 and "Exit codes" in p.stdout


@pytest.mark.parametrize(
    "args",
    [
        ["bogus"],
        ["create", "--topic", "x"],
        ["create", "--topic", "x", "--summary", "s", "--summary-file", "f", "--output", "o"],
        ["info"],
        ["convert", "x.gossip"],
        ["convert", "x.gossip", "--to", "yaml"],
        ["resume", "x.gossip", "--target", "bard"],
        ["create", "--top", "x", "--summary", "s", "--output", "o"],
    ],
)
def test_usage_errors_exit_2(args, tmp_path):
    p = gossip(*args, cwd=tmp_path)
    assert p.returncode == 2
    assert p.stderr.strip().splitlines()[-1].startswith("gossip: error: ")
    assert os.listdir(tmp_path) == []


def test_create_info_validate_convert_resume(tmp_path):
    j = make(tmp_path)
    t = make(tmp_path, "a.gossip.txt")
    assert j.read_text().startswith("{") and t.read_text().startswith("# GOSSIP [ID: gossip_cli]")
    info = gossip("info", j)
    assert info.returncode == 0
    lines = dict(line.split(": ", 1) for line in info.stdout.splitlines())
    assert lines["key_points"] == "3" and lines["open_questions"] == "1" and lines["format_version"] == "1.1"
    assert gossip("validate", j, t).stdout.splitlines() == [f"ok: {j}", f"ok: {t}"]
    assert gossip("convert", j, "--to", "txt").stdout == t.read_text()
    assert gossip("convert", t, "--to", "json").stdout == j.read_text()
    r = gossip("resume", t, "--target", "chatgpt")
    assert r.returncode == 0 and "## CONTINUE FROM HERE:" in r.stdout and "ATTACHMENT DATA" not in r.stdout
    out = tmp_path / "prompt.txt"
    r = gossip("resume", j, "--output", out)
    assert r.returncode == 0 and r.stdout.startswith(f"wrote {out}") and out.read_text().startswith("# GOSSIP")


def test_create_refuses_to_overwrite(tmp_path):
    j = make(tmp_path)
    before = j.read_bytes()
    p = gossip("create", "--topic", "other", "--summary", "s", "--output", j)
    assert p.returncode == 3 and "already exists (use --force" in p.stderr and j.read_bytes() == before
    p = gossip("create", "--topic", "other", "--summary", "s", "--output", j, "--force")
    assert p.returncode == 0 and j.read_bytes() != before


def test_create_with_missing_attachment_exits_5_and_writes_nothing(tmp_path):
    (tmp_path / "ok.txt").write_text("fine")
    out = tmp_path / "a.gossip"
    p = gossip("create", "--topic", "t", "--summary", "s", "--files", tmp_path / "ok.txt", tmp_path / "gone.pdf", "--output", out)
    assert p.returncode == 5
    assert p.stderr == f"gossip: error: could not attach '{tmp_path / 'gone.pdf'}': file not found\n"
    assert not out.exists()


def test_create_with_attachments_and_extract(tmp_path):
    data = bytes(range(256))
    (tmp_path / "blob.bin").write_bytes(data)
    j = make(tmp_path, "a.gossip", "--files", tmp_path / "blob.bin")
    out = tmp_path / "out"
    out.mkdir()
    p = gossip("extract", j, "blob.bin", "--out-dir", out)
    assert p.returncode == 0 and (out / "blob.bin").read_bytes() == data
    assert p.stdout == f"wrote {out / 'blob.bin'} (256 bytes)\n"
    p = gossip("extract", j, "blob.bin", "--out-dir", out)
    assert p.returncode == 6 and "already exists" in p.stderr
    p = gossip("extract", j, "blob.bin", "--out-dir", out, "--force")
    assert p.returncode == 0
    p = gossip("extract", j, "nope.bin", "--out-dir", out)
    assert p.returncode == 6 and "no attachment named 'nope.bin'" in p.stderr
    (out / "link").symlink_to(tmp_path / "victim")
    p = gossip("extract", j, "blob.bin", "--output", out / "link", "--force")
    assert p.returncode == 6 and "symbolic link" in p.stderr and not (tmp_path / "victim").exists()


def test_extract_rejects_traversal_names(tmp_path):
    raw = json.loads(make(tmp_path).read_text())
    raw["files"] = [{"name": "../../escape.txt", "type": "text/plain", "size": 1, "encoding": "base64", "data": "eA=="}]
    evil = tmp_path / "evil.gossip"
    evil.write_text(json.dumps(raw))
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    p = gossip("extract", evil, "../../escape.txt", "--out-dir", sub)
    assert p.returncode == 4 and "must be a plain file name" in p.stderr
    assert not (tmp_path / "escape.txt").exists()


def test_read_and_validation_errors(tmp_path):
    p = gossip("info", tmp_path / "missing.gossip")
    assert p.returncode == 3 and p.stderr == f"gossip: error: {tmp_path / 'missing.gossip'}: file not found\n"
    p = gossip("info", tmp_path)
    assert p.returncode == 3 and "is a directory" in p.stderr
    bad = tmp_path / "bad.gossip"
    bad.write_text("{not json")
    p = gossip("info", bad)
    assert p.returncode == 4 and p.stderr == f"gossip: error: {bad}: the file is not valid JSON\n"
    good = make(tmp_path)
    p = gossip("validate", good, bad, tmp_path / "missing")
    assert p.returncode == 4
    assert p.stdout == f"ok: {good}\n"
    assert len(p.stderr.splitlines()) == 2


def test_bad_created_and_id(tmp_path):
    for flag, value, text in (("--created", "yesterday", "field 'created'"), ("--id", "has space", "field 'gossip_id'")):
        p = gossip("create", "--topic", "t", "--summary", "s", flag, value, "--output", tmp_path / "x")
        assert p.returncode == 4 and text in p.stderr and not (tmp_path / "x").exists()


def test_summary_file(tmp_path):
    (tmp_path / "s.txt").write_bytes("caf\u00e9\r\nline two\r\n".encode())
    out = tmp_path / "x.gossip"
    p = gossip("create", "--topic", "t", "--summary-file", tmp_path / "s.txt", "--output", out)
    assert p.returncode == 0
    assert json.loads(out.read_text())["context"]["summary"] == "caf\u00e9\nline two\n"
    (tmp_path / "bad.txt").write_bytes(b"\xff\xfe")
    p = gossip("create", "--topic", "t", "--summary-file", tmp_path / "bad.txt", "--output", tmp_path / "y")
    assert p.returncode == 3 and "is not valid UTF-8 text" in p.stderr


def test_convert_output_refuses_existing(tmp_path):
    j = make(tmp_path)
    (tmp_path / "o.txt").write_text("keep")
    p = gossip("convert", j, "--to", "txt", "--output", tmp_path / "o.txt")
    assert p.returncode == 3 and (tmp_path / "o.txt").read_text() == "keep"


def test_every_bad_corpus_input_gives_one_clean_line(tmp_path):
    for name, data in corpus.bad_inputs():
        f = tmp_path / name
        f.write_bytes(data)
    p = gossip("validate", *sorted(tmp_path.iterdir()))
    assert p.returncode == 4 and p.stdout == ""
    lines = p.stderr.splitlines()
    assert len(lines) == len(corpus.bad_inputs())
    assert all(line.startswith("gossip: error: ") for line in lines)
