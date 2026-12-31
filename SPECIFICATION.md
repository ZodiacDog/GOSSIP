# Gossip File Format, version 1.1

Status: stable · Applies to: Gossip 1.1.1 (Python, Rust, SCRAWL and browser editions)
Author: Michael L. McKnight, ML Innovations Research Lab · Contributor: Korg (AI assistant)

This document says exactly what a Gossip file is, so that any program can read and write one. The words MUST, MUST NOT and MAY are used as in RFC 2119. When this text and the reference code disagree, that is a bug; please report it.

## 1. Purpose

A Gossip file holds a human-written summary of one AI conversation (topic, summary, key points, open questions, what to do next, and optional attachments) so the conversation can be continued with another assistant. It is a handoff note, not a transcript, and not a memory store about a person (see section 9).

## 2. Two forms

A Gossip record has two interchangeable forms:

- **JSON form** (file extension `.gossip`, media type `application/json`).
- **Text form** (extension `.gossip.txt`), readable by people and AI assistants.

Both forms MUST be UTF-8. Writers MUST NOT emit a byte order mark; readers MUST ignore one at the start. Converting either form to the other and back MUST give the same record; the reference tools also give byte-identical files.

## 3. The record

| Field | Type | Required | Rules |
|---|---|---|---|
| `version` | string | yes | `"1.1"`. Readers also accept `"1.0"`. Writers always write `"1.1"`. |
| `gossip_id` | string | yes | 1 to 128 characters from `A-Z a-z 0-9 _ . : -`. Tools generate `gossip_` plus 12 lowercase hex digits. |
| `created` | string | yes | ISO 8601 date and time with seconds and a time zone: `YYYY-MM-DDThh:mm:ss`, an optional fraction of 1 to 9 digits, then `Z` or `+hh:mm`/`-hh:mm`. Kept exactly as written. Tools write UTC with milliseconds, for example `2026-12-17T04:23:42.317Z`. |
| `metadata.topic` | string | yes | one line (see "line" below) |
| `metadata.source_ai` | string | yes | one line; the assistant the conversation came from |
| `metadata.created_by` | string | no | one line; the tool that wrote the file |
| `metadata.user_id` | string | no | one line |
| `context.summary` | string | yes | non-empty block (see "block" below) |
| `context.key_points` | list of strings | no (default empty) | each a non-empty block |
| `context.open_questions` | list of strings | no (default empty) | each a non-empty block |
| `files` | list of attachments | no (default empty) | see section 4 |
| `continuation` | string | no (default empty) | block, may be empty |

- A **line** is a non-empty string with no control characters (U+0000 to U+001F and U+007F).
- A **block** is a string that may contain line feeds (U+000A) and tabs (U+0009) but no other control characters. Writers MUST store line breaks as a single line feed.
- Unknown fields are not allowed at any level.

The JSON writer emits the fields in the order of the table, with `metadata` keys in the order topic, source_ai, created_by, user_id (absent optional keys are left out), `context` with all three keys, `files` and `continuation` always present, two-space indentation, non-ASCII characters written as themselves, and a final line feed. This is what `JSON.stringify(record, null, 2) + "\n"` produces.

## 4. Attachments

Each entry of `files` has exactly these fields:

| Field | Rules |
|---|---|
| `name` | a plain file name: not empty, at most 255 bytes in UTF-8, no `/` or `\${B}, not `.` or `..`, no control characters, unique within the record |
| `type` | media type; a string with no control characters, may be empty |
| `size` | the number of bytes, a whole number from 0 to 9007199254740991 (`3.0` is read as 3) |
| `encoding` | always `"base64"` |
| `data` | standard base64 (RFC 4648 section 4) with `=` padding, no line breaks or spaces, and the unused bits of the last character set to zero; it MUST decode to exactly `size` bytes |

Limits: a whole file MUST NOT exceed 64 MiB and one attachment MUST NOT exceed 32 MiB.

A tool that writes an attachment to disk MUST use only the attachment name inside the folder the user chose, MUST NOT replace an existing file unless asked, and MUST NOT write through a symbolic link.

## 5. Reading JSON

Readers MUST reject, as "not valid JSON": malformed JSON, `NaN` or `Infinity`, numbers outside the double-precision range, nesting deeper than 127 levels, and `\u` escapes that leave an unpaired UTF-16 surrogate. When a key appears twice in one object, the last value wins. White space before the JSON text is allowed.

### Validation order

Problems are reported one at a time, first problem first, in this order: top-level type; unknown top-level field (the smallest by code point); `version`; `gossip_id`; `created`; `metadata` (unknown key, then topic, source_ai, created_by, user_id); `context` (unknown key, summary, key_points, open_questions); each attachment in order (not an object, missing or unknown key, name problems in the order of section 4 with "duplicate" last, type, size, encoding, data, size against data); `continuation`. For each field the order is: missing, wrong type, empty, bad characters. The reference tools produce identical messages; `scripts/parity.py` checks this on more than a hundred broken files.

## 6. The text form

The text form is a sequence of lines separated by line feeds (readers MUST also accept CR LF) and ending with a line feed. `SEP` below means a line of exactly 63 U+2550 characters (`═`).

    # GOSSIP [ID: <gossip_id>]
    SEP
    AI Conversation Context Transfer File
    Format: Gossip 1.1
    SEP
    (empty line)
    **Topic:** <topic>
    **Source AI:** <source_ai>
    **Created:** <created>
    **Created by:** <created_by>      (only if present)
    **User ID:** <user_id>            (only if present)

Then come sections. Each section is: an empty line, `SEP`, the heading, an empty line, the content lines. The file ends with an empty line, `SEP`, and a line feed. Sections appear in this order, each at most once:

| Heading | Present | Content |
|---|---|---|
| `## CONVERSATION CONTEXT` | always | the summary, as an escaped block |
| `## KEY POINTS & DECISIONS` | always (may be empty) | key points, as bullets |
| `## OPEN QUESTIONS / NEXT STEPS` | always (may be empty) | open questions, as bullets |
| `## ATTACHED FILES` | when there are attachments | `• name (type, N bytes)` per file, with `unknown type` for an empty type; for reading only |
| `## CONTINUE FROM HERE:` | when continuation is not empty | the continuation, as an escaped block |
| `## INSTRUCTIONS FOR AI SYSTEMS:` | always | the fixed five-line note shown in the reference code |
| `## ATTACHMENT DATA` | when there are attachments | see below |

**Escaped block.** Each line of the text is written on its own line. A line that begins with `\${B}, `#` or `═` gets one extra `\${B} in front. Readers remove one leading `\${B} from any line that has one. This keeps text such as "## KEY POINTS" inside a summary from being read as a heading.

**Bullets.** Each item starts with `• ` (U+2022 and a space). If the item has several lines, each further line starts with two spaces. Readers remove those prefixes; anything else in a bullet section is an error.

**Attachment data.** The section starts with the line `Base64 copies of the attachments, so Gossip tools can restore them. AI readers can skip this section.` Then, for each attachment: an empty line, `name: <name>`, `type: <type>`, `size: <bytes>`, `data:`, and the base64 data in lines of 76 characters. Readers MUST accept `type:` without the trailing space (some editors remove it). A text file that has `## ATTACHED FILES` but no `## ATTACHMENT DATA` MUST be rejected, because its attachments cannot be restored.

After reading, the record is validated exactly as in section 5. Text errors name the line number.

### Gossip 1.0 text

Version 1.0 wrote `Created by Gossip - Universal AI Integration Layer` on line 4 and had no escaping, so it cannot be read back reliably. The Python edition reads it on a best-effort basis; the other editions report `line 4: this is a Gossip 1.0 text file; convert it with the Python edition`. Version 1.0 JSON files are read by every edition.

## 7. The resume prompt

The resume prompt is the text form without the `## ATTACHMENT DATA` section. For a named target (claude, chatgpt, gemini, grok) a blank line and a one-line note for that assistant are added at the end. The `universal` target adds nothing.

## 8. Command-line behaviour (reference tools)

Commands: `create`, `resume`, `info`, `validate`, `convert`, `extract`. Exit codes: 0 success, 2 usage, 3 read or write failure, 4 invalid file, 5 attachment could not be added, 6 attachment could not be extracted. Errors are printed as one line, `gossip: error: <message>`, on standard error. Output files are never replaced without `--force`, and an output path that is a symbolic link is refused (exit 3), with or without `--force`. With `--force`, an output file with multiple hard links is also refused (exit 3; exit 6 for `extract`). Command-line output is UTF-8.

## 9. Relation to other formats

[Portable AI Memory](https://portable-ai-memory.org) (PAM) describes long-lived memories about a person (preferences, skills, projects) for moving between providers. Gossip describes one conversation handoff. The two can be used together. Gossip 1.1 does not define a mapping to PAM; a converter would be an optional, separate tool.

## 10. JSON Schema

[gossip.schema.json](gossip.schema.json) (JSON Schema draft 2020-12) describes the structure and types. It cannot express these rules, which tools MUST still check: `size` equals the decoded data length; attachment names are unique and at most 255 UTF-8 bytes; the 64 MiB and 32 MiB limits; and the JSON reading rules of section 5.

## 11. Security notes

- Display every field as text. Never insert file contents into a web page as HTML.
- Never use an attachment name as a path without the checks in section 4.
- Gossip files are not encrypted or signed. Anyone who has the file can read it and change it.

## 12. Version history

- **1.1** (2026-12): validation rules, escaped and lossless text form with attachment data and a format line, ISO 8601 times kept exactly, JSON Schema, safe attachment names.
- **1.0** (2025-12): first release.

## License

MIT. See [LICENSE](LICENSE).
