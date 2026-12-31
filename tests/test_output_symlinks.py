# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""Output files: symbolic links are never written through, even with --force."""

import json
import os
import shutil
import stat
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


def run(cmd, *args):
    p = subprocess.run(cmd + [str(a) for a in args], capture_output=True, text=True, timeout=60)
    assert "Traceback" not in p.stderr and "panicked" not in p.stderr, p.stderr
    return p


def command(op, source):
    return {
        "create": ["create", "--topic", "Trip", "--summary", "Plan a trip."],
        "resume": ["resume", source],
        "convert": ["convert", source, "--to", "txt"],
    }[op]


@pytest.fixture
def source(tmp_path):
    out = tmp_path / "source.gossip"
    p = run(edition("python"), "create", "--topic", "Trip", "--summary", "Plan a trip.", "--output", out)
    assert p.returncode == 0, p.stderr
    return out


def symlink(link, target, directory=False):
    try:
        os.symlink(target, link, target_is_directory=directory)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not available")


@pytest.mark.parametrize("name", ["python", "rust", "scrawl"])
@pytest.mark.parametrize("op", ["create", "resume", "convert"])
@pytest.mark.parametrize("kind", ["live", "dangling", "directory"])
@pytest.mark.parametrize("force", [False, True])
def test_output_symlinks_are_refused(tmp_path, source, name, op, kind, force):
    cmd = edition(name)
    target = tmp_path / "target"
    if kind == "live":
        target.write_bytes(b"keep me")
    elif kind == "directory":
        target.mkdir()
    link = tmp_path / "link.gossip"
    symlink(link, target, directory=kind == "directory")
    args = command(op, source) + ["--output", link] + (["--force"] if force else [])
    p = run(cmd, *args)
    assert p.returncode == 3, p.stderr
    assert p.stdout == ""
    assert p.stderr == f"gossip: error: {link}: is a symbolic link; refusing to write through it\n"
    assert link.is_symlink()
    if kind == "live":
        assert target.read_bytes() == b"keep me"
    elif kind == "dangling":
        assert not target.exists()
    else:
        assert list(target.iterdir()) == []


@pytest.mark.parametrize("name", ["python", "rust", "scrawl"])
@pytest.mark.parametrize("op", ["create", "resume", "convert"])
def test_regular_output_and_symlinked_parent(tmp_path, source, name, op):
    cmd = edition(name)
    expected = tmp_path / "expected.out"
    p = run(edition("python"), *command(op, source), "--output", expected)
    assert p.returncode == 0, p.stderr

    real = tmp_path / "real"
    real.mkdir()
    parent = tmp_path / "parent"
    symlink(parent, real, directory=True)
    out = parent / "out.gossip"
    p = run(cmd, *command(op, source), "--output", out)
    assert p.returncode == 0, p.stderr
    assert b"\r\n" not in out.read_bytes()

    out.write_bytes(b"old content" * 1000)
    before = out.read_bytes()
    p = run(cmd, *command(op, source), "--output", out)
    assert p.returncode == 3 and "already exists (use --force to replace it)" in p.stderr
    assert out.read_bytes() == before

    p = run(cmd, *command(op, source), "--output", out, "--force")
    assert p.returncode == 0, p.stderr
    if op != "create":
        assert out.read_bytes() == expected.read_bytes()
    else:
        assert json.loads(out.read_text(encoding="utf-8"))["metadata"]["topic"] == "Trip"

    p = run(cmd, *command(op, source), "--output", real, "--force")
    assert p.returncode == 3 and "is a directory" in p.stderr


@pytest.mark.parametrize("force", [False, True])
def test_save_refuses_symlinks(tmp_path, source, force):
    g = gossip.Gossip.load(str(source))
    target = tmp_path / "target"
    target.write_bytes(b"keep me")
    link = tmp_path / "link.gossip"
    symlink(link, target)
    with pytest.raises(gossip.GossipError) as e:
        g.save(link, force=force)
    assert e.value.kind == gossip.Kind.WRITE
    assert "is a symbolic link; refusing to write through it" in str(e.value)
    assert target.read_bytes() == b"keep me"


@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW"), reason="O_NOFOLLOW is not available")
@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize("dangling", [False, True])
def test_link_created_after_the_check_is_refused(tmp_path, monkeypatch, force, dangling):
    target = tmp_path / "target"
    if not dangling:
        target.write_bytes(b"keep me")
    link = tmp_path / "link.gossip"
    symlink(link, target)
    real_islink = os.path.islink
    real_lexists = os.path.lexists
    # Simulate a link that appeared after write_output's initial checks.
    monkeypatch.setattr(os.path, "islink", lambda p: False if os.fspath(p) == str(link) else real_islink(p))
    monkeypatch.setattr(os.path, "lexists", lambda p: False if os.fspath(p) == str(link) else real_lexists(p))
    with pytest.raises(gossip.GossipError) as e:
        gossip.write_output(str(link), "replacement", force)
    assert e.value.kind == gossip.Kind.WRITE
    if dangling:
        assert not target.exists()
    else:
        assert target.read_bytes() == b"keep me"


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
def test_new_output_keeps_default_permissions(tmp_path):
    out = tmp_path / "new.out"
    old = os.umask(0o027)
    try:
        gossip.write_output(str(out), "héllo\nsecond\n", False)
    finally:
        os.umask(old)
    assert stat.S_IMODE(out.stat().st_mode) == 0o640
    assert out.read_bytes() == "héllo\nsecond\n".encode("utf-8")
