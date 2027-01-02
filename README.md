# Gossip

Website: [ML Innovations Research Lab](https://mlinnovationsllc.com) | [This project on the lab website](https://mlinnovationsllc.com/tools/gossip/)

**Carry an AI conversation from one assistant to another.**

Gossip saves a short summary of a conversation (what you talked about, what you decided, what is still open, and any files you shared) in one small file. Open that file in another AI (Claude, ChatGPT, Gemini, Grok, or anything else that reads text) and pick up where you left off.

It helps when you hit a usage limit, when a chat breaks, or when you simply want a second opinion from a different assistant without explaining everything again.

Version 1.1.1 · MIT license · created by Michael L. McKnight, ML Innovations Research Lab

---

## What Gossip is, and what it is not

**It is** a simple, readable file format plus tools to create, check, convert and open those files. You (or an AI you ask) write the summary. Gossip packages it, keeps it intact, and turns it into a prompt you can paste anywhere.

**It is not** an automatic way to copy a whole chat history, a browser extension, a cloud service, or an official standard that AI companies support. There is no web API and no compression. Gossip files are not encrypted, so treat them like any other document that may hold private information.

## How it works

1. **Create** a Gossip file: a topic, a summary, key points, open questions, what to do next, and optional attachments.
2. **Carry** it: the file is plain text (JSON, or an easy-to-read text layout). Email it, save it, keep it in a project folder.
3. **Resume**: Gossip turns the file into a prompt. Paste it into any AI and continue.

## Get started

### In your browser (nothing to install)

Download [Gossip.html](Gossip.html) and open it in any modern browser. Everything runs on your computer; nothing is uploaded.

- **Create** tab: fill in the form, attach files if you like, press *Make the Gossip file*, then download the file or copy the text.
- **Open and resume** tab: open a Gossip file (or paste one), pick the AI you are moving to, press *Make the resume prompt*, and copy it. Attachments can be saved back to disk.

### Python (3.10 or newer)

    git clone https://github.com/ZodiacDog/GOSSIP.git
    cd GOSSIP
    pip install .            # installs the 'gossip' command (or run: python gossip.py ...)

    gossip create --topic "Garden plan" --summary "We planned the spring beds." \
        --key-point "Tomatoes go in the north bed" --question "Which mulch?" \
        --continuation "Pick a mulch and order seeds." --files layout.png --output garden.gossip
    gossip resume garden.gossip --target claude      # prints a prompt to paste
    gossip info garden.gossip                        # what the file holds
    gossip validate garden.gossip                    # is it a valid Gossip file?
    gossip convert garden.gossip --to txt --output garden.gossip.txt
    gossip extract garden.gossip layout.png --out-dir restored

From Python code:

    from gossip import Gossip

    g = Gossip(topic="Garden plan", summary="We planned the spring beds.",
               key_points=["Tomatoes go in the north bed"], source_ai="claude")
    g.add_file("layout.png")
    g.save("garden.gossip")          # JSON; a path ending in .txt gets the text layout
    print(Gossip.load("garden.gossip").generate_resume_prompt("chatgpt"))

### Rust

    cargo build --release --manifest-path rust/Cargo.toml
    rust/target/release/gossip info garden.gossip

Same commands, same messages, same output bytes as the Python edition. The library is the crate in [rust/](rust/).

### SCRAWL

    ROSETTA=/path/to/rosetta python3 scrawl/gossip_scrawl.py info garden.gossip

The SCRAWL edition runs on the [rosetta 1.4.0](https://github.com/ZodiacDog/SCRAWL-v1.1) virtual machine. SCRAWL works on numbers, not text, so this edition is a pairing: five SCRAWL programs make every decision Gossip makes (which lines need escaping, whether an attachment name is safe, which error applies to an attachment, whether a file may be written, and which exit code to return), and a small Python host does the reading, writing and text handling. See [scrawl/](scrawl/).

### Commands at a glance

| Command | What it does |
|---|---|
| `create` | make a Gossip file (JSON, or the text layout for a .txt name) |
| `resume` | print a prompt to paste into another AI (`--target universal, claude, chatgpt, gemini, grok`) |
| `info` | show counts and sizes |
| `validate` | check one or more files |
| `convert` | switch between JSON and the text layout |
| `extract` | save an attachment back to disk |

Exit codes: 0 success, 2 wrong command-line usage, 3 a file could not be read or written, 4 not a valid Gossip file, 5 an attachment could not be added, 6 an attachment could not be extracted. Errors are one line, starting with `gossip: error:`. Existing files are never replaced unless you add `--force`.

## The file

A Gossip file comes in two forms that hold exactly the same information and convert back and forth without loss:

- **JSON** (`.gossip`), for tools. Its structure is published as [gossip.schema.json](gossip.schema.json).
- **Text** (`.gossip.txt`), for people and for pasting into an AI. Attachments are kept at the end as base64 so nothing is lost.

    {
      "version": "1.1",
      "gossip_id": "gossip_3f9a1c2b7d4e",
      "created": "2026-12-17T04:23:42.317Z",
      "metadata": { "topic": "Garden plan", "source_ai": "claude", "created_by": "Gossip v1.1" },
      "context": {
        "summary": "We planned the spring beds.",
        "key_points": ["Tomatoes go in the north bed"],
        "open_questions": ["Which mulch?"]
      },
      "files": [],
      "continuation": "Pick a mulch and order seeds."
    }

The full rules are in [SPECIFICATION.md](SPECIFICATION.md). See [DEMO_this_conversation.gossip.txt](DEMO_this_conversation.gossip.txt) for a real example.

Files made by Gossip 1.0 still open. Version 1.0 text files (the older layout) open in the Python edition only; convert them once with `gossip convert old.gossip.txt --to json`.

## Safety

- **The browser tool never treats file contents as web code.** Everything from a file or the form is shown as plain text, and a strict Content Security Policy blocks any script except the tool's own. Both protections are tested separately in headless Chrome.
- **Output files are never written through symbolic links.** create, resume, convert and save refuse an output path that is a symbolic link, even with --force, including dangling links.
- **Output files are never written through hard links.** With --force, create, resume, convert, extract and save refuse a file that has more than one hard link, leaving the shared content unchanged.
- **Attachments cannot escape their folder.** Names with `/`, `\`, `.` or `..` are rejected when a file is opened. Extracting refuses to overwrite files (unless `--force`) and never writes through a symbolic link.
- **Every file is checked when it is opened**, with a clear message naming the first problem. Files over 64 MiB and attachments over 32 MiB are refused.
- Gossip files are not encrypted. Do not put passwords or secrets in them.

## Four editions, one format

Python, Rust, SCRAWL and the browser tool are tested against each other on every change. [scripts/parity.py](scripts/parity.py) feeds the same files (hand-picked edge cases, randomly generated records, damaged files and more than a hundred deliberately broken ones) to all four and requires the same output bytes, the same error messages and the same exit codes.

## Gossip and Portable AI Memory

[Portable AI Memory (PAM)](https://portable-ai-memory.org) is an open format for moving what an assistant has learned *about you* (preferences, skills, projects) between providers. Gossip moves one *conversation*: its summary, decisions, open questions and files. They solve neighbouring problems and can be used side by side. Gossip does not read or write PAM files today; a converter between the two would be optional and is not part of this release.

## Testing

    pip install -e ".[dev]" && pytest                          # Python
    cargo test --manifest-path rust/Cargo.toml                 # Rust
    ROSETTA=/path/to/rosetta pytest tests/test_scrawl.py       # SCRAWL decisions vs Python
    (cd tests/browser && npm ci && npm test)                   # headless Chrome
    python3 scripts/parity.py                                  # all four editions agree

GitHub Actions runs all of these on every push and pull request.

## Limits

- Gossip is only as good as the summary in it. It does not capture a chat automatically.
- AI assistants do not import Gossip files natively; you paste the prompt.
- No encryption, no compression, no network features.
- The SCRAWL edition needs the rosetta 1.4.0 binary and uses Python for text handling.
- Not yet published to PyPI or crates.io (the name "gossip" on PyPI belongs to an unrelated project; this package is `gossip-context`).

## Credits

Created by **Michael L. McKnight** (ML), [ML Innovations Research Lab](https://github.com/ZodiacDog). Contributor: **Korg** (AI assistant). See [AUTHORS.md](AUTHORS.md) and [CHANGELOG.md](CHANGELOG.md).

Questions and ideas: open an issue at https://github.com/ZodiacDog/GOSSIP/issues or write to ml.innovations.research.lab@gmail.com.

## License

MIT. See [LICENSE](LICENSE).
