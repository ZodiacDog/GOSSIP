#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""Gossip: save a summary of an AI conversation as a small file you can carry to another AI.

A Gossip record holds a topic, a summary, key points, open questions, an optional "continue from
here" note and optional attachments. It is written either as JSON (.gossip) or as a plain-text
layout (.gossip.txt) that you can paste straight into a chat. Both forms load back losslessly.

Library use:

    from gossip import Gossip
    g = Gossip(topic="Trip plan", summary="We compared two routes...", source_ai="claude")
    g.save("trip.gossip")
    again = Gossip.load("trip.gossip")
    print(again.generate_resume_prompt("chatgpt"))

Command line: python gossip.py --help (or gossip --help after pip install .).

This file is the Python edition. The Rust edition (rust/) and the SCRAWL edition (scrawl/) read and
write byte-identical files; scripts/parity.py checks that.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

__version__ = "1.1.1"
FORMAT_VERSION = "1.1"
READABLE_VERSIONS = ("1.0", "1.1")
CREATED_BY = "Gossip v1.1"
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_ATTACHMENT_BYTES = 32 * 1024 * 1024
MAX_SAFE_INT = 9007199254740991
MAX_JSON_DEPTH = 127
SEP = "\u2550" * 63
B64_LINE = 76
TEXT_TITLE = "AI Conversation Context Transfer File"
TEXT_FORMAT_LINE = "Format: Gossip 1.1"
LEGACY_TITLE = "Created by Gossip - Universal AI Integration Layer"
DATA_NOTE = "Base64 copies of the attachments, so Gossip tools can restore them. AI readers can skip this section."

H_CONTEXT = "## CONVERSATION CONTEXT"
H_KEY_POINTS = "## KEY POINTS & DECISIONS"
H_QUESTIONS = "## OPEN QUESTIONS / NEXT STEPS"
H_FILES = "## ATTACHED FILES"
H_CONTINUE = "## CONTINUE FROM HERE:"
H_INSTRUCTIONS = "## INSTRUCTIONS FOR AI SYSTEMS:"
H_DATA = "## ATTACHMENT DATA"
SECTION_ORDER = [H_CONTEXT, H_KEY_POINTS, H_QUESTIONS, H_FILES, H_CONTINUE, H_INSTRUCTIONS, H_DATA]

INSTRUCTIONS = [
    "This is a Gossip file: a summary of an earlier AI conversation that the user",
    "wants to continue here. Read it, treat the key points and decisions as agreed",
    "context, keep the open questions in mind, and continue from the \"Continue from",
    "here\" section. If attachments are listed but you cannot see them, say so and",
    "work from the summary.",
]

TARGETS = ["universal", "claude", "chatgpt", "gemini", "grok"]
TARGET_NOTES = {
    "universal": "",
    "claude": "[Note for Claude: this context comes from another AI conversation. Continue it with the same depth and care.]",
    "chatgpt": "[Note for ChatGPT: this context comes from another AI conversation. Continue it with the same level of detail.]",
    "gemini": "[Note for Gemini: this context comes from another AI conversation. Continue from where it left off.]",
    "grok": "[Note for Grok: this context comes from another AI conversation. Keep the same depth and pick up where it left off.]",
}

MIME_TYPES = {
    ".txt": "text/plain",
    ".pdf": "application/pdf",
    ".json": "application/json",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".csv": "text/csv",
    ".md": "text/markdown",
    ".py": "text/x-python",
    ".rs": "text/x-rust",
    ".js": "text/javascript",
    ".html": "text/html",
    ".xml": "text/xml",
    ".zip": "application/zip",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

TOP_KEYS = ["version", "gossip_id", "created", "metadata", "context", "files", "continuation"]
META_KEYS = ["topic", "source_ai", "created_by", "user_id"]
CONTEXT_KEYS = ["summary", "key_points", "open_questions"]
FILE_KEYS = ["name", "type", "size", "encoding", "data"]

_ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
_CREATED_RE = re.compile(
    r"[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])T([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]"
    r"(\.[0-9]{1,9})?(Z|[+-]([01][0-9]|2[0-3]):[0-5][0-9])"
)
_B64_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
_B64_INDEX = {c: i for i, c in enumerate(_B64_ALPHABET)}
_SIZE_RE = re.compile(r"0|[1-9][0-9]{0,15}")


# ── errors and exit codes ────────────────────────────────────────────────────────────────────


class Kind:
    """What went wrong; exit_policy() turns it into the command-line exit code."""

    OK = 0
    USAGE = 1
    READ = 2
    INVALID = 3
    ATTACH = 4
    EXTRACT = 5
    WRITE = 6


class GossipError(ValueError):
    """A clean, user-facing error. 'kind' is one of the Kind values."""

    def __init__(self, message: str, kind: int = Kind.INVALID) -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind


# ── decision policies (mirrored by rust/src/policy.rs and scrawl/programs/*.scrawl) ───────────


def escape_policy(line_class: int) -> int:
    """1 when a summary/continuation line must get a leading backslash in the text layout.

    line_class: 0 ordinary, 1 starts with a backslash, 2 starts with '#', 3 starts with '═'.
    """
    return 1 if line_class in (1, 2, 3) else 0


def name_policy(not_string: int, empty: int, too_long: int, separator: int, dot: int, control: int, duplicate: int) -> int:
    """First problem with an attachment name: 1 not a string, 2 empty, 3 over 255 bytes,
    4 contains / or \\, 5 is . or .., 6 control character, 7 duplicate; 0 when it is fine."""
    for code, flag in enumerate((not_string, empty, too_long, separator, dot, control, duplicate), start=1):
        if flag:
            return code
    return 0


def entry_policy(
    not_object: int, keys: int, name_code: int, bad_type: int, bad_size: int, bad_encoding: int, bad_base64: int, mismatch: int
) -> int:
    """First problem with one attachment entry: 1 not an object, 2 missing or unknown keys,
    11-17 the name problem (10 + name_policy code; 18 for any larger code), 20 type, 21 size,
    22 encoding, 23 base64 data, 24 size does not match the data; 0 when it is fine."""
    if not_object:
        return 1
    if keys:
        return 2
    if name_code:
        return 10 + min(name_code, 8)
    for code, flag in ((20, bad_type), (21, bad_size), (22, bad_encoding), (23, bad_base64), (24, mismatch)):
        if flag:
            return code
    return 0


def extract_policy(exists: int, symlink: int, force: int) -> int:
    """May an attachment be written to this path? 0 write, 1 refuse (exists, no --force),
    2 refuse (it is a symbolic link, even with --force)."""
    if symlink:
        return 2
    if exists and not force:
        return 1
    return 0


def exit_policy(kind: int) -> int:
    """Exit code for an error kind: ok 0, usage 2, read 3, invalid 4, attach 5, extract 6,
    write 3; anything else 1."""
    return {0: 0, 1: 2, 2: 3, 3: 4, 4: 5, 5: 6, 6: 3}.get(kind, 1)


class Decider:
    """The five decisions. The SCRAWL edition swaps in a decider that runs them on the rosetta VM."""

    def escape(self, line_class: int) -> int:
        return escape_policy(line_class)

    def name(self, flags: list[int]) -> int:
        return name_policy(*flags)

    def entry(self, flags: list[int]) -> int:
        return entry_policy(*flags)

    def extract(self, flags: list[int]) -> int:
        return extract_policy(*flags)

    def exit_code(self, kind: int) -> int:
        return exit_policy(kind)


DECIDER: Decider = Decider()


def set_decider(decider: Decider) -> None:
    global DECIDER
    DECIDER = decider


# ── small helpers shared by validation and the text layout ──────────────────────────────────


def show(value: str) -> str:
    """A safe, short form of a string for error messages (control characters escaped)."""
    chars = list(value)
    out = []
    for ch in chars[:40]:
        o = ord(ch)
        out.append(f"\\u{o:04x}" if o < 0x20 or 0x7F <= o <= 0x9F else ch)
    return "".join(out) + ("\u2026" if len(chars) > 40 else "")


def _has_control(value: str, multiline: bool) -> bool:
    for ch in value:
        o = ord(ch)
        if o == 0x7F or (o < 0x20 and not (multiline and ch in "\n\t")):
            return True
    return False


def _codepoint_sorted(keys: Iterable[str]) -> list[str]:
    return sorted(keys)


def _b64_ok(data: str) -> bool:
    if len(data) % 4:
        return False
    if not data:
        return True
    pad = 2 if data.endswith("==") else 1 if data.endswith("=") else 0
    body = data[: len(data) - pad]
    if any(c not in _B64_INDEX for c in body):
        return False
    if pad == 1 and _B64_INDEX[body[-1]] & 0b11:
        return False
    if pad == 2 and _B64_INDEX[body[-1]] & 0b1111:
        return False
    return True


def _b64_len(data: str) -> int:
    if not data:
        return 0
    pad = 2 if data.endswith("==") else 1 if data.endswith("=") else 0
    return len(data) // 4 * 3 - pad


def _size_ok(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return 0 <= value <= MAX_SAFE_INT
    if isinstance(value, float):
        return value.is_integer() and 0 <= value <= MAX_SAFE_INT
    return False


def line_class(line: str) -> int:
    if line.startswith("\\"):
        return 1
    if line.startswith("#"):
        return 2
    if line.startswith("\u2550"):
        return 3
    return 0


# ── validation ───────────────────────────────────────────────────────────────────────────────


def _fail(message: str) -> None:
    raise GossipError(message, Kind.INVALID)


def _unknown(obj: dict[str, Any], allowed: list[str], prefix: str) -> None:
    extra = [k for k in obj if k not in allowed]
    if extra:
        _fail(f"unknown field '{prefix}{show(_codepoint_sorted(extra)[0])}'")


def _check_line(obj: dict[str, Any], key: str, path: str, required: bool) -> str | None:
    if key not in obj:
        if required:
            _fail(f"missing field '{path}'")
        return None
    value = obj[key]
    if not isinstance(value, str):
        _fail(f"field '{path}' must be a string")
    if value == "":
        _fail(f"field '{path}' must not be empty")
    if _has_control(value, False):
        _fail(f"field '{path}' must be one line without control characters")
    return value


def _check_block(value: Any, path: str, allow_empty: bool) -> str:
    if not isinstance(value, str):
        _fail(f"field '{path}' must be a string")
    if value == "" and not allow_empty:
        _fail(f"field '{path}' must not be empty")
    if _has_control(value, True):
        _fail(f"field '{path}' contains a control character (only line breaks and tabs are allowed)")
    return value


def _check_list(obj: dict[str, Any], key: str, path: str) -> list[str]:
    if key not in obj:
        return []
    value = obj[key]
    if not isinstance(value, list):
        _fail(f"field '{path}' must be a list")
    return [_check_block(item, f"{path}[{i}]", False) for i, item in enumerate(value)]


def _entry_flags(entry: Any, seen: set[str]) -> list[int]:
    if not isinstance(entry, dict):
        return [1, 0, 0, 0, 0, 0, 0, 0]
    keys = int(any(k not in entry for k in FILE_KEYS) or any(k not in FILE_KEYS for k in entry))
    if keys:
        return [0, 1, 0, 0, 0, 0, 0, 0]
    name = entry["name"]
    if isinstance(name, str):
        name_flags = [
            0,
            int(name == ""),
            int(len(name.encode("utf-8")) > 255),
            int("/" in name or "\\" in name),
            int(name in (".", "..")),
            int(_has_control(name, False)),
            int(name in seen),
        ]
    else:
        name_flags = [1, 0, 0, 0, 0, 0, 0]
    name_code = DECIDER.name(name_flags)
    ftype = entry["type"]
    bad_type = int(not isinstance(ftype, str) or _has_control(ftype, False))
    bad_size = int(not _size_ok(entry["size"]))
    bad_encoding = int(not isinstance(entry["encoding"], str) or entry["encoding"] != "base64")
    data = entry["data"]
    bad_b64 = int(not isinstance(data, str) or not _b64_ok(data))
    mismatch = 0
    if not bad_size and not bad_b64:
        mismatch = int(_b64_len(data) != int(entry["size"]))
    return [0, 0, name_code, bad_type, bad_size, bad_encoding, bad_b64, mismatch]


_NAME_MESSAGES = {
    11: "must be a string",
    12: "must not be empty",
    13: "must be at most 255 bytes",
    14: "must be a plain file name without / or \\",
    15: "must not be . or ..",
    16: "must not contain control characters",
}


def _entry_message(code: int, entry: Any, i: int) -> str:
    p = f"files[{i}]"
    if code == 1:
        return f"field '{p}' must be an object"
    if code == 2:
        for k in FILE_KEYS:
            if k not in entry:
                return f"missing field '{p}.{k}'"
        extra = _codepoint_sorted(k for k in entry if k not in FILE_KEYS)
        return f"unknown field '{p}.{show(extra[0])}'"
    if code in _NAME_MESSAGES:
        return f"field '{p}.name' {_NAME_MESSAGES[code]}"
    if code == 17:
        return f"duplicate attachment name '{show(entry['name'])}'"
    if code == 20:
        return f"field '{p}.type' must be a one-line string"
    if code == 21:
        return f"field '{p}.size' must be a whole number from 0 to {MAX_SAFE_INT}"
    if code == 22:
        return f"field '{p}.encoding' must be \"base64\""
    if code == 23:
        return f"field '{p}.data' must be standard base64 (A-Z a-z 0-9 + / with = padding)"
    if code == 24:
        return f"field '{p}.size' says {int(entry['size'])} bytes but the data holds {_b64_len(entry['data'])} bytes"
    return f"field '{p}' is not valid"


def validate_record(raw: Any) -> dict[str, Any]:
    """Check a parsed record and return its normalized form. Raises GossipError with the first
    problem, in a fixed order that every edition shares."""
    if not isinstance(raw, dict):
        _fail("expected a JSON object at the top level")
    _unknown(raw, TOP_KEYS, "")
    if "version" not in raw:
        _fail("missing field 'version'")
    version = raw["version"]
    if not isinstance(version, str) or version not in READABLE_VERSIONS:
        _fail("field 'version' must be \"1.0\" or \"1.1\"")
    if "gossip_id" not in raw:
        _fail("missing field 'gossip_id'")
    gid = raw["gossip_id"]
    if not isinstance(gid, str):
        _fail("field 'gossip_id' must be a string")
    if not _ID_RE.fullmatch(gid):
        _fail("field 'gossip_id' must be 1-128 characters from A-Z a-z 0-9 _ . : -")
    if "created" not in raw:
        _fail("missing field 'created'")
    created = raw["created"]
    if not isinstance(created, str):
        _fail("field 'created' must be a string")
    if not _CREATED_RE.fullmatch(created):
        _fail("field 'created' must be an ISO 8601 time with a time zone, like 2026-12-17T04:23:42Z")

    if "metadata" not in raw:
        _fail("missing field 'metadata'")
    meta = raw["metadata"]
    if not isinstance(meta, dict):
        _fail("field 'metadata' must be an object")
    _unknown(meta, META_KEYS, "metadata.")
    metadata: dict[str, str] = {}
    for key, required in (("topic", True), ("source_ai", True), ("created_by", False), ("user_id", False)):
        value = _check_line(meta, key, f"metadata.{key}", required)
        if value is not None:
            metadata[key] = value

    if "context" not in raw:
        _fail("missing field 'context'")
    ctx = raw["context"]
    if not isinstance(ctx, dict):
        _fail("field 'context' must be an object")
    _unknown(ctx, CONTEXT_KEYS, "context.")
    if "summary" not in ctx:
        _fail("missing field 'context.summary'")
    summary = _check_block(ctx["summary"], "context.summary", False)
    key_points = _check_list(ctx, "key_points", "context.key_points")
    open_questions = _check_list(ctx, "open_questions", "context.open_questions")

    files_out: list[dict[str, Any]] = []
    if "files" in raw:
        files = raw["files"]
        if not isinstance(files, list):
            _fail("field 'files' must be a list")
        seen: set[str] = set()
        for i, entry in enumerate(files):
            code = DECIDER.entry(_entry_flags(entry, seen))
            if code:
                _fail(_entry_message(code, entry, i))
            seen.add(entry["name"])
            files_out.append(
                {
                    "name": entry["name"],
                    "type": entry["type"],
                    "size": int(entry["size"]),
                    "encoding": "base64",
                    "data": entry["data"],
                }
            )
    continuation = ""
    if "continuation" in raw:
        continuation = _check_block(raw["continuation"], "continuation", True)
    return {
        "version": version,
        "gossip_id": gid,
        "created": created,
        "metadata": metadata,
        "context": {"summary": summary, "key_points": key_points, "open_questions": open_questions},
        "files": files_out,
        "continuation": continuation,
    }


# ── JSON parsing ─────────────────────────────────────────────────────────────────────────────

_SURROGATE_RE = re.compile("[\ud800-\udfff]")


class _BadJSON(Exception):
    pass


def _reject_constant(_name: str) -> Any:
    raise _BadJSON()


def _clean(value: Any, depth: int) -> Any:
    """Match serde_json: lone surrogate escapes, numbers outside the f64 range and nesting
    deeper than 127 levels are not valid JSON."""
    if isinstance(value, dict):
        if depth + 1 > MAX_JSON_DEPTH:
            raise _BadJSON()
        out = {}
        for k, v in value.items():
            out[_clean(k, depth)] = _clean(v, depth + 1)
        return out
    if isinstance(value, list):
        if depth + 1 > MAX_JSON_DEPTH:
            raise _BadJSON()
        return [_clean(v, depth + 1) for v in value]
    if isinstance(value, str):
        if _SURROGATE_RE.search(value):
            raise _BadJSON()
        return value
    if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        raise _BadJSON()
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) > 1.7976931348623157e308:
        raise _BadJSON()
    return value


def parse_json_text(text: str) -> dict[str, Any]:
    try:
        raw = json.loads(text, parse_constant=_reject_constant)
        raw = _clean(raw, 0)
    except (ValueError, RecursionError, _BadJSON):
        raise GossipError("the file is not valid JSON", Kind.INVALID) from None
    return validate_record(raw)


# ── text layout ──────────────────────────────────────────────────────────────────────────────


def _block_lines(text: str) -> list[str]:
    return ["\\" + line if DECIDER.escape(line_class(line)) else line for line in text.split("\n")]


def _bullet_lines(items: list[str]) -> list[str]:
    out = []
    for item in items:
        parts = item.split("\n")
        out.append("\u2022 " + parts[0])
        out.extend("  " + p for p in parts[1:])
    return out


def render_text(rec: dict[str, Any], include_data: bool = True) -> str:
    meta = rec["metadata"]
    lines = [
        f"# GOSSIP [ID: {rec['gossip_id']}]",
        SEP,
        TEXT_TITLE,
        TEXT_FORMAT_LINE,
        SEP,
        "",
        f"**Topic:** {meta['topic']}",
        f"**Source AI:** {meta['source_ai']}",
        f"**Created:** {rec['created']}",
    ]
    if "created_by" in meta:
        lines.append(f"**Created by:** {meta['created_by']}")
    if "user_id" in meta:
        lines.append(f"**User ID:** {meta['user_id']}")

    def section(header: str, content: list[str]) -> None:
        lines.extend(["", SEP, header, ""])
        lines.extend(content)

    section(H_CONTEXT, _block_lines(rec["context"]["summary"]))
    section(H_KEY_POINTS, _bullet_lines(rec["context"]["key_points"]))
    section(H_QUESTIONS, _bullet_lines(rec["context"]["open_questions"]))
    files = rec["files"]
    if files:
        section(H_FILES, [f"\u2022 {f['name']} ({f['type'] or 'unknown type'}, {f['size']} bytes)" for f in files])
    if rec["continuation"]:
        section(H_CONTINUE, _block_lines(rec["continuation"]))
    section(H_INSTRUCTIONS, list(INSTRUCTIONS))
    if include_data and files:
        data = [DATA_NOTE]
        for f in files:
            data.extend(["", f"name: {f['name']}", f"type: {f['type']}", f"size: {f['size']}", "data:"])
            d = f["data"]
            data.extend(d[i : i + B64_LINE] for i in range(0, len(d), B64_LINE))
        section(H_DATA, data)
    lines.extend(["", SEP])
    return "\n".join(lines) + "\n"


def _tfail(n: int, message: str) -> None:
    raise GossipError(f"line {n}: {message}", Kind.INVALID)


def _field_after(line: str, prefix: str) -> str | None:
    """'name: x' -> 'x'; also accepts 'name:' (an editor removed the trailing space)."""
    if line == prefix:
        return ""
    if line.startswith(prefix + " "):
        return line[len(prefix) + 1 :]
    return None


class _LegacyText(Exception):
    pass


def parse_text(text: str) -> dict[str, Any]:
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    first = lines[0] if lines else ""
    if not (first.startswith("# GOSSIP [ID: ") and first.endswith("]")):
        _tfail(1, "expected '# GOSSIP [ID: ...]'")
    gid = first[len("# GOSSIP [ID: ") : -1]
    if len(lines) > 3 and lines[3] == LEGACY_TITLE:
        raise _LegacyText()
    for idx, want in ((1, SEP), (2, TEXT_TITLE), (3, TEXT_FORMAT_LINE), (4, SEP), (5, "")):
        if idx >= len(lines) or lines[idx] != want:
            _tfail(idx + 1, f"expected '{want}'" if want else "expected an empty line")
    meta: dict[str, Any] = {}
    p = 6
    for key, label, required in (
        ("topic", "**Topic:**", True),
        ("source_ai", "**Source AI:**", True),
        ("created", "**Created:**", True),
        ("created_by", "**Created by:**", False),
        ("user_id", "**User ID:**", False),
    ):
        value = _field_after(lines[p], label) if p < len(lines) else None
        if value is None:
            if required:
                _tfail(p + 1, f"expected '{label} ...'")
            continue
        meta[key] = value
        p += 1
    if p >= len(lines) or lines[p] != "":
        _tfail(p + 1, "expected an empty line")
    p += 1
    sections: dict[str, list[str]] = {}
    section_line: dict[str, int] = {}
    last_rank = -1
    while True:
        if p >= len(lines) or lines[p] != SEP:
            _tfail(p + 1, "expected a line of 63 '\u2550' characters")
        if p == len(lines) - 1:
            break
        header = lines[p + 1]
        if header not in SECTION_ORDER:
            _tfail(p + 2, f"unknown section '{show(header)}'")
        rank = SECTION_ORDER.index(header)
        if rank <= last_rank:
            _tfail(p + 2, f"section '{header}' is out of order or repeated")
        last_rank = rank
        if p + 2 >= len(lines) or lines[p + 2] != "":
            _tfail(p + 3, "expected an empty line")
        q = p + 3
        while q < len(lines) and lines[q] != SEP:
            q += 1
        if q >= len(lines):
            _tfail(p + 2, f"section '{header}' does not end with a line of 63 '\u2550' characters")
        if q < p + 4 or lines[q - 1] != "":
            _tfail(q, "expected an empty line before the next section")
        sections[header] = lines[p + 3 : q - 1]
        section_line[header] = p + 4
        p = q

    if H_CONTEXT not in sections:
        raise GossipError("the text has no '## CONVERSATION CONTEXT' section", Kind.INVALID)

    def unblock(content: list[str]) -> str:
        return "\n".join(line[1:] if line.startswith("\\") else line for line in content)

    def unbullet(header: str) -> list[str]:
        items: list[str] = []
        start = section_line.get(header, 0)
        for k, line in enumerate(sections.get(header, [])):
            if line.startswith("\u2022 "):
                items.append(line[2:])
            elif line.startswith("  ") and items:
                items[-1] += "\n" + line[2:]
            else:
                _tfail(start + k, "expected a list item starting with '\u2022 ' or a continuation line starting with two spaces")
        return items

    key_points = unbullet(H_KEY_POINTS)
    open_questions = unbullet(H_QUESTIONS)
    files: list[dict[str, Any]] = []
    if H_DATA in sections:
        content = sections[H_DATA]
        start = section_line[H_DATA]
        if not content or content[0] != DATA_NOTE:
            _tfail(start, "expected the attachment data note")
        k = 1
        while k < len(content):
            if content[k] != "":
                _tfail(start + k, "expected an empty line")
            k += 1
            entry: dict[str, Any] = {}
            for key in ("name", "type", "size"):
                value = _field_after(content[k], key + ":") if k < len(content) else None
                if value is None:
                    _tfail(start + k, f"expected '{key}: ...'")
                entry[key] = value
                k += 1
            if k >= len(content) or content[k] != "data:":
                _tfail(start + k, "expected 'data:'")
            k += 1
            chunks = []
            while k < len(content) and content[k] != "":
                chunks.append(content[k])
                k += 1
            size = entry["size"]
            files.append(
                {
                    "name": entry["name"],
                    "type": entry["type"],
                    "size": int(size) if _SIZE_RE.fullmatch(size) else size,
                    "encoding": "base64",
                    "data": "".join(chunks),
                }
            )
    elif H_FILES in sections:
        raise GossipError(
            "the text lists attachments but has no '## ATTACHMENT DATA' section, so they cannot be restored"
            " (load the .gossip JSON file instead)",
            Kind.INVALID,
        )
    raw: dict[str, Any] = {
        "version": FORMAT_VERSION,
        "gossip_id": gid,
        "created": meta.pop("created"),
        "metadata": meta,
        "context": {"summary": unblock(sections[H_CONTEXT]), "key_points": key_points, "open_questions": open_questions},
        "files": files,
        "continuation": unblock(sections.get(H_CONTINUE, [])),
    }
    return validate_record(raw)


def _legacy_section(text: str, heading: str) -> str:
    pattern = re.compile(rf"^##[^\n]*{re.escape(heading)}[^\n]*\n(.*?)(?=^##|\Z)", re.IGNORECASE | re.MULTILINE | re.DOTALL)
    match = pattern.search(text)
    if not match:
        return ""
    body = re.sub(r"^[\u2550=\-]{3,}\s*$", "", match.group(1), flags=re.MULTILINE)
    return body.strip()


def _legacy_bullets(section: str) -> list[str]:
    items = []
    for line in section.splitlines():
        stripped = line.strip()
        if stripped.startswith(("\u2022", "-", "*")):
            items.append(re.sub(r"^[\u2022\-\*]\s*", "", stripped))
    return items


def parse_legacy_text(text: str) -> dict[str, Any]:
    """Best-effort reader for the Gossip 1.0 text layout (Python edition only). The 1.0 layout
    could not hold attachments or every summary safely, so convert these files once to JSON."""
    id_match = re.search(r"#\s*GOSSIP\s*\[ID:\s*(.+?)\]", text, re.IGNORECASE)
    topic = re.search(r"\*\*Topic:\*\*[ \t]*(.+)", text)
    source = re.search(r"\*\*Source AI:\*\*[ \t]*(.+)", text)
    created = re.search(r"\*\*Created:\*\*[ \t]*(.+)", text)
    created_value = created.group(1).strip() if created else ""
    for fmt in ("%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%d %H:%M:%S"):
        try:
            created_value = datetime.strptime(created_value, fmt).replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
            break
        except ValueError:
            continue
    continuation = _legacy_section(text, "CONTINUE FROM HERE")
    if "## INSTRUCTIONS" in continuation:
        continuation = continuation.split("## INSTRUCTIONS", 1)[0].strip()
    raw = {
        "version": "1.0",
        "gossip_id": id_match.group(1).strip() if id_match else "",
        "created": created_value,
        "metadata": {"topic": topic.group(1).strip() if topic else "", "source_ai": source.group(1).strip() if source else "unknown"},
        "context": {
            "summary": _legacy_section(text, "CONVERSATION CONTEXT"),
            "key_points": _legacy_bullets(_legacy_section(text, "KEY POINTS")),
            "open_questions": _legacy_bullets(_legacy_section(text, "OPEN QUESTIONS")),
        },
        "files": [],
        "continuation": continuation,
    }
    return validate_record(raw)


def parse_bytes(data: bytes, allow_legacy: bool = True) -> dict[str, Any]:
    """Parse a whole file (JSON or the text layout) into a validated record."""
    if len(data) > MAX_FILE_BYTES:
        raise GossipError("the file is larger than 64 MiB", Kind.INVALID)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise GossipError("the file is not valid UTF-8 text", Kind.INVALID) from None
    if text.startswith("\ufeff"):
        text = text[1:]
    stripped = text.lstrip(" \t\r\n")
    if stripped.startswith(("{", "[")):
        return parse_json_text(text)
    if text.startswith("# GOSSIP [ID:"):
        try:
            return parse_text(text)
        except _LegacyText:
            if allow_legacy:
                return parse_legacy_text(text)
            raise GossipError("line 4: this is a Gossip 1.0 text file; convert it with the Python edition", Kind.INVALID) from None
    if not stripped:
        raise GossipError("the file is empty", Kind.INVALID)
    raise GossipError("not a Gossip file (expected Gossip JSON or the Gossip text layout)", Kind.INVALID)


# ── JSON rendering ───────────────────────────────────────────────────────────────────────────


def render_json(rec: dict[str, Any]) -> str:
    meta = {k: rec["metadata"][k] for k in META_KEYS if k in rec["metadata"]}
    ordered = {
        "version": FORMAT_VERSION,
        "gossip_id": rec["gossip_id"],
        "created": rec["created"],
        "metadata": meta,
        "context": {
            "summary": rec["context"]["summary"],
            "key_points": list(rec["context"]["key_points"]),
            "open_questions": list(rec["context"]["open_questions"]),
        },
        "files": [{k: f[k] for k in FILE_KEYS} for f in rec["files"]],
        "continuation": rec["continuation"],
    }
    return json.dumps(ordered, indent=2, ensure_ascii=False) + "\n"


def resume_prompt(rec: dict[str, Any], target_ai: str = "universal") -> str:
    if target_ai not in TARGET_NOTES:
        raise GossipError(f"unknown target AI '{show(target_ai)}' (choose from {', '.join(TARGETS)})", Kind.USAGE)
    note = TARGET_NOTES[target_ai]
    text = render_text(rec, include_data=False)
    return text + ("\n" + note + "\n" if note else "")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def new_id() -> str:
    return "gossip_" + secrets.token_hex(6)


def _ascii_lower(text: str) -> str:
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in text)


def mime_type(name: str) -> str:
    dot = name.rfind(".")
    return MIME_TYPES.get(_ascii_lower(name[dot:]) if dot > 0 else "", "application/octet-stream")


def extract_destination(name: str, out_dir: str) -> str:
    """out_dir/name, written the same way by every edition (no path normalization)."""
    if out_dir == ".":
        return name
    return out_dir + name if out_dir.endswith("/") else out_dir + "/" + name


# ── the Gossip class ─────────────────────────────────────────────────────────────────────────


class Gossip:
    """One portable conversation record."""

    VERSION = FORMAT_VERSION

    def __init__(
        self,
        topic: str,
        summary: str,
        source_ai: str = "unknown",
        key_points: list[str] | None = None,
        open_questions: list[str] | None = None,
        continuation: str | None = None,
        gossip_id: str | None = None,
        created: str | None = None,
        created_by: str | None = CREATED_BY,
        user_id: str | None = None,
    ) -> None:
        self.version = FORMAT_VERSION
        self.gossip_id = gossip_id or new_id()
        self.created = created or now_iso()
        self.metadata: dict[str, str] = {"topic": topic, "source_ai": source_ai}
        if created_by is not None:
            self.metadata["created_by"] = created_by
        if user_id is not None:
            self.metadata["user_id"] = user_id
        self.context: dict[str, Any] = {
            "summary": summary,
            "key_points": list(key_points or []),
            "open_questions": list(open_questions or []),
        }
        self.files: list[dict[str, Any]] = []
        self.continuation = continuation or ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "gossip_id": self.gossip_id,
            "created": self.created,
            "metadata": dict(self.metadata),
            "context": {
                "summary": self.context["summary"],
                "key_points": list(self.context["key_points"]),
                "open_questions": list(self.context["open_questions"]),
            },
            "files": [dict(f) for f in self.files],
            "continuation": self.continuation,
        }

    def record(self) -> dict[str, Any]:
        """The validated record (raises GossipError if something is wrong)."""
        return validate_record(self.to_dict())

    def validate(self) -> None:
        self.record()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Gossip":
        rec = validate_record(data)
        g = cls.__new__(cls)
        g.version = rec["version"]
        g.gossip_id = rec["gossip_id"]
        g.created = rec["created"]
        g.metadata = dict(rec["metadata"])
        g.context = rec["context"]
        g.files = rec["files"]
        g.continuation = rec["continuation"]
        return g

    def add_file(self, filepath: str | os.PathLike[str], name: str | None = None) -> None:
        """Attach a file (stored as base64). Raises GossipError(kind=ATTACH) on any problem."""
        path = Path(filepath)
        shown = str(filepath)
        if not path.exists():
            raise GossipError(f"could not attach '{shown}': file not found", Kind.ATTACH)
        if path.is_dir():
            raise GossipError(f"could not attach '{shown}': it is a directory", Kind.ATTACH)
        if path.stat().st_size > MAX_ATTACHMENT_BYTES:
            raise GossipError(f"could not attach '{shown}': it is larger than 32 MiB", Kind.ATTACH)
        try:
            data = path.read_bytes()
        except OSError:
            raise GossipError(f"could not attach '{shown}': it could not be read", Kind.ATTACH) from None
        fname = name if name is not None else path.name
        self.files.append(
            {
                "name": fname,
                "type": mime_type(fname),
                "size": len(data),
                "encoding": "base64",
                "data": base64.b64encode(data).decode("ascii"),
            }
        )
        try:
            self.record()
        except GossipError as exc:
            self.files.pop()
            raise GossipError(f"could not attach '{shown}': {exc.message}", Kind.ATTACH) from None

    def extract_file(
        self,
        filename: str,
        output_path: str | os.PathLike[str] | None = None,
        out_dir: str | os.PathLike[str] = ".",
        force: bool = False,
    ) -> str:
        """Write one attachment to disk. The default path is out_dir/<name>; attachment names can
        never contain path separators (validation rejects them), existing files are kept unless
        force=True, and symbolic links and hard links are never written through."""
        rec = self.record()
        entry = next((f for f in rec["files"] if f["name"] == filename), None)
        if entry is None:
            raise GossipError(f"no attachment named '{show(filename)}'", Kind.EXTRACT)
        dest = os.fspath(output_path) if output_path is not None else extract_destination(entry["name"], os.fspath(out_dir))
        code = DECIDER.extract([int(os.path.lexists(dest)), int(os.path.islink(dest)), int(bool(force))])
        if code == 2:
            raise GossipError(f"{dest}: is a symbolic link; refusing to write through it", Kind.EXTRACT)
        if code == 1:
            raise GossipError(f"{dest}: already exists (use --force to replace it)", Kind.EXTRACT)
        if os.path.isdir(dest):
            raise GossipError(f"{dest}: is a directory", Kind.EXTRACT)
        payload = base64.b64decode(entry["data"], validate=True)
        flags = os.O_WRONLY | os.O_CREAT | (0 if force else os.O_EXCL) | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(dest, flags, 0o644)
            with os.fdopen(fd, "wb") as fh:
                if force:
                    prepare_overwrite(fh.fileno(), dest, Kind.EXTRACT)
                fh.write(payload)
        except OSError:
            raise GossipError(f"{dest}: could not write the attachment", Kind.EXTRACT) from None
        return dest

    def to_json(self, pretty: bool = True) -> str:
        """Canonical JSON (the same bytes in every edition). 'pretty' is kept for 1.0 callers."""
        text = render_json(self.record())
        if not pretty:
            return json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":"))
        return text

    def to_text(self, include_data: bool = True) -> str:
        return render_text(self.record(), include_data=include_data)

    def to_human_readable(self) -> str:
        """The text layout without the attachment data, ready to paste into a chat."""
        return render_text(self.record(), include_data=False)

    def generate_resume_prompt(self, target_ai: str = "universal") -> str:
        return resume_prompt(self.record(), target_ai)

    def save(self, filepath: str | os.PathLike[str], format: str | None = None, force: bool = True) -> str:
        """Write the record. 'format' is "json" or "txt"; by default a path ending in .txt gets
        the text layout and anything else JSON. The path is used exactly as given."""
        path = os.fspath(filepath)
        fmt = format or ("txt" if _ascii_lower(path).endswith(".txt") else "json")
        if fmt == "json":
            content = self.to_json()
        elif fmt == "txt":
            content = self.to_text()
        else:
            raise GossipError(f"unsupported format '{show(fmt)}' (use json or txt)", Kind.USAGE)
        write_output(path, content, force)
        return path

    @classmethod
    def loads(cls, data: bytes | str) -> "Gossip":
        raw = data.encode("utf-8") if isinstance(data, str) else data
        return cls.from_dict(parse_bytes(raw))

    @classmethod
    def load(cls, filepath: str | os.PathLike[str]) -> "Gossip":
        data = read_input(filepath)
        try:
            return cls.loads(data)
        except GossipError as exc:
            raise GossipError(f"{filepath}: {exc.message}", exc.kind) from None

    def get_stats(self) -> dict[str, Any]:
        return stats(self.record())


def stats(rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "gossip_id": rec["gossip_id"],
        "topic": rec["metadata"]["topic"],
        "source_ai": rec["metadata"]["source_ai"],
        "created": rec["created"],
        "format_version": rec["version"],
        "key_points": len(rec["context"]["key_points"]),
        "open_questions": len(rec["context"]["open_questions"]),
        "attachments": len(rec["files"]),
        "attachment_bytes": sum(f["size"] for f in rec["files"]),
        "json_bytes": len(render_json(rec).encode("utf-8")),
        "text_bytes": len(render_text(rec).encode("utf-8")),
    }


def read_input(filepath: str | os.PathLike[str]) -> bytes:
    shown = str(filepath)
    path = Path(filepath)
    if not path.exists():
        raise GossipError(f"{shown}: file not found", Kind.READ)
    if path.is_dir():
        raise GossipError(f"{shown}: is a directory", Kind.READ)
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise GossipError(f"{shown}: the file is larger than 64 MiB", Kind.INVALID)
        return path.read_bytes()
    except PermissionError:
        raise GossipError(f"{shown}: permission denied", Kind.READ) from None
    except OSError:
        raise GossipError(f"{shown}: could not read the file", Kind.READ) from None


def prepare_overwrite(fd: int, path: str, kind: Kind) -> None:
    # Check the opened file before truncating it, so other names for the same file stay unchanged.
    info = os.fstat(fd)
    if stat.S_ISREG(info.st_mode):
        if info.st_nlink > 1:
            raise GossipError(f"{path}: has multiple hard links; refusing to write through it", kind)
        os.ftruncate(fd, 0)


def write_output(path: str, content: str, force: bool) -> None:
    if os.path.islink(path):
        raise GossipError(f"{path}: is a symbolic link; refusing to write through it", Kind.WRITE)
    if os.path.isdir(path):
        raise GossipError(f"{path}: is a directory", Kind.WRITE)
    if not force and os.path.lexists(path):
        raise GossipError(f"{path}: already exists (use --force to replace it)", Kind.WRITE)
    # Open without following a symbolic link, so a link swapped in after the check is refused too.
    flags = os.O_WRONLY | os.O_CREAT | (0 if force else os.O_EXCL) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags, 0o666)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            if force:
                prepare_overwrite(fh.fileno(), path, Kind.WRITE)
            fh.write(content)
    except OSError:
        raise GossipError(f"{path}: could not write the file", Kind.WRITE) from None


# ── command line ─────────────────────────────────────────────────────────────────────────────


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        print(f"gossip: error: {message}", file=sys.stderr)
        raise SystemExit(DECIDER.exit_code(Kind.USAGE))


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="gossip",
        allow_abbrev=False,
        description="Gossip: save a summary of an AI conversation as a file you can carry to another AI.",
        epilog="Exit codes: 0 ok, 2 usage, 3 could not read or write a file, 4 not a valid Gossip file, "
        "5 an attachment could not be added, 6 an attachment could not be extracted.",
    )
    parser.add_argument("--version", action="version", version=f"gossip {__version__}")
    sub = parser.add_subparsers(dest="command")

    c = sub.add_parser("create", allow_abbrev=False, help="create a Gossip file")
    c.add_argument("--topic", required=True)
    s = c.add_mutually_exclusive_group(required=True)
    s.add_argument("--summary", help="the conversation summary")
    s.add_argument("--summary-file", help="read the summary from a UTF-8 text file")
    c.add_argument("--source-ai", default="unknown")
    c.add_argument("--key-point", action="append", default=[], help="one key point (repeatable)")
    c.add_argument("--question", action="append", default=[], help="one open question (repeatable)")
    c.add_argument("--keypoints", help="key points separated by commas (1.0 style)")
    c.add_argument("--questions", help="open questions separated by commas (1.0 style)")
    c.add_argument("--continuation", help="what to do next when the conversation resumes")
    c.add_argument("--files", nargs="+", default=[], help="files to attach")
    c.add_argument("--id", help="use this gossip_id instead of a random one")
    c.add_argument("--created", help="use this ISO 8601 time instead of now")
    c.add_argument("--output", required=True)
    c.add_argument("--format", choices=["json", "txt"], help="default: txt for a .txt path, otherwise json")
    c.add_argument("--force", action="store_true", help="replace the output file if it exists")

    r = sub.add_parser("resume", allow_abbrev=False, help="print a prompt to paste into another AI")
    r.add_argument("gossip")
    r.add_argument("--target", choices=TARGETS, default="universal")
    r.add_argument("--output")
    r.add_argument("--force", action="store_true")

    i = sub.add_parser("info", allow_abbrev=False, help="show what a Gossip file holds")
    i.add_argument("gossip")

    v = sub.add_parser("validate", allow_abbrev=False, help="check Gossip files")
    v.add_argument("gossip", nargs="+")

    cv = sub.add_parser("convert", allow_abbrev=False, help="convert between JSON and the text layout")
    cv.add_argument("gossip")
    cv.add_argument("--to", choices=["json", "txt"], required=True)
    cv.add_argument("--output", help="write here instead of standard output")
    cv.add_argument("--force", action="store_true")

    e = sub.add_parser("extract", allow_abbrev=False, help="write an attachment to disk")
    e.add_argument("gossip")
    e.add_argument("filename")
    e.add_argument("--output", help="exact output path (default: OUT_DIR/FILENAME)")
    e.add_argument("--out-dir", default=".")
    e.add_argument("--force", action="store_true", help="replace an existing file (never a symbolic link)")
    return parser


def _emit(text: str, output: str | None, force: bool) -> None:
    if output:
        write_output(output, text, force)
        print(f"wrote {output} ({len(text.encode('utf-8'))} bytes)")
    else:
        sys.stdout.write(text)
        sys.stdout.flush()


def run(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    if args.command is None:
        build_parser().print_help(sys.stderr)
        return DECIDER.exit_code(Kind.USAGE)
    if args.command == "create":
        if args.summary_file:
            try:
                summary = read_input(args.summary_file).decode("utf-8")
            except UnicodeDecodeError:
                raise GossipError(f"{args.summary_file}: is not valid UTF-8 text", Kind.READ) from None
        else:
            summary = args.summary
        summary = summary.replace("\r\n", "\n")
        key_points = list(args.key_point)
        if args.keypoints:
            key_points += [k.strip() for k in args.keypoints.split(",") if k.strip()]
        questions = list(args.question)
        if args.questions:
            questions += [q.strip() for q in args.questions.split(",") if q.strip()]
        g = Gossip(
            topic=args.topic,
            summary=summary,
            source_ai=args.source_ai,
            key_points=key_points,
            open_questions=questions,
            continuation=args.continuation,
            gossip_id=args.id,
            created=args.created,
        )
        g.record()
        for f in args.files:
            g.add_file(f)
        g.save(args.output, format=args.format, force=args.force)
        print(f"wrote {args.output} ({os.path.getsize(args.output)} bytes)")
        return 0
    if args.command == "validate":
        worst = 0
        for path in args.gossip:
            try:
                Gossip.load(path)
                print(f"ok: {path}")
            except GossipError as exc:
                print(f"gossip: error: {exc.message}", file=sys.stderr)
                worst = max(worst, DECIDER.exit_code(exc.kind))
        return worst
    g = Gossip.load(args.gossip)
    if args.command == "resume":
        _emit(g.generate_resume_prompt(args.target), args.output, args.force)
    elif args.command == "info":
        for key, value in g.get_stats().items():
            print(f"{key}: {value}")
    elif args.command == "convert":
        _emit(g.to_json() if args.to == "json" else g.to_text(), args.output, args.force)
    elif args.command == "extract":
        dest = g.extract_file(args.filename, args.output, args.out_dir, args.force)
        size = next(f["size"] for f in g.files if f["name"] == args.filename)
        print(f"wrote {dest} ({size} bytes)")
    return 0


def configure_output() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    configure_output()
    try:
        return run(sys.argv[1:] if argv is None else argv)
    except GossipError as exc:
        print(f"gossip: error: {exc.message}", file=sys.stderr)
        return DECIDER.exit_code(exc.kind)


if __name__ == "__main__":
    sys.exit(main())
