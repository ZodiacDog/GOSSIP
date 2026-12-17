#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""Keep the Content-Security-Policy hash in Gossip.html in step with its inline script.

  python3 scripts/csp_hash.py          # rewrite the hash
  python3 scripts/csp_hash.py --check  # exit 1 if it is out of date (CI)
"""

from __future__ import annotations

import base64
import hashlib
import re
import sys
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "Gossip.html"


def expected(html: str) -> str:
    m = re.search(r"<script>(.*?)</script>", html, re.DOTALL)
    if not m:
        raise SystemExit("no inline <script> in Gossip.html")
    return base64.b64encode(hashlib.sha256(m.group(1).encode("utf-8")).digest()).decode("ascii")


def main() -> int:
    html = PAGE.read_text(encoding="utf-8")
    want = expected(html)
    cur = re.search(r"script-src 'sha256-([^']*)'", html)
    if not cur:
        print("Gossip.html has no script-src sha256 entry", file=sys.stderr)
        return 1
    if "--check" in sys.argv:
        if cur.group(1) != want:
            print(f"CSP hash is out of date: have {cur.group(1)}, want {want}", file=sys.stderr)
            return 1
        print(f"CSP hash ok: sha256-{want}")
        return 0
    PAGE.write_text(html.replace(f"'sha256-{cur.group(1)}'", f"'sha256-{want}'"), encoding="utf-8")
    print(f"CSP hash set: sha256-{want}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
