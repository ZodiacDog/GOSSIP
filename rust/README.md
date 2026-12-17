# Gossip, Rust edition

Crate `gossip-context` (library name `gossip`) and the `gossip` command-line tool. It reads and writes the same files as the Python edition, byte for byte, with the same commands, messages and exit codes.

    cargo build --release
    target/release/gossip info ../DEMO_this_conversation.gossip
    cargo test

Minimum Rust version: 1.85. Dependencies: serde and serde_json. Not published to crates.io.

From Rust code:

    let rec = gossip::parse_bytes(&std::fs::read("notes.gossip")?)?;
    print!("{}", gossip::resume_prompt(&rec, "claude")?);
