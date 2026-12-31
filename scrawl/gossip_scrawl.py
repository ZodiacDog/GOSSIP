#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""Gossip, SCRAWL edition: the same commands as gossip.py, with every decision made by SCRAWL.

  python3 scrawl/gossip_scrawl.py convert notes.gossip --to txt
  python3 scrawl/gossip_scrawl.py validate notes.gossip

SCRAWL is a register machine with no strings, so this Python host reads and writes the bytes,
parses JSON and splits lines. The five decisions run as SCRAWL programs on the rosetta 1.4.0 VM:

  line_escape.scrawl   does a summary/continuation line need a leading backslash
  name_gate.scrawl     the first problem with an attachment name (this is the path-traversal guard)
  entry_gate.scrawl    the first problem with an attachment entry, which picks the error message
  extract_gate.scrawl  may an attachment be written to this path (existing file, symbolic link)
  exit_code.scrawl     the exit code for each kind of error

scripts/parity.py checks that this edition writes the same bytes and errors as the others.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import gossip  # noqa: E402
from scrawl_vm import VM, RosettaMissingError  # noqa: E402


class ScrawlDecider(gossip.Decider):
    def __init__(self, vm: VM) -> None:
        self.vm = vm

    def escape(self, line_class: int) -> int:
        return self.vm.call("line_escape.scrawl", [line_class])[0]

    def name(self, flags: list[int]) -> int:
        return self.vm.call("name_gate.scrawl", flags)[0]

    def entry(self, flags: list[int]) -> int:
        return self.vm.call("entry_gate.scrawl", flags)[0]

    def extract(self, flags: list[int]) -> int:
        return self.vm.call("extract_gate.scrawl", flags)[0]

    def exit_code(self, kind: int) -> int:
        return self.vm.call("exit_code.scrawl", [kind])[0]


def main(argv: list[str] | None = None) -> int:
    gossip.configure_output()
    try:
        vm = VM()
    except RosettaMissingError as exc:
        print(f"gossip: error: {exc}", file=sys.stderr)
        return 1
    gossip.set_decider(ScrawlDecider(vm))
    return gossip.main(argv)


if __name__ == "__main__":
    sys.exit(main())
