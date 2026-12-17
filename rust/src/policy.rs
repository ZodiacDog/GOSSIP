// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Michael L. McKnight (ML), ML Innovations Research Lab
// Gossip · contributor: Korg (AI assistant)
//! The five decision tables, the same as gossip.py and scrawl/programs/*.scrawl.
//! 'gossip policy-table' prints them for scrawl/check_scrawl.py.

/// 1 when a summary/continuation line needs a leading backslash in the text layout.
/// line_class: 0 ordinary, 1 starts with a backslash, 2 starts with '#', 3 starts with '═'.
pub fn escape_policy(line_class: u32) -> u32 {
    u32::from(matches!(line_class, 1..=3))
}

/// First problem with an attachment name: 1 not a string, 2 empty, 3 over 255 bytes,
/// 4 contains / or \, 5 is . or .., 6 control character, 7 duplicate; 0 when fine.
pub fn name_policy(flags: &[u32; 7]) -> u32 {
    for (i, f) in flags.iter().enumerate() {
        if *f != 0 {
            return i as u32 + 1;
        }
    }
    0
}

/// First problem with an attachment entry: 1 not an object, 2 keys, 11-18 name, 20 type,
/// 21 size, 22 encoding, 23 base64, 24 size mismatch; 0 when fine.
pub fn entry_policy(flags: &[u32; 8]) -> u32 {
    if flags[0] != 0 {
        return 1;
    }
    if flags[1] != 0 {
        return 2;
    }
    if flags[2] != 0 {
        return 10 + flags[2].min(8);
    }
    for (code, flag) in [20u32, 21, 22, 23, 24].iter().zip(&flags[3..]) {
        if *flag != 0 {
            return *code;
        }
    }
    0
}

/// 0 write, 1 refuse because the path exists (no --force), 2 refuse because it is a symlink.
pub fn extract_policy(exists: u32, symlink: u32, force: u32) -> u32 {
    if symlink != 0 {
        return 2;
    }
    if exists != 0 && force == 0 {
        return 1;
    }
    0
}

/// Exit code for an error kind: ok 0, usage 2, read 3, invalid 4, attach 5, extract 6, write 3.
pub fn exit_policy(kind: u32) -> u32 {
    match kind {
        0 => 0,
        1 => 2,
        2 => 3,
        3 => 4,
        4 => 5,
        5 => 6,
        6 => 3,
        _ => 1,
    }
}

fn bits(n: usize, i: usize) -> Vec<u32> {
    (0..n).map(|b| ((i >> (n - 1 - b)) & 1) as u32).collect()
}

/// Every case of every table, as JSON lines: {"program": .., "inputs": [..], "yields": [..]}.
pub fn policy_table() -> Vec<String> {
    let mut out = Vec::new();
    let mut push = |program: &str, inputs: &[u32], y: u32| {
        let ins: Vec<String> = inputs.iter().map(|v| v.to_string()).collect();
        out.push(format!(
            "{{\"program\":\"{}\",\"inputs\":[{}],\"yields\":[{}]}}",
            program,
            ins.join(","),
            y
        ));
    };
    for c in 0..=255u32 {
        push("line_escape", &[c], escape_policy(c));
    }
    for i in 0..128usize {
        let b = bits(7, i);
        let f: [u32; 7] = b.clone().try_into().unwrap();
        push("name_gate", &b, name_policy(&f));
    }
    for i in 0..128usize {
        let b = bits(7, i);
        for name in 0..=9u32 {
            let f = [b[0], b[1], name, b[2], b[3], b[4], b[5], b[6]];
            push("entry_gate", &f, entry_policy(&f));
        }
    }
    for i in 0..8usize {
        let b = bits(3, i);
        push("extract_gate", &b, extract_policy(b[0], b[1], b[2]));
    }
    for k in 0..=255u32 {
        push("exit_code", &[k], exit_policy(k));
    }
    out
}
