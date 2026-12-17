# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""SCRAWL edition: the five decision programs agree with Python on every case (needs rosetta 1.4.0)."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ROSETTA = os.environ.get("ROSETTA") or shutil.which("rosetta")
pytestmark = pytest.mark.skipif(not ROSETTA, reason="rosetta 1.4.0 not installed (set ROSETTA)")


def test_scrawl_programs_match_python_policies():
    p = subprocess.run([sys.executable, str(ROOT / "scrawl" / "check_scrawl.py"), "--json"], capture_output=True, text=True, timeout=600)
    assert p.returncode == 0, p.stderr
    report = json.loads(p.stdout)
    assert report["mismatch_count"] == 0, report["mismatches"]
    assert len(report["programs"]) == 5


def test_scrawl_host_writes_the_same_file(tmp_path):
    args = ["create", "--topic", "S", "--summary", "## x\n\\y", "--key-point", "a\nb", "--id", "gossip_s", "--created", "2026-12-17T04:23:42Z"]
    py = tmp_path / "py.gossip.txt"
    sc = tmp_path / "sc.gossip.txt"
    assert subprocess.run([sys.executable, str(ROOT / "gossip.py"), *args, "--output", str(py)]).returncode == 0
    assert subprocess.run([sys.executable, str(ROOT / "scrawl" / "gossip_scrawl.py"), *args, "--output", str(sc)]).returncode == 0
    assert py.read_bytes() == sc.read_bytes()
