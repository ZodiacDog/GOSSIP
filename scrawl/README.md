# Gossip, SCRAWL edition

SCRAWL is the AI language created by Michael L. McKnight. Its programs run on the rosetta virtual machine (version 1.4.0, from https://github.com/ZodiacDog/SCRAWL-v1.1/releases/tag/v1.4.0).

SCRAWL works with numbers in registers, not with text, so this edition is split honestly in two:

- **SCRAWL makes the decisions.** Five programs in `programs/` decide everything Gossip decides:
  - `line_escape.scrawl`: does a line of the summary or continuation need a leading backslash in the text form?
  - `name_gate.scrawl`: the first problem with an attachment name. This is the path-traversal guard.
  - `entry_gate.scrawl`: the first problem with an attachment entry, which picks the error message.
  - `extract_gate.scrawl`: may an attachment be written to this path (existing file, symbolic link, --force)?
  - `exit_code.scrawl`: the exit code for each kind of error.
- **A small Python host does the rest:** reading and writing files, JSON, splitting lines and base64. `gossip_scrawl.py` plugs the SCRAWL decisions into the shared Gossip code in place of the built-in ones.

`frames/` holds the compiled programs (rosetta's binary .syn frames).

## Use

    export ROSETTA=/path/to/rosetta          # or put rosetta on your PATH
    python3 scrawl/gossip_scrawl.py info notes.gossip
    python3 scrawl/gossip_scrawl.py convert notes.gossip --to txt

It has the same commands, messages and exit codes as the Python and Rust editions.

## Check it

    python3 scrawl/check_scrawl.py --rust rust/target/release/gossip

This compiles each program, checks that the compiled frame round-trips, and runs every possible input of each decision (plus extra cases) through SCRAWL, Python and Rust, reporting any disagreement. `--write-frames` rewrites `frames/`. `scripts/parity.py` then checks whole files across all editions.
