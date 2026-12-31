// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
// Gossip · contributor: Korg (AI assistant)
//! Command-line tests for the Rust edition (the cross-edition byte checks live in scripts/parity.py).

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};
use std::sync::atomic::{AtomicUsize, Ordering};

static N: AtomicUsize = AtomicUsize::new(0);

fn tmp() -> PathBuf {
    let d = std::env::temp_dir().join(format!(
        "gossip-rs-{}-{}",
        std::process::id(),
        N.fetch_add(1, Ordering::SeqCst)
    ));
    let _ = fs::remove_dir_all(&d);
    fs::create_dir_all(&d).unwrap();
    d
}

fn gossip(args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_gossip"))
        .args(args)
        .output()
        .unwrap()
}

fn s(p: &Path) -> &str {
    p.to_str().unwrap()
}

fn err(o: &Output) -> String {
    String::from_utf8_lossy(&o.stderr).into_owned()
}

fn make(dir: &Path, name: &str, extra: &[&str]) -> PathBuf {
    let out = dir.join(name);
    let mut args = vec![
        "create",
        "--topic",
        "Rust CLI",
        "--summary",
        "one\n## heading-like\n\\slash\n\u{2550} rule",
        "--key-point",
        "a\nb",
        "--question",
        "q?",
        "--continuation",
        "go",
        "--id",
        "gossip_rs",
        "--created",
        "2026-12-17T04:23:42.123456789+05:30",
        "--output",
        s(&out),
    ];
    args.extend_from_slice(extra);
    let o = gossip(&args);
    assert_eq!(o.status.code(), Some(0), "{}", err(&o));
    out
}

#[test]
fn version_and_usage() {
    let o = gossip(&["--version"]);
    assert_eq!(String::from_utf8_lossy(&o.stdout), "gossip 1.1.1\n");
    assert_eq!(gossip(&[]).status.code(), Some(2));
    let o = gossip(&["bogus"]);
    assert_eq!(o.status.code(), Some(2));
    assert!(err(&o).starts_with("gossip: error: "));
    assert_eq!(
        gossip(&["convert", "x", "--to", "yaml"]).status.code(),
        Some(2)
    );
}

#[test]
fn json_and_text_round_trip_losslessly() {
    let d = tmp();
    let j = make(&d, "a.gossip", &[]);
    let t = make(&d, "a.gossip.txt", &[]);
    let o = gossip(&["convert", s(&t), "--to", "json"]);
    assert_eq!(o.stdout, fs::read(&j).unwrap());
    let o = gossip(&["convert", s(&j), "--to", "txt"]);
    assert_eq!(o.stdout, fs::read(&t).unwrap());
    let text = fs::read_to_string(&t).unwrap();
    assert!(text.contains("\n\\## heading-like\n"));
    assert!(text.contains("\n\\\\slash\n"));
    assert!(text.contains("\u{2022} a\n  b\n"));
    // CRLF files read the same
    let crlf = d.join("crlf.gossip.txt");
    fs::write(&crlf, text.replace('\n', "\r\n")).unwrap();
    let o = gossip(&["convert", s(&crlf), "--to", "json"]);
    assert_eq!(o.stdout, fs::read(&j).unwrap());
}

#[test]
fn attachments_extract_and_refuse_unsafe_writes() {
    let d = tmp();
    let data: Vec<u8> = (0..=255u8).cycle().take(1000).collect();
    fs::write(d.join("blob.bin"), &data).unwrap();
    let t = make(&d, "a.gossip.txt", &["--files", s(&d.join("blob.bin"))]);
    let out = d.join("out");
    fs::create_dir(&out).unwrap();
    let o = gossip(&["extract", s(&t), "blob.bin", "--out-dir", s(&out)]);
    assert_eq!(o.status.code(), Some(0), "{}", err(&o));
    assert_eq!(fs::read(out.join("blob.bin")).unwrap(), data);
    let o = gossip(&["extract", s(&t), "blob.bin", "--out-dir", s(&out)]);
    assert_eq!(o.status.code(), Some(6));
    assert!(err(&o).contains("already exists"));
    assert_eq!(
        gossip(&[
            "extract",
            s(&t),
            "blob.bin",
            "--out-dir",
            s(&out),
            "--force"
        ])
        .status
        .code(),
        Some(0)
    );
    #[cfg(unix)]
    {
        let link = out.join("link");
        std::os::unix::fs::symlink(d.join("victim"), &link).unwrap();
        let o = gossip(&[
            "extract",
            s(&t),
            "blob.bin",
            "--output",
            s(&link),
            "--force",
        ]);
        assert_eq!(o.status.code(), Some(6));
        assert!(err(&o).contains("symbolic link"));
        assert!(!d.join("victim").exists());
    }
    let o = gossip(&["extract", s(&t), "nope", "--out-dir", s(&out)]);
    assert_eq!(o.status.code(), Some(6));
}

#[test]
fn missing_attachment_exits_5_and_writes_nothing() {
    let d = tmp();
    let out = d.join("x.gossip");
    let gone = d.join("gone.pdf");
    let o = gossip(&[
        "create",
        "--topic",
        "t",
        "--summary",
        "s",
        "--files",
        s(&gone),
        "--output",
        s(&out),
    ]);
    assert_eq!(o.status.code(), Some(5));
    assert_eq!(
        err(&o),
        format!(
            "gossip: error: could not attach '{}': file not found\n",
            s(&gone)
        )
    );
    assert!(!out.exists());
}

#[test]
fn overwrite_needs_force() {
    let d = tmp();
    let j = make(&d, "a.gossip", &[]);
    let o = gossip(&[
        "create",
        "--topic",
        "t",
        "--summary",
        "s",
        "--output",
        s(&j),
    ]);
    assert_eq!(o.status.code(), Some(3));
    assert!(err(&o).contains("already exists (use --force"));
}

#[test]
fn invalid_files_exit_4_with_one_clean_line() {
    let d = tmp();
    let cases: &[(&str, &[u8], &str)] = &[
        ("notjson.gossip", b"{nope", "the file is not valid JSON"),
        ("empty.gossip", b"", "the file is empty"),
        ("bin.gossip", b"\xff\xfe", "the file is not valid UTF-8 text"),
        (
            "lone.gossip",
            br#"{"version":"1.1","gossip_id":"x","created":"2026-12-17T04:23:42Z","metadata":{"topic":"\ud800","source_ai":"a"},"context":{"summary":"s"}}"#,
            "the file is not valid JSON",
        ),
        (
            "evil.gossip",
            br#"{"version":"1.1","gossip_id":"x","created":"2026-12-17T04:23:42Z","metadata":{"topic":"t","source_ai":"a"},"context":{"summary":"s"},"files":[{"name":"../../x","type":"","size":0,"encoding":"base64","data":""}]}"#,
            "field 'files[0].name' must be a plain file name without / or \\",
        ),
        (
            "legacy.gossip.txt",
            "# GOSSIP [ID: x]\n\u{2550}\nAI Conversation Context Transfer File\nCreated by Gossip - Universal AI Integration Layer\n".as_bytes(),
            "line 4: this is a Gossip 1.0 text file; convert it with the Python edition",
        ),
    ];
    for (name, data, msg) in cases {
        let p = d.join(name);
        fs::write(&p, data).unwrap();
        let o = gossip(&["validate", s(&p)]);
        assert_eq!(o.status.code(), Some(4), "{name}");
        assert_eq!(err(&o), format!("gossip: error: {}: {}\n", s(&p), msg));
    }
    let o = gossip(&["info", s(&d.join("missing"))]);
    assert_eq!(o.status.code(), Some(3));
}

#[cfg(unix)]
#[test]
fn output_symlinks_are_refused() {
    let d = tmp();
    let source = make(&d, "source.gossip", &[]);
    let live = d.join("live");
    fs::write(&live, "keep me").unwrap();
    let missing = d.join("missing");
    let dir = d.join("dir");
    fs::create_dir(&dir).unwrap();

    for (i, target) in [&live, &missing, &dir].iter().enumerate() {
        let link = d.join(format!("link-{}.gossip", i));
        std::os::unix::fs::symlink(target, &link).unwrap();
        let commands = [
            vec![
                "create",
                "--topic",
                "t",
                "--summary",
                "s",
                "--output",
                s(&link),
            ],
            vec!["resume", s(&source), "--output", s(&link)],
            vec!["convert", s(&source), "--to", "txt", "--output", s(&link)],
        ];
        for command in commands {
            for force in [false, true] {
                let mut args = command.clone();
                if force {
                    args.push("--force");
                }
                let o = gossip(&args);
                assert_eq!(o.status.code(), Some(3), "{}", err(&o));
                assert!(o.stdout.is_empty());
                assert_eq!(
                    err(&o),
                    format!(
                        "gossip: error: {}: is a symbolic link; refusing to write through it\n",
                        s(&link)
                    )
                );
                assert!(fs::symlink_metadata(&link)
                    .unwrap()
                    .file_type()
                    .is_symlink());
            }
        }
    }
    assert_eq!(fs::read_to_string(&live).unwrap(), "keep me");
    assert!(!missing.exists());

    // A symbolic link in a parent folder is still allowed, and regular files can be replaced.
    let parent = d.join("parent");
    std::os::unix::fs::symlink(&dir, &parent).unwrap();
    let out = parent.join("out.gossip");
    let o = gossip(&["convert", s(&source), "--to", "json", "--output", s(&out)]);
    assert_eq!(o.status.code(), Some(0), "{}", err(&o));
    fs::write(&out, "old content".repeat(1000)).unwrap();
    let o = gossip(&[
        "convert",
        s(&source),
        "--to",
        "json",
        "--output",
        s(&out),
        "--force",
    ]);
    assert_eq!(o.status.code(), Some(0), "{}", err(&o));
    assert_eq!(fs::read(&out).unwrap(), fs::read(&source).unwrap());
}

#[test]
fn forced_writes_refuse_hard_links() {
    let d = tmp();
    let attachment = d.join("attachment.txt");
    fs::write(&attachment, b"attachment data").unwrap();
    let source = d.join("source.gossip");
    let o = gossip(&[
        "create",
        "--topic",
        "t",
        "--summary",
        "s",
        "--files",
        s(&attachment),
        "--output",
        s(&source),
    ]);
    assert_eq!(o.status.code(), Some(0), "{}", err(&o));
    let target = d.join("target");
    fs::write(&target, b"keep me").unwrap();
    let link = d.join("hardlink");
    fs::hard_link(&target, &link).unwrap();

    let commands = [
        (vec!["create", "--topic", "t", "--summary", "s"], 3),
        (vec!["resume", s(&source)], 3),
        (vec!["convert", s(&source), "--to", "txt"], 3),
        (vec!["extract", s(&source), "attachment.txt"], 6),
    ];
    for (command, code) in &commands {
        let mut args = command.clone();
        args.extend(["--output", s(&link), "--force"]);
        let o = gossip(&args);
        assert_eq!(o.status.code(), Some(*code), "{}", err(&o));
        assert!(o.stdout.is_empty());
        assert_eq!(
            err(&o).trim_end(),
            format!(
                "gossip: error: {}: has multiple hard links; refusing to write through it",
                s(&link)
            )
        );
        assert_eq!(fs::read(&target).unwrap(), b"keep me");
    }

    fs::remove_file(&target).unwrap();
    let o = gossip(&[
        "convert",
        s(&source),
        "--to",
        "json",
        "--output",
        s(&link),
        "--force",
    ]);
    assert_eq!(o.status.code(), Some(0), "{}", err(&o));
    assert_eq!(fs::read(&link).unwrap(), fs::read(&source).unwrap());
    fs::remove_dir_all(&d).unwrap();
}

#[test]
fn stdout_is_utf8() {
    let d = tmp();
    let source = make(&d, "source.gossip", &[]);
    for args in [
        vec!["resume", s(&source)],
        vec!["convert", s(&source), "--to", "txt"],
    ] {
        let o = gossip(&args);
        assert_eq!(o.status.code(), Some(0), "{}", err(&o));
        let text = String::from_utf8(o.stdout).unwrap();
        assert!(text.contains('\u{2550}'));
        assert!(!text.contains("\r\n"));
    }
    fs::remove_dir_all(&d).unwrap();
}
