# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""UTF-8 output when the CLI pipes or redirects its output, and refusal to overwrite hard links."""

import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import gossip

ROOT = Path(__file__).resolve().parent.parent
ROSETTA = os.environ.get("ROSETTA") or shutil.which("rosetta")
RUST = Path(os.environ.get("GOSSIP_RUST_BIN", ROOT / "rust" / "target" / "release" / "gossip"))


def edition(name):
    if name == "python":
        return [sys.executable, str(ROOT / "gossip.py")]
    if name == "scrawl":
        if not ROSETTA:
            pytest.skip("rosetta 1.4.0 not installed (set ROSETTA)")
        return [sys.executable, str(ROOT / "scrawl" / "gossip_scrawl.py")]
    if not RUST.is_file():
        pytest.skip("Rust edition not built (cargo build --release in rust/)")
    return [str(RUST)]


@pytest.fixture
def source(tmp_path):
    attachment = tmp_path / "attachment.txt"
    attachment.write_bytes(b"attachment data")
    g = gossip.Gossip(topic="Trip", summary="Plan a trip. 日本語 🚲", gossip_id="regression",
                      created="2026-12-30T00:00:00Z")
    g.add_file(str(attachment))
    out = tmp_path / "source.gossip"
    g.save(str(out))
    return out


def cp1252_env():
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "cp1252"
    env["PYTHONUTF8"] = "0"
    return env


@pytest.mark.parametrize("name", ["python", "rust", "scrawl"])
@pytest.mark.parametrize("op", ["resume", "txt", "json"])
def test_piped_output_is_utf8_with_cp1252(source, name, op):
    args = {
        "resume": ["resume", str(source)],
        "txt": ["convert", str(source), "--to", "txt"],
        "json": ["convert", str(source), "--to", "json"],
    }[op]
    g = gossip.Gossip.load(str(source))
    expected = {
        "resume": g.generate_resume_prompt(),
        "txt": g.to_text(),
        "json": g.to_json(),
    }[op]
    p = subprocess.run(edition(name) + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env=cp1252_env(), timeout=60)
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")
    assert p.stderr == b""
    assert p.stdout == expected.encode("utf-8")
    assert b"\r\n" not in p.stdout
    if op != "json":
        assert "═".encode("utf-8") in p.stdout


@pytest.mark.skipif(os.name != "posix", reason="arbitrary filename characters")
@pytest.mark.parametrize("name", ["python", "rust", "scrawl"])
def test_piped_errors_are_utf8_with_cp1252(tmp_path, name):
    missing = str(tmp_path / "missing-日本語═.gossip")
    p = subprocess.run(edition(name) + ["info", missing], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env=cp1252_env(), timeout=60)
    assert p.returncode == 3
    assert p.stdout == b""
    assert p.stderr.decode("utf-8") == f"gossip: error: {missing}: file not found\n"


@pytest.mark.parametrize("name", ["python", "scrawl"])
def test_redirected_output_is_utf8_with_cp1252(tmp_path, source, name):
    out = tmp_path / "redirected.txt"
    with out.open("wb") as fh:
        p = subprocess.run(edition(name) + ["resume", str(source)], stdout=fh, stderr=subprocess.PIPE,
                           env=cp1252_env(), timeout=60)
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")
    assert out.read_bytes() == gossip.Gossip.load(str(source)).generate_resume_prompt().encode("utf-8")


def test_main_allows_streams_without_reconfigure(source, monkeypatch):
    out, err = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    assert gossip.main(["resume", str(source)]) == 0
    assert "═" in out.getvalue()
    assert gossip.main(["info", str(source) + ".missing"]) == 3
    assert "file not found" in err.getvalue()


def args_for(op, source):
    return {
        "create": ["create", "--topic", "Trip", "--summary", "Plan a trip."],
        "resume": ["resume", str(source)],
        "convert": ["convert", str(source), "--to", "txt"],
        "extract": ["extract", str(source), "attachment.txt"],
    }[op]


@pytest.mark.parametrize("name", ["python", "rust", "scrawl"])
@pytest.mark.parametrize("op", ["create", "resume", "convert", "extract"])
@pytest.mark.parametrize("force", [False, True])
def test_hard_links_are_not_overwritten(tmp_path, source, name, op, force):
    cmd = edition(name)
    target = tmp_path / "target"
    target.write_bytes(b"keep me")
    link = tmp_path / "hardlink.out"
    os.link(target, link)
    assert os.stat(link).st_nlink == 2
    args = args_for(op, source) + ["--output", str(link)] + (["--force"] if force else [])
    p = subprocess.run(cmd + args, capture_output=True, timeout=60)
    assert p.returncode == (6 if op == "extract" else 3)
    assert p.stdout == b""
    message = "has multiple hard links; refusing to write through it" if force else "already exists (use --force to replace it)"
    assert p.stderr.decode("utf-8").splitlines() == [f"gossip: error: {link}: {message}"]
    assert target.read_bytes() == b"keep me"
    assert os.path.samefile(target, link)

    # Once the extra name is removed, the single remaining file can be replaced.
    target.unlink()
    p = subprocess.run(cmd + args_for(op, source) + ["--output", str(link), "--force"],
                       capture_output=True, timeout=60)
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")
    assert link.read_bytes() != b"keep me"


def test_python_library_refuses_hard_links(tmp_path, source):
    g = gossip.Gossip.load(str(source))
    target = tmp_path / "target.txt"
    target.write_bytes(b"keep me")
    link = tmp_path / "hardlink.txt"
    os.link(target, link)
    with pytest.raises(gossip.GossipError) as e:
        g.save(str(link))
    assert e.value.kind == gossip.Kind.WRITE
    assert "has multiple hard links" in str(e.value)
    with pytest.raises(gossip.GossipError) as e:
        g.extract_file("attachment.txt", str(link), force=True)
    assert e.value.kind == gossip.Kind.EXTRACT
    assert "has multiple hard links" in str(e.value)
    assert target.read_bytes() == b"keep me"


@pytest.mark.parametrize("op", ["save", "extract"])
def test_hard_link_created_when_opening_is_not_overwritten(tmp_path, source, monkeypatch, op):
    g = gossip.Gossip.load(str(source))
    out = tmp_path / "out"
    out.write_bytes(b"keep me")
    link = tmp_path / "other"
    real_open = os.open

    def open_and_link(path, flags, *args, **kwargs):
        if os.fspath(path) == str(out):
            os.link(out, link)
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", open_and_link)
    with pytest.raises(gossip.GossipError) as e:
        if op == "save":
            g.save(str(out))
        else:
            g.extract_file("attachment.txt", str(out), force=True)
    assert "has multiple hard links" in str(e.value)
    assert out.read_bytes() == link.read_bytes() == b"keep me"
