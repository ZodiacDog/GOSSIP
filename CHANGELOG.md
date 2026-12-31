# Changelog

## 1.1.1 (2026-12-30)

### Security
- create, resume and convert with --output, and the Python save() method, refuse to write through a symbolic link, in the Python, Rust and SCRAWL editions. The exit code is 3, with or without --force, and the link's target is left unchanged. Previously --force overwrote the target, or created it when the link was dangling.
- Rust edition: open output files and extracted attachments with the correct O_NOFOLLOW value on ARM, AArch64, PowerPC and m68k Linux.
- create, resume, convert and extract with --force, and the Python save() and extract_file() methods, refuse to overwrite a file with multiple hard links, in the Python, Rust and SCRAWL editions. Previously --force also changed the content seen through the file's other names.

### Fixed
- Python and SCRAWL command-line output is always UTF-8, with LF line endings. Previously resume and convert --to txt could fail with UnicodeEncodeError on Windows when output was piped or redirected using a legacy encoding such as cp1252.

### Changed
- LICENSE names the copyright holder as Michael L. McKnight (ZodiacDog).

## 1.1.0 (2026-12-17)

A safety, correctness and honesty release, plus Rust and SCRAWL editions.

### Security
- Browser tool: every value from the form or from an opened file is shown as plain text (no `innerHTML` with user data). A strict Content Security Policy allows only the tool's own script. Previously a crafted .gossip file, summary or attachment name could run script in the page.
- Attachment names are validated when a file is opened: no `/`, `\`, `.`, `..`, control characters or duplicates. `extract` only writes inside the chosen folder, refuses to replace files without `--force`, and never writes through a symbolic link. Previously `../../evil.txt` was written outside the working folder.

### Fixed
- The text form now saves and reloads without loss: lines that look like headings are escaped, multi-line key points and questions are kept, attachments are kept (as base64 at the end), and timestamps keep their exact precision and time zone.
- The browser writes ISO 8601 UTC times (it used to write a local date such as "12/16/2026, 10:24:23 PM" that later crashed the Python tools).
- The browser removes "- ", "* " and "• " list markers from key points and questions.
- Every file is validated when opened (required fields, types, characters, base64, sizes) with one clear message. Malformed files no longer crash with Python tracebacks.
- Command-line errors are one line (`gossip: error: ...`) with exit codes: 2 usage, 3 read/write, 4 invalid file, 5 attachment, 6 extract.
- `create` fails with exit code 5, and writes nothing, when an attachment cannot be added.
- `save()` keeps the path exactly as given (it used to replace the extension). Existing files are not replaced without `--force` on the command line.
- A test that could never fail (a conditional assert) was replaced.

### Added
- Rust edition (`rust/`, crate `gossip-context`, binary `gossip`).
- SCRAWL edition (`scrawl/`): five SCRAWL decision programs run on rosetta 1.4.0, with a Python host for text and files.
- JSON Schema: `gossip.schema.json` (draft 2020-12).
- `validate` command and `extract --out-dir`; `create --key-point` / `--question` (repeatable, multi-line), `--summary-file`, `--id`, `--created`, `--format`, `--force`.
- Tests: Python library, command line, bad input, text edge cases, seeded fuzz and mutation tests, schema; Rust unit and command-line tests; headless-Chrome tests for XSS (with and without the CSP), downloads read by Python, and attachment downloads; a cross-edition parity check of Python, Rust, SCRAWL and the browser (`scripts/parity.py`). CI runs all of them.

### Changed
- README and specification rewritten in plain language. Removed claims that were not true: a REST API, one-click capture from AI websites, compression, schema checking (before this release) and "universal" integration. Added how Gossip relates to Portable AI Memory.
- `info` reports real byte counts (`json_bytes`, `text_bytes`, `attachment_bytes`).
- The demo files were regenerated in the 1.1 format; the original 1.0 demo files are kept in `tests/fixtures/`.
- Version 1.0 JSON files still open everywhere; version 1.0 text files open in the Python edition only.

Created by Michael L. McKnight (ML Innovations Research Lab). Contributor: Korg (AI assistant).

## 1.0.1 (2026-11, audit fixes)

- `Gossip.load` parses the human-readable text format as well as JSON.
- Size stats no longer report `human/json` as a "compression ratio".
- Withdrew unverified 93–98% accuracy / 95% compression claims.
- Replaced `datetime.utcnow()` with timezone-aware UTC. Added tests, CI, AUTHORS.

## 1.0.0 (2025-12-17)

- First release: JSON and text formats, Python library and CLI, browser tool.
