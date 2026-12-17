# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""Test inputs shared by the Python tests and scripts/parity.py.

good_records(): hand-picked edge cases plus seeded random records (valid by construction).
odd_inputs():   files that load after normalization (BOM, CRLF, paired surrogate escapes, 3.0 sizes, ...).
bad_inputs():   files every edition must reject with the same message.
"""

from __future__ import annotations

import base64
import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import gossip as G  # noqa: E402

SEP = G.SEP
TRICKY_LINES = [
    "## KEY POINTS & DECISIONS",
    "## INSTRUCTIONS FOR AI SYSTEMS:",
    "# GOSSIP [ID: fake]",
    SEP,
    "\u2550\u2550\u2550 short rule",
    "\\",
    "\\\\double",
    "\\## already escaped",
    "\u2022 looks like a bullet",
    "  two leading spaces",
    "**Topic:** not the topic",
    "name: fake.bin",
    "data:",
    "",
    "\ttab start",
    "trailing space ",
    "emoji \U0001F600 and CJK \u6f22\u5b57",
    "rtl \u05e9\u05dc\u05d5\u05dd",
    "combining e\u0301",
    "line separator \u2028 inside",
    "NEL \u0085 inside",
    "<img src=x onerror=alert(1)>",
    "\"quotes\" and 'single'",
]
SINGLE = [
    "Plain topic",
    "Topic with \u00e9mojis \U0001F680",
    "<script>alert(1)</script>",
    "**Source AI:** spoof",
    "  leading spaces",
    "trailing spaces  ",
    "]",
    "\u2550\u2550\u2550",
    "#hash",
    "\\backslash",
]
NAMES = ["notes.txt", "photo.PNG", ".hidden", "a..b", "spaced name.pdf", "\u6587\u4ef6.md", "x", "data.bin", "UPPER.JSON", "e\u0301.csv"]


def rec(
    gid: str,
    topic: str = "Topic",
    summary: str = "Summary.",
    source: str = "claude",
    created: str = "2026-12-17T04:23:42.317Z",
    created_by: str | None = "Gossip v1.1",
    user_id: str | None = None,
    key_points: list[str] | None = None,
    questions: list[str] | None = None,
    files: list[tuple[str, bytes]] | None = None,
    continuation: str = "",
) -> dict[str, Any]:
    meta: dict[str, Any] = {"topic": topic, "source_ai": source}
    if created_by is not None:
        meta["created_by"] = created_by
    if user_id is not None:
        meta["user_id"] = user_id
    return {
        "version": "1.1",
        "gossip_id": gid,
        "created": created,
        "metadata": meta,
        "context": {"summary": summary, "key_points": key_points or [], "open_questions": questions or []},
        "files": [
            {"name": n, "type": G.mime_type(n), "size": len(b), "encoding": "base64", "data": base64.b64encode(b).decode()}
            for n, b in (files or [])
        ],
        "continuation": continuation,
    }


def fixed_records() -> list[dict[str, Any]]:
    out = [
        rec("plain", key_points=["One", "Two"], questions=["Why?"], continuation="Go on."),
        rec("minimal", created_by=None),
        rec("tricky_summary", summary="\n".join(TRICKY_LINES)),
        rec("tricky_continuation", continuation="\n".join(TRICKY_LINES)),
        rec("multiline_items", key_points=["first\nsecond", "\u2022 bullet\n  indented\n", "a, b, c"], questions=["q\n\nwith blank"]),
        rec("blank_edges", summary="\n\nstarts and ends blank\n\n", continuation="\n"),
        rec("unicode_meta", topic=SINGLE[1], source="other", user_id="user@example.com"),
        rec("html_everywhere", topic=SINGLE[2], summary="<b>bold</b>", key_points=["<img src=x onerror=alert(1)>"]),
        rec("offset_time", created="2026-12-17T10:23:42.123456789+05:30"),
        rec("no_fraction", created="2026-12-17T04:23:42Z"),
        rec("attachments", files=[("notes.txt", b"hello\n"), ("empty.bin", b""), ("all.bin", bytes(range(256)))]),
        rec("attachment_names", files=[(n, n.encode("utf-8")) for n in NAMES]),
        rec("long_attachment", files=[("long.bin", bytes((i * 7) % 256 for i in range(1000)))]),
        rec("legacy_style.id:1-2", source="grok", key_points=["- dash kept"]),
        rec("tabs", summary="col1\tcol2\n\tindented", key_points=["\tx"]),
    ]
    return out


def _rand_text(rng: random.Random, multiline: bool) -> str:
    pieces = TRICKY_LINES if multiline else SINGLE
    parts = []
    for _ in range(rng.randint(1, 6)):
        r = rng.random()
        if r < 0.4:
            parts.append(rng.choice(pieces))
        elif r < 0.7:
            parts.append("".join(rng.choice("abc XYZ.,;:!?-_/\\#\u2550\u2022*") for _ in range(rng.randint(0, 12))))
        else:
            parts.append("".join(chr(rng.choice([rng.randint(0x20, 0x7E), rng.randint(0xA0, 0x2FF), rng.randint(0x4E00, 0x4E50), rng.randint(0x1F300, 0x1F320)])) for _ in range(rng.randint(1, 8))))
    text = ("\n" if multiline else " ").join(parts)
    if not multiline:
        text = "".join(c for c in text if c not in "\n\t")
    if not text:
        text = "x"
    return text


def random_record(rng: random.Random, i: int) -> dict[str, Any]:
    files = []
    used: set[str] = set()
    for _ in range(rng.randint(0, 3)):
        name = rng.choice(NAMES) if rng.random() < 0.7 else _rand_text(rng, False).replace("/", "_").replace("\\", "_")[:60]
        if name in used or name in (".", ".."):
            continue
        used.add(name)
        files.append((name, bytes(rng.randint(0, 255) for _ in range(rng.randint(0, 200)))))
    return rec(
        f"rand_{i:03d}",
        topic=_rand_text(rng, False),
        summary=_rand_text(rng, True),
        source=rng.choice(["claude", "chatgpt", "gemini", "grok", "other", _rand_text(rng, False)]),
        created=rng.choice(["2026-12-17T04:23:42.317Z", "2025-01-02T03:04:05Z", "2026-06-30T23:59:59.5-04:00"]),
        created_by=rng.choice(["Gossip v1.1", None, "my tool"]),
        user_id=rng.choice([None, "u1"]),
        key_points=[_rand_text(rng, True) for _ in range(rng.randint(0, 4))],
        questions=[_rand_text(rng, True) for _ in range(rng.randint(0, 3))],
        files=files,
        continuation=rng.choice(["", _rand_text(rng, True)]),
    )


def good_records(n_random: int = 30, seed: int = 1217) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    return fixed_records() + [random_record(rng, i) for i in range(n_random)]


def _j(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


def odd_inputs() -> list[tuple[str, bytes]]:
    base = rec("odd")
    v10 = dict(base, version="1.0")
    text = G.render_text(G.validate_record(rec("odd_text", files=[("a.txt", b"abc")])))
    sized = rec("odd_size", files=[("a.txt", b"abc")])
    float_size = _j(sized).replace(b'"size": 3', b'"size": 3.0')
    neg_zero = _j(rec("odd_zero", files=[("e", b"")])).replace(b'"size": 0', b'"size": -0')
    return [
        ("bom_json", b"\xef\xbb\xbf" + _j(base)),
        ("leading_whitespace", b" \r\n\t" + _j(base)),
        ("version_1_0", _j(v10)),
        ("duplicate_keys", _j(base)[:-1] + b', "continuation": "last wins"}'),
        ("paired_surrogate_escape", _j(base).replace(b'"Summary."', b'"smile \\ud83d\\ude00"')),
        ("float_size", float_size),
        ("negative_zero_size", neg_zero),
        ("crlf_text", text.replace("\n", "\r\n").encode("utf-8")),
        ("bom_text", b"\xef\xbb\xbf" + text.encode("utf-8")),
        ("text_no_final_newline", text.rstrip("\n").encode("utf-8")),
        ("text_type_no_space", text.replace("type: text/plain", "type: text/plain").replace("\ntype: text/plain\n", "\ntype: text/plain\n").encode("utf-8")),
        ("unescaped_hash_line", text.replace("Summary.", "# not escaped").encode("utf-8")),
        ("missing_optional_lists", _j({k: v for k, v in base.items() if k not in ("files", "continuation")})),
        ("escaped_slash", _j(base).replace(b'"Summary."', b'"a\\/b"')),
    ]


def bad_inputs() -> list[tuple[str, bytes]]:
    base = rec("bad")
    att = rec("bad_att", files=[("a.txt", b"abc")])

    def mut(obj: dict[str, Any], path: list[Any], value: Any, delete: bool = False) -> bytes:
        o = json.loads(json.dumps(obj))
        cur = o
        for p in path[:-1]:
            cur = cur[p]
        if delete:
            del cur[path[-1]]
        else:
            cur[path[-1]] = value
        return _j(o)

    text = G.render_text(G.validate_record(rec("bad_text", key_points=["a"], files=[("a.txt", b"abc")])))
    out = [
        ("empty", b""),
        ("whitespace", b"  \n "),
        ("not_utf8", b"\xff\xfe{}"),
        ("not_gossip", b"hello world"),
        ("not_json", b"{nope"),
        ("trailing_comma", b'{"version": "1.1",}'),
        ("json_array", b"[1, 2]"),
        ("nan", b'{"version": NaN}'),
        ("huge_number", b'{"version": 1e999}'),
        ("huge_int", b'{"version": 1' + b"0" * 400 + b"}"),
        ("deep_nesting", b'{"x": ' + b"[" * 200 + b"]" * 200 + b"}"),
        ("depth_127_ok_then_unknown", b'{"x": ' + b"[" * 126 + b"]" * 126 + b"}"),
        ("depth_128", b'{"x": ' + b"[" * 127 + b"]" * 127 + b"}"),
        ("unknown_top", mut(base, ["zzz"], 1)),
        ("unknown_sorted", mut(json.loads(mut(base, ["b_extra"], 1)), ["a_extra"], 1)),
        ("unknown_control_key", mut(base, ["x\u0001y"], 1)),
        ("missing_version", mut(base, ["version"], None, True)),
        ("bad_version", mut(base, ["version"], "2.0")),
        ("version_number", mut(base, ["version"], 1.1)),
        ("missing_id", mut(base, ["gossip_id"], None, True)),
        ("id_number", mut(base, ["gossip_id"], 5)),
        ("id_space", mut(base, ["gossip_id"], "a b")),
        ("id_bracket", mut(base, ["gossip_id"], "a]b")),
        ("id_too_long", mut(base, ["gossip_id"], "a" * 129)),
        ("id_unicode_digit", mut(base, ["gossip_id"], "\u0661")),
        ("missing_created", mut(base, ["created"], None, True)),
        ("created_naive", mut(base, ["created"], "2026-12-17T04:23:42")),
        ("created_locale", mut(base, ["created"], "12/16/2026, 10:24:23 PM")),
        ("created_month_13", mut(base, ["created"], "2026-13-17T04:23:42Z")),
        ("created_unicode_digits", mut(base, ["created"], "\u0662026-12-17T04:23:42Z")),
        ("created_number", mut(base, ["created"], 0)),
        ("missing_metadata", mut(base, ["metadata"], None, True)),
        ("metadata_list", mut(base, ["metadata"], [])),
        ("metadata_unknown", mut(base, ["metadata", "color"], "red")),
        ("missing_topic", mut(base, ["metadata", "topic"], None, True)),
        ("topic_null", mut(base, ["metadata", "topic"], None)),
        ("topic_empty", mut(base, ["metadata", "topic"], "")),
        ("topic_newline", mut(base, ["metadata", "topic"], "a\nb")),
        ("topic_tab", mut(base, ["metadata", "topic"], "a\tb")),
        ("topic_del", mut(base, ["metadata", "topic"], "a\u007fb")),
        ("missing_source", mut(base, ["metadata", "source_ai"], None, True)),
        ("created_by_empty", mut(base, ["metadata", "created_by"], "")),
        ("user_id_number", mut(base, ["metadata", "user_id"], 7)),
        ("missing_context", mut(base, ["context"], None, True)),
        ("context_string", mut(base, ["context"], "x")),
        ("context_unknown", mut(base, ["context", "notes"], [])),
        ("missing_summary", mut(base, ["context", "summary"], None, True)),
        ("summary_empty", mut(base, ["context", "summary"], "")),
        ("summary_cr", mut(base, ["context", "summary"], "a\r\nb")),
        ("summary_nul", mut(base, ["context", "summary"], "a\u0000b")),
        ("key_points_string", mut(base, ["context", "key_points"], "abc")),
        ("key_point_number", mut(base, ["context", "key_points"], ["ok", 3])),
        ("key_point_empty", mut(base, ["context", "key_points"], [""])),
        ("question_control", mut(base, ["context", "open_questions"], ["a\u001bb"])),
        ("files_object", mut(base, ["files"], {})),
        ("file_string", mut(base, ["files"], ["a.txt"])),
        ("file_list", mut(base, ["files"], [[]])),
        ("file_missing_data", mut(att, ["files", 0, "data"], None, True)),
        ("file_unknown_key", mut(att, ["files", 0, "path"], "/etc/passwd")),
        ("file_name_number", mut(att, ["files", 0, "name"], 1)),
        ("file_name_empty", mut(att, ["files", 0, "name"], "")),
        ("file_name_too_long", mut(att, ["files", 0, "name"], "\u00e9" * 128)),
        ("file_name_traversal", mut(att, ["files", 0, "name"], "../../evil.txt")),
        ("file_name_absolute", mut(att, ["files", 0, "name"], "/etc/passwd")),
        ("file_name_backslash", mut(att, ["files", 0, "name"], "..\\evil")),
        ("file_name_dotdot", mut(att, ["files", 0, "name"], "..")),
        ("file_name_dot", mut(att, ["files", 0, "name"], ".")),
        ("file_name_newline", mut(att, ["files", 0, "name"], "a\nb")),
        ("file_type_number", mut(att, ["files", 0, "type"], 1)),
        ("file_type_newline", mut(att, ["files", 0, "type"], "text/plain\nx")),
        ("file_size_negative", mut(att, ["files", 0, "size"], -1)),
        ("file_size_string", mut(att, ["files", 0, "size"], "3")),
        ("file_size_bool", mut(att, ["files", 0, "size"], True)),
        ("file_size_fraction", mut(att, ["files", 0, "size"], 2.5)),
        ("file_size_too_big", mut(att, ["files", 0, "size"], 9007199254740992)),
        ("file_encoding", mut(att, ["files", 0, "encoding"], "hex")),
        ("file_data_bad_char", mut(att, ["files", 0, "data"], "YW*j")),
        ("file_data_no_padding", mut(att, ["files", 0, "data"], "YWJ")),
        ("file_data_bits", mut(att, ["files", 0, "data"], "YR==")),
        ("file_data_whitespace", mut(att, ["files", 0, "data"], "YW Jj")),
        ("file_size_mismatch", mut(att, ["files", 0, "size"], 4)),
        ("json_lone_surrogate", _j(base).replace(b'"Summary."', b'"bad \\ud800 here"')),
        ("json_lone_trailing_surrogate", _j(base).replace(b'"Summary."', b'"bad \\udc00 here"')),
        ("file_duplicate", _j(dict(att, files=att["files"] * 2))),
        ("continuation_number", mut(base, ["continuation"], 1)),
        ("continuation_control", mut(base, ["continuation"], "\u0007")),
        ("text_bad_first_line", text.replace("# GOSSIP [ID: ", "# GOSIP [ID: ", 1).encode()),
        ("text_bad_title", text.replace("AI Conversation Context Transfer File", "Something else", 1).encode()),
        ("text_future_format", text.replace("Format: Gossip 1.1", "Format: Gossip 2.0", 1).encode()),
        ("text_missing_topic", text.replace("**Topic:** ", "Topic: ", 1).encode()),
        ("text_bad_created", text.replace("2026-12-17T04:23:42.317Z", "yesterday", 1).encode()),
        ("text_unknown_section", text.replace("## OPEN QUESTIONS / NEXT STEPS", "## RANDOM", 1).encode()),
        ("text_out_of_order", text.replace("## KEY POINTS & DECISIONS", "## CONTINUE FROM HERE:", 1).encode()),
        ("text_bad_bullet", text.replace("\u2022 a\n", "- a\n", 1).encode()),
        ("text_no_blank_before_sep", text.replace("\u2022 a\n\n" + SEP, "\u2022 a\n" + SEP, 1).encode()),
        ("text_unterminated", text.rsplit(SEP, 1)[0].encode()),
        ("text_trailing_garbage", (text + "extra\n").encode()),
        ("text_no_data_section", text.split("\n" + SEP + "\n## ATTACHMENT DATA")[0].encode() + b"\n" + SEP.encode() + b"\n"),
        ("text_bad_data_note", text.replace(G.DATA_NOTE, "data follows", 1).encode()),
        ("text_bad_size", text.replace("size: 3", "size: 03", 1).encode()),
        ("text_size_mismatch", text.replace("size: 3", "size: 4", 1).encode()),
        ("text_missing_data_line", text.replace("\ndata:\n", "\nbytes:\n", 1).encode()),
        ("text_traversal_name", text.replace("name: a.txt", "name: ../a.txt", 1).encode()),
        ("text_missing_context", text.replace("## CONVERSATION CONTEXT", "## KEY POINTS & DECISIONS", 1).encode()),
        ("text_resume_prompt", (G.resume_prompt(G.validate_record(rec("bad_resume")), "claude")).encode()),
    ]
    return out
