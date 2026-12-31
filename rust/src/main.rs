// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Michael L. McKnight (ML), ML Innovations Research Lab
// Gossip · contributor: Korg (AI assistant)
//! gossip (Rust edition): the same commands, messages, files and exit codes as gossip.py.

use gossip::{
    b64_decode, extract_destination, parse_bytes, policy, render_json, render_text, resume_prompt,
    show, stats, GossipError, Kind, Record, MAX_ATTACHMENT_BYTES, MAX_FILE_BYTES, TARGETS, VERSION,
};
use std::fs;
use std::io::Write;
use std::path::Path;
use std::process::ExitCode;

const USAGE: &str = "usage: gossip [--version] {create,resume,info,validate,convert,extract} ...

Gossip: save a summary of an AI conversation as a file you can carry to another AI.

  create   --topic T (--summary S | --summary-file F) [--source-ai A] [--key-point P]...
           [--question Q]... [--keypoints a,b] [--questions a,b] [--continuation C]
           [--files F...] [--id ID] [--created TIME] --output OUT [--format json|txt] [--force]
  resume   FILE [--target universal|claude|chatgpt|gemini|grok] [--output OUT] [--force]
  info     FILE
  validate FILE...
  convert  FILE --to json|txt [--output OUT] [--force]
  extract  FILE NAME [--output PATH | --out-dir DIR] [--force]

Exit codes: 0 ok, 2 usage, 3 could not read or write a file, 4 not a valid Gossip file,
5 an attachment could not be added, 6 an attachment could not be extracted.";

type R<T> = Result<T, GossipError>;

fn usage(msg: impl Into<String>) -> GossipError {
    GossipError::new(msg, Kind::Usage)
}

struct Args {
    positional: Vec<String>,
    opts: Vec<(String, Vec<String>)>,
}

impl Args {
    fn parse(argv: &[String], with_value: &[&str], multi: &[&str], flags: &[&str]) -> R<Args> {
        let mut positional = Vec::new();
        let mut opts: Vec<(String, Vec<String>)> = Vec::new();
        let mut i = 0;
        while i < argv.len() {
            let a = &argv[i];
            if a.starts_with("--") && a.len() > 2 {
                let (name, inline) = match a.split_once('=') {
                    Some((n, v)) => (n.to_string(), Some(v.to_string())),
                    None => (a.clone(), None),
                };
                if flags.contains(&name.as_str()) {
                    if inline.is_some() {
                        return Err(usage(format!(
                            "argument {}: ignored explicit argument",
                            name
                        )));
                    }
                    opts.push((name, Vec::new()));
                } else if with_value.contains(&name.as_str()) {
                    let v = match inline {
                        Some(v) => v,
                        None => {
                            i += 1;
                            match argv.get(i) {
                                Some(v) if !v.starts_with("--") => v.clone(),
                                _ => {
                                    return Err(usage(format!(
                                        "argument {}: expected one argument",
                                        name
                                    )))
                                }
                            }
                        }
                    };
                    opts.push((name, vec![v]));
                } else if multi.contains(&name.as_str()) {
                    let mut vals = Vec::new();
                    if let Some(v) = inline {
                        vals.push(v);
                    }
                    while i + 1 < argv.len() && !argv[i + 1].starts_with("--") {
                        i += 1;
                        vals.push(argv[i].clone());
                    }
                    if vals.is_empty() {
                        return Err(usage(format!(
                            "argument {}: expected at least one argument",
                            name
                        )));
                    }
                    opts.push((name, vals));
                } else {
                    return Err(usage(format!("unrecognized arguments: {}", a)));
                }
            } else {
                positional.push(a.clone());
            }
            i += 1;
        }
        Ok(Args { positional, opts })
    }
    fn one(&self, name: &str) -> Option<String> {
        self.opts
            .iter()
            .rev()
            .find(|(n, _)| n == name)
            .and_then(|(_, v)| v.first().cloned())
    }
    fn all(&self, name: &str) -> Vec<String> {
        self.opts
            .iter()
            .filter(|(n, _)| n == name)
            .flat_map(|(_, v)| v.iter().cloned())
            .collect()
    }
    fn flag(&self, name: &str) -> bool {
        self.opts.iter().any(|(n, _)| n == name)
    }
    fn positionals(&self, want: &[&str]) -> R<Vec<String>> {
        if self.positional.len() < want.len() {
            return Err(usage(format!(
                "the following arguments are required: {}",
                want[self.positional.len()..].join(", ")
            )));
        }
        if self.positional.len() > want.len() {
            return Err(usage(format!(
                "unrecognized arguments: {}",
                self.positional[want.len()..].join(" ")
            )));
        }
        Ok(self.positional.clone())
    }
}

fn read_input(path: &str) -> R<Vec<u8>> {
    let p = Path::new(path);
    if !p.exists() {
        return Err(GossipError::new(
            format!("{}: file not found", path),
            Kind::Read,
        ));
    }
    if p.is_dir() {
        return Err(GossipError::new(
            format!("{}: is a directory", path),
            Kind::Read,
        ));
    }
    if let Ok(m) = fs::metadata(p) {
        if m.len() > MAX_FILE_BYTES {
            return Err(GossipError::new(
                format!("{}: the file is larger than 64 MiB", path),
                Kind::Invalid,
            ));
        }
    }
    fs::read(p).map_err(|e| {
        if e.kind() == std::io::ErrorKind::PermissionDenied {
            GossipError::new(format!("{}: permission denied", path), Kind::Read)
        } else {
            GossipError::new(format!("{}: could not read the file", path), Kind::Read)
        }
    })
}

fn load(path: &str) -> R<Record> {
    let data = read_input(path)?;
    parse_bytes(&data).map_err(|e| GossipError::new(format!("{}: {}", path, e.message), e.kind))
}

fn no_follow(opts: &mut fs::OpenOptions) {
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        // Linux uses a different O_NOFOLLOW value on these architectures.
        #[cfg(all(
            target_os = "linux",
            any(
                target_arch = "arm",
                target_arch = "aarch64",
                target_arch = "powerpc",
                target_arch = "powerpc64",
                target_arch = "m68k"
            )
        ))]
        opts.custom_flags(0o100000); // O_NOFOLLOW
        #[cfg(all(
            target_os = "linux",
            not(any(
                target_arch = "arm",
                target_arch = "aarch64",
                target_arch = "powerpc",
                target_arch = "powerpc64",
                target_arch = "m68k"
            ))
        ))]
        opts.custom_flags(0o400000); // O_NOFOLLOW
        #[cfg(target_os = "macos")]
        opts.custom_flags(0x0100); // O_NOFOLLOW
    }
    #[cfg(not(unix))]
    let _ = opts;
}

#[cfg(unix)]
fn multiple_links(f: &fs::File) -> std::io::Result<bool> {
    use std::os::unix::fs::MetadataExt;
    let m = f.metadata()?;
    Ok(m.is_file() && m.nlink() > 1)
}

#[cfg(windows)]
fn multiple_links(f: &fs::File) -> std::io::Result<bool> {
    use std::ffi::c_void;
    use std::os::windows::io::AsRawHandle;

    if !f.metadata()?.is_file() {
        return Ok(false);
    }
    // BY_HANDLE_FILE_INFORMATION; each FILETIME is a pair of 32-bit values.
    #[repr(C)]
    struct Info {
        attributes: u32,
        creation_time: [u32; 2],
        last_access_time: [u32; 2],
        last_write_time: [u32; 2],
        volume_serial_number: u32,
        file_size_high: u32,
        file_size_low: u32,
        number_of_links: u32,
        file_index_high: u32,
        file_index_low: u32,
    }
    #[link(name = "kernel32")]
    extern "system" {
        fn GetFileInformationByHandle(file: *mut c_void, info: *mut Info) -> i32;
    }
    let mut info = std::mem::MaybeUninit::<Info>::uninit();
    // SAFETY: f owns a valid handle, and info points to writable memory of the expected layout.
    if unsafe { GetFileInformationByHandle(f.as_raw_handle(), info.as_mut_ptr()) } == 0 {
        return Err(std::io::Error::last_os_error());
    }
    // SAFETY: the successful call initialized info.
    Ok(unsafe { info.assume_init() }.number_of_links > 1)
}

#[cfg(not(any(unix, windows)))]
fn multiple_links(_f: &fs::File) -> std::io::Result<bool> {
    Err(std::io::Error::new(
        std::io::ErrorKind::Unsupported,
        "cannot determine the number of hard links",
    ))
}

fn write_opened(
    mut f: fs::File,
    path: &str,
    data: &[u8],
    force: bool,
    kind: Kind,
    message: &str,
) -> R<()> {
    let fail = || GossipError::new(format!("{}: {}", path, message), kind);
    if force {
        if multiple_links(&f).map_err(|_| fail())? {
            return Err(GossipError::new(
                format!(
                    "{}: has multiple hard links; refusing to write through it",
                    path
                ),
                kind,
            ));
        }
        if f.metadata().map_err(|_| fail())?.is_file() {
            f.set_len(0).map_err(|_| fail())?;
        }
    }
    f.write_all(data).map_err(|_| fail())
}

fn write_output(path: &str, content: &str, force: bool) -> R<()> {
    let p = Path::new(path);
    if fs::symlink_metadata(p)
        .map(|m| m.file_type().is_symlink())
        .unwrap_or(false)
    {
        return Err(GossipError::new(
            format!("{}: is a symbolic link; refusing to write through it", path),
            Kind::Write,
        ));
    }
    if p.is_dir() {
        return Err(GossipError::new(
            format!("{}: is a directory", path),
            Kind::Write,
        ));
    }
    if !force && fs::symlink_metadata(p).is_ok() {
        return Err(GossipError::new(
            format!("{}: already exists (use --force to replace it)", path),
            Kind::Write,
        ));
    }
    let mut opts = fs::OpenOptions::new();
    opts.write(true);
    if force {
        opts.create(true);
    } else {
        opts.create_new(true);
    }
    no_follow(&mut opts);
    let f = opts.open(p).map_err(|_| {
        GossipError::new(format!("{}: could not write the file", path), Kind::Write)
    })?;
    write_opened(
        f,
        path,
        content.as_bytes(),
        force,
        Kind::Write,
        "could not write the file",
    )
}

fn emit(text: &str, output: Option<String>, force: bool) -> R<()> {
    match output {
        Some(out) => {
            write_output(&out, text, force)?;
            println!("wrote {} ({} bytes)", out, text.len());
        }
        None => {
            let mut so = std::io::stdout().lock();
            let _ = so.write_all(text.as_bytes());
            let _ = so.flush();
        }
    }
    Ok(())
}

fn ascii_lower(s: &str) -> String {
    s.to_ascii_lowercase()
}

fn attach(rec: &mut Record, path: &str) -> R<()> {
    let p = Path::new(path);
    let fail =
        |m: &str| GossipError::new(format!("could not attach '{}': {}", path, m), Kind::Attach);
    if !p.exists() {
        return Err(fail("file not found"));
    }
    if p.is_dir() {
        return Err(fail("it is a directory"));
    }
    if fs::metadata(p).map(|m| m.len()).unwrap_or(0) > MAX_ATTACHMENT_BYTES {
        return Err(fail("it is larger than 32 MiB"));
    }
    let bytes = fs::read(p).map_err(|_| fail("it could not be read"))?;
    let name = p
        .file_name()
        .map(|n| n.to_string_lossy().into_owned())
        .unwrap_or_default();
    rec.add_attachment(&name, &bytes)
        .map_err(|e| fail(&e.message))
}

fn cmd_create(argv: &[String]) -> R<()> {
    let a = Args::parse(
        argv,
        &[
            "--topic",
            "--summary",
            "--summary-file",
            "--source-ai",
            "--key-point",
            "--question",
            "--keypoints",
            "--questions",
            "--continuation",
            "--id",
            "--created",
            "--output",
            "--format",
        ],
        &["--files"],
        &["--force"],
    )?;
    a.positionals(&[])?;
    let topic = a
        .one("--topic")
        .ok_or_else(|| usage("the following arguments are required: --topic"))?;
    let output = a
        .one("--output")
        .ok_or_else(|| usage("the following arguments are required: --output"))?;
    let summary = match (a.one("--summary"), a.one("--summary-file")) {
        (Some(_), Some(_)) => {
            return Err(usage(
                "argument --summary-file: not allowed with argument --summary",
            ));
        }
        (Some(s), None) => s,
        (None, Some(f)) => String::from_utf8(read_input(&f)?)
            .map_err(|_| GossipError::new(format!("{}: is not valid UTF-8 text", f), Kind::Read))?,
        (None, None) => {
            return Err(usage(
                "one of the arguments --summary --summary-file is required",
            ));
        }
    };
    let format = match a.one("--format") {
        None => None,
        Some(f) if f == "json" || f == "txt" => Some(f),
        Some(f) => {
            return Err(usage(format!(
                "argument --format: invalid choice: '{}' (choose from json, txt)",
                f
            )))
        }
    };
    let mut rec = Record::new(
        &topic,
        &summary.replace("\r\n", "\n"),
        &a.one("--source-ai").unwrap_or_else(|| "unknown".into()),
    );
    if let Some(id) = a.one("--id").filter(|s| !s.is_empty()) {
        rec.gossip_id = id;
    }
    if let Some(c) = a.one("--created").filter(|s| !s.is_empty()) {
        rec.created = c;
    }
    let mut kp = a.all("--key-point");
    if let Some(list) = a.one("--keypoints") {
        kp.extend(
            list.split(',')
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty()),
        );
    }
    let mut qs = a.all("--question");
    if let Some(list) = a.one("--questions") {
        qs.extend(
            list.split(',')
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty()),
        );
    }
    rec.context.key_points = kp;
    rec.context.open_questions = qs;
    rec.continuation = a.one("--continuation").unwrap_or_default();
    rec.validate()?;
    for f in a.all("--files") {
        attach(&mut rec, &f)?;
    }
    let rec = rec.validate()?;
    let fmt = format.unwrap_or_else(|| {
        if ascii_lower(&output).ends_with(".txt") {
            "txt".into()
        } else {
            "json".into()
        }
    });
    let content = if fmt == "txt" {
        render_text(&rec, true)
    } else {
        render_json(&rec)
    };
    write_output(&output, &content, a.flag("--force"))?;
    println!("wrote {} ({} bytes)", output, content.len());
    Ok(())
}

fn real_main(argv: &[String]) -> R<u32> {
    let Some(cmd) = argv.first() else {
        eprintln!("{}", USAGE);
        return Ok(policy::exit_policy(Kind::Usage as u32));
    };
    let rest = &argv[1..];
    match cmd.as_str() {
        "--version" => {
            println!("gossip {}", VERSION);
            Ok(0)
        }
        "-h" | "--help" => {
            println!("{}", USAGE);
            Ok(0)
        }
        "policy-table" => {
            for line in policy::policy_table() {
                println!("{}", line);
            }
            Ok(0)
        }
        "create" => cmd_create(rest).map(|_| 0),
        "validate" => {
            let a = Args::parse(rest, &[], &[], &[])?;
            if a.positional.is_empty() {
                return Err(usage("the following arguments are required: gossip"));
            }
            let mut worst = 0;
            for path in &a.positional {
                match load(path) {
                    Ok(_) => println!("ok: {}", path),
                    Err(e) => {
                        eprintln!("gossip: error: {}", e.message);
                        worst = worst.max(policy::exit_policy(e.kind as u32));
                    }
                }
            }
            Ok(worst)
        }
        "resume" => {
            let a = Args::parse(rest, &["--target", "--output"], &[], &["--force"])?;
            let p = a.positionals(&["gossip"])?;
            let target = a.one("--target").unwrap_or_else(|| "universal".into());
            if !TARGETS.contains(&target.as_str()) {
                return Err(usage(format!(
                    "argument --target: invalid choice: '{}' (choose from {})",
                    target,
                    TARGETS.join(", ")
                )));
            }
            let rec = load(&p[0])?;
            emit(&resume_prompt(&rec, &target)?, a.one("--output"), a.flag("--force"))?;
            Ok(0)
        }
        "info" => {
            let a = Args::parse(rest, &[], &[], &[])?;
            let p = a.positionals(&["gossip"])?;
            let rec = load(&p[0])?;
            for (k, v) in stats(&rec) {
                println!("{}: {}", k, v);
            }
            Ok(0)
        }
        "convert" => {
            let a = Args::parse(rest, &["--to", "--output"], &[], &["--force"])?;
            let p = a.positionals(&["gossip"])?;
            let to = a.one("--to").ok_or_else(|| usage("the following arguments are required: --to"))?;
            if to != "json" && to != "txt" {
                return Err(usage(format!("argument --to: invalid choice: '{}' (choose from json, txt)", to)));
            }
            let rec = load(&p[0])?;
            let text = if to == "json" { render_json(&rec) } else { render_text(&rec, true) };
            emit(&text, a.one("--output"), a.flag("--force"))?;
            Ok(0)
        }
        "extract" => {
            let a = Args::parse(rest, &["--output", "--out-dir"], &[], &["--force"])?;
            let p = a.positionals(&["gossip", "filename"])?;
            let rec = load(&p[0])?;
            let force = a.flag("--force");
            let Some(entry) = rec.files.iter().find(|f| f.name == p[1]) else {
                return Err(GossipError::new(
                    format!("no attachment named '{}'", show(&p[1])),
                    Kind::Extract,
                ));
            };
            let dest = a
                .one("--output")
                .unwrap_or_else(|| extract_destination(&entry.name, &a.one("--out-dir").unwrap_or_else(|| ".".into())));
            let dp = Path::new(&dest);
            let link = fs::symlink_metadata(dp).map(|m| m.file_type().is_symlink()).unwrap_or(false);
            let exists = fs::symlink_metadata(dp).is_ok();
            match policy::extract_policy(u32::from(exists), u32::from(link), u32::from(force)) {
                2 => {
                    return Err(GossipError::new(
                        format!("{}: is a symbolic link; refusing to write through it", dest),
                        Kind::Extract,
                    ))
                }
                1 => {
                    return Err(GossipError::new(
                        format!("{}: already exists (use --force to replace it)", dest),
                        Kind::Extract,
                    ))
                }
                _ => {}
            }
            if dp.is_dir() {
                return Err(GossipError::new(format!("{}: is a directory", dest), Kind::Extract));
            }
            let bytes = b64_decode(&entry.data);
            let mut opts = fs::OpenOptions::new();
            opts.write(true);
            if force {
                opts.create(true);
            } else {
                opts.create_new(true);
            }
            no_follow(&mut opts);
            #[cfg(unix)]
            {
                use std::os::unix::fs::OpenOptionsExt;
                opts.mode(0o644);
            }
            let fail = || GossipError::new(format!("{}: could not write the attachment", dest), Kind::Extract);
            let f = opts.open(dp).map_err(|_| fail())?;
            write_opened(f, &dest, &bytes, force, Kind::Extract, "could not write the attachment")?;
            println!("wrote {} ({} bytes)", dest, entry.size);
            Ok(0)
        }
        other => Err(usage(format!(
            "argument command: invalid choice: '{}' (choose from create, resume, info, validate, convert, extract)",
            other
        ))),
    }
}

fn main() -> ExitCode {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    let code = match real_main(&argv) {
        Ok(c) => c,
        Err(e) => {
            eprintln!("gossip: error: {}", e.message);
            policy::exit_policy(e.kind as u32)
        }
    };
    ExitCode::from(code as u8)
}
