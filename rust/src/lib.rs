// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Michael L. McKnight (ML), ML Innovations Research Lab
// Gossip · contributor: Korg (AI assistant)
//! Gossip, Rust edition: read, check and write Gossip records (JSON and the text layout).
//!
//! Byte-for-byte the same output as gossip.py and Gossip.html; scripts/parity.py checks that.

pub mod policy;

use serde::Serialize;
use serde_json::{Map, Value};
use std::fmt;

pub const VERSION: &str = "1.1.0";
pub const FORMAT_VERSION: &str = "1.1";
pub const CREATED_BY: &str = "Gossip v1.1";
pub const MAX_FILE_BYTES: u64 = 64 * 1024 * 1024;
pub const MAX_ATTACHMENT_BYTES: u64 = 32 * 1024 * 1024;
pub const MAX_SAFE_INT: u64 = 9_007_199_254_740_991;
const B64_LINE: usize = 76;
const TEXT_TITLE: &str = "AI Conversation Context Transfer File";
const TEXT_FORMAT_LINE: &str = "Format: Gossip 1.1";
const LEGACY_TITLE: &str = "Created by Gossip - Universal AI Integration Layer";
const DATA_NOTE: &str =
    "Base64 copies of the attachments, so Gossip tools can restore them. AI readers can skip this section.";
const H_CONTEXT: &str = "## CONVERSATION CONTEXT";
const H_KEY_POINTS: &str = "## KEY POINTS & DECISIONS";
const H_QUESTIONS: &str = "## OPEN QUESTIONS / NEXT STEPS";
const H_FILES: &str = "## ATTACHED FILES";
const H_CONTINUE: &str = "## CONTINUE FROM HERE:";
const H_INSTRUCTIONS: &str = "## INSTRUCTIONS FOR AI SYSTEMS:";
const H_DATA: &str = "## ATTACHMENT DATA";
const SECTION_ORDER: [&str; 7] = [
    H_CONTEXT,
    H_KEY_POINTS,
    H_QUESTIONS,
    H_FILES,
    H_CONTINUE,
    H_INSTRUCTIONS,
    H_DATA,
];
const INSTRUCTIONS: [&str; 5] = [
    "This is a Gossip file: a summary of an earlier AI conversation that the user",
    "wants to continue here. Read it, treat the key points and decisions as agreed",
    "context, keep the open questions in mind, and continue from the \"Continue from",
    "here\" section. If attachments are listed but you cannot see them, say so and",
    "work from the summary.",
];
pub const TARGETS: [&str; 5] = ["universal", "claude", "chatgpt", "gemini", "grok"];
const TOP_KEYS: [&str; 7] = [
    "version",
    "gossip_id",
    "created",
    "metadata",
    "context",
    "files",
    "continuation",
];
const META_KEYS: [&str; 4] = ["topic", "source_ai", "created_by", "user_id"];
const CONTEXT_KEYS: [&str; 3] = ["summary", "key_points", "open_questions"];
const FILE_KEYS: [&str; 5] = ["name", "type", "size", "encoding", "data"];
const B64: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
const MIME_TYPES: [(&str, &str); 19] = [
    (".txt", "text/plain"),
    (".pdf", "application/pdf"),
    (".json", "application/json"),
    (".png", "image/png"),
    (".jpg", "image/jpeg"),
    (".jpeg", "image/jpeg"),
    (".gif", "image/gif"),
    (".csv", "text/csv"),
    (".md", "text/markdown"),
    (".py", "text/x-python"),
    (".rs", "text/x-rust"),
    (".js", "text/javascript"),
    (".html", "text/html"),
    (".xml", "text/xml"),
    (".zip", "application/zip"),
    (".doc", "application/msword"),
    (
        ".docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    (".xls", "application/vnd.ms-excel"),
    (
        ".xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
];

pub fn sep() -> String {
    "\u{2550}".repeat(63)
}

/// What went wrong; policy::exit_policy turns it into the exit code.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    Ok = 0,
    Usage = 1,
    Read = 2,
    Invalid = 3,
    Attach = 4,
    Extract = 5,
    Write = 6,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct GossipError {
    pub message: String,
    pub kind: Kind,
}

impl GossipError {
    pub fn new(message: impl Into<String>, kind: Kind) -> Self {
        GossipError {
            message: message.into(),
            kind,
        }
    }
    fn invalid(message: impl Into<String>) -> Self {
        GossipError::new(message, Kind::Invalid)
    }
}

impl fmt::Display for GossipError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for GossipError {}

type R<T> = Result<T, GossipError>;

/// The decisions. The default runs the Rust tables in policy.rs.
pub trait Decider {
    fn escape(&self, line_class: u32) -> u32 {
        policy::escape_policy(line_class)
    }
    fn name(&self, flags: &[u32; 7]) -> u32 {
        policy::name_policy(flags)
    }
    fn entry(&self, flags: &[u32; 8]) -> u32 {
        policy::entry_policy(flags)
    }
}

pub struct NativeDecider;
impl Decider for NativeDecider {}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Attachment {
    pub name: String,
    #[serde(rename = "type")]
    pub mime: String,
    pub size: u64,
    pub encoding: String,
    pub data: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Metadata {
    pub topic: String,
    pub source_ai: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub created_by: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub user_id: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Context {
    pub summary: String,
    pub key_points: Vec<String>,
    pub open_questions: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Record {
    pub version: String,
    pub gossip_id: String,
    pub created: String,
    pub metadata: Metadata,
    pub context: Context,
    pub files: Vec<Attachment>,
    pub continuation: String,
}

// ── helpers ─────────────────────────────────────────────────────────────────────────────────

/// A safe, short form of a string for messages (control characters escaped).
pub fn show(value: &str) -> String {
    let mut out = String::new();
    let mut count = 0;
    for ch in value.chars() {
        count += 1;
        if count > 40 {
            continue;
        }
        let o = ch as u32;
        if o < 0x20 || (0x7f..=0x9f).contains(&o) {
            out.push_str(&format!("\\u{:04x}", o));
        } else {
            out.push(ch);
        }
    }
    if count > 40 {
        out.push('\u{2026}');
    }
    out
}

fn has_control(value: &str, multiline: bool) -> bool {
    value.chars().any(|ch| {
        let o = ch as u32;
        o == 0x7f || (o < 0x20 && !(multiline && (ch == '\n' || ch == '\t')))
    })
}

fn b64_index(c: u8) -> Option<u8> {
    B64.iter().position(|&b| b == c).map(|p| p as u8)
}

fn b64_ok(s: &str) -> bool {
    let b = s.as_bytes();
    if b.len() % 4 != 0 {
        return false;
    }
    if b.is_empty() {
        return true;
    }
    let pad = if s.ends_with("==") {
        2
    } else if s.ends_with('=') {
        1
    } else {
        0
    };
    let body = &b[..b.len() - pad];
    if body.iter().any(|&c| b64_index(c).is_none()) {
        return false;
    }
    let last = b64_index(body[body.len() - 1]).unwrap_or(0);
    if pad == 1 && last & 0b11 != 0 {
        return false;
    }
    if pad == 2 && last & 0b1111 != 0 {
        return false;
    }
    true
}

fn b64_len(s: &str) -> u64 {
    if s.is_empty() {
        return 0;
    }
    let pad = if s.ends_with("==") {
        2
    } else if s.ends_with('=') {
        1
    } else {
        0
    };
    (s.len() / 4 * 3 - pad) as u64
}

pub fn b64_encode(data: &[u8]) -> String {
    let mut out = String::with_capacity(data.len().div_ceil(3) * 4);
    for chunk in data.chunks(3) {
        let n = match chunk.len() {
            3 => (u32::from(chunk[0]) << 16) | (u32::from(chunk[1]) << 8) | u32::from(chunk[2]),
            2 => (u32::from(chunk[0]) << 16) | (u32::from(chunk[1]) << 8),
            _ => u32::from(chunk[0]) << 16,
        };
        out.push(B64[(n >> 18) as usize & 63] as char);
        out.push(B64[(n >> 12) as usize & 63] as char);
        out.push(if chunk.len() > 1 {
            B64[(n >> 6) as usize & 63] as char
        } else {
            '='
        });
        out.push(if chunk.len() > 2 {
            B64[n as usize & 63] as char
        } else {
            '='
        });
    }
    out
}

/// Decode data that already passed b64_ok.
pub fn b64_decode(s: &str) -> Vec<u8> {
    let mut out = Vec::with_capacity(s.len() / 4 * 3);
    for chunk in s.as_bytes().chunks(4) {
        let vals: Vec<u32> = chunk
            .iter()
            .map(|&c| u32::from(b64_index(c).unwrap_or(0)))
            .collect();
        let n = (vals[0] << 18) | (vals[1] << 12) | (vals[2] << 6) | vals[3];
        out.push((n >> 16) as u8);
        if chunk[2] != b'=' {
            out.push((n >> 8) as u8);
        }
        if chunk[3] != b'=' {
            out.push(n as u8);
        }
    }
    out
}

/// The size as a whole number from 0 to 2^53 - 1, or None.
fn size_value(v: &Value) -> Option<u64> {
    match v {
        Value::Number(n) => {
            if let Some(u) = n.as_u64() {
                (u <= MAX_SAFE_INT).then_some(u)
            } else if n.as_i64().is_some() {
                None
            } else {
                let f = n.as_f64()?;
                (f.fract() == 0.0 && f >= 0.0 && f <= MAX_SAFE_INT as f64).then_some(f as u64)
            }
        }
        _ => None,
    }
}

pub fn line_class(line: &str) -> u32 {
    if line.starts_with('\\') {
        1
    } else if line.starts_with('#') {
        2
    } else if line.starts_with('\u{2550}') {
        3
    } else {
        0
    }
}

fn id_ok(s: &str) -> bool {
    let n = s.chars().count();
    (1..=128).contains(&n)
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b':' | b'-'))
}

fn created_ok(s: &str) -> bool {
    let b = s.as_bytes();
    let d = |i: usize| b.get(i).is_some_and(|c| c.is_ascii_digit());
    let num = |i: usize, n: usize| -> Option<u32> {
        let mut v = 0;
        for k in 0..n {
            if !d(i + k) {
                return None;
            }
            v = v * 10 + u32::from(b[i + k] - b'0');
        }
        Some(v)
    };
    let at = |i: usize, c: u8| b.get(i) == Some(&c);
    if num(0, 4).is_none()
        || !at(4, b'-')
        || !at(7, b'-')
        || !at(10, b'T')
        || !at(13, b':')
        || !at(16, b':')
    {
        return false;
    }
    let ok_range = |v: Option<u32>, lo: u32, hi: u32| v.is_some_and(|x| (lo..=hi).contains(&x));
    if !ok_range(num(5, 2), 1, 12)
        || !ok_range(num(8, 2), 1, 31)
        || !ok_range(num(11, 2), 0, 23)
        || !ok_range(num(14, 2), 0, 59)
        || !ok_range(num(17, 2), 0, 59)
    {
        return false;
    }
    let mut i = 19;
    if at(i, b'.') {
        let mut n = 0;
        i += 1;
        while d(i) {
            i += 1;
            n += 1;
        }
        if !(1..=9).contains(&n) {
            return false;
        }
    }
    if at(i, b'Z') {
        return i + 1 == b.len();
    }
    if at(i, b'+') || at(i, b'-') {
        return ok_range(num(i + 1, 2), 0, 23)
            && at(i + 3, b':')
            && ok_range(num(i + 4, 2), 0, 59)
            && i + 6 == b.len();
    }
    false
}

fn first_unknown(obj: &Map<String, Value>, allowed: &[&str]) -> Option<String> {
    // serde_json's Map is sorted by key (code point order), like the other editions' sort
    obj.keys().find(|k| !allowed.contains(&k.as_str())).cloned()
}

fn check_line(
    obj: &Map<String, Value>,
    key: &str,
    path: &str,
    required: bool,
) -> R<Option<String>> {
    let Some(v) = obj.get(key) else {
        if required {
            return Err(GossipError::invalid(format!("missing field '{}'", path)));
        }
        return Ok(None);
    };
    let Value::String(s) = v else {
        return Err(GossipError::invalid(format!(
            "field '{}' must be a string",
            path
        )));
    };
    if s.is_empty() {
        return Err(GossipError::invalid(format!(
            "field '{}' must not be empty",
            path
        )));
    }
    if has_control(s, false) {
        return Err(GossipError::invalid(format!(
            "field '{}' must be one line without control characters",
            path
        )));
    }
    Ok(Some(s.clone()))
}

fn check_block(v: &Value, path: &str, allow_empty: bool) -> R<String> {
    let Value::String(s) = v else {
        return Err(GossipError::invalid(format!(
            "field '{}' must be a string",
            path
        )));
    };
    if s.is_empty() && !allow_empty {
        return Err(GossipError::invalid(format!(
            "field '{}' must not be empty",
            path
        )));
    }
    if has_control(s, true) {
        return Err(GossipError::invalid(format!(
            "field '{}' contains a control character (only line breaks and tabs are allowed)",
            path
        )));
    }
    Ok(s.clone())
}

fn check_list(obj: &Map<String, Value>, key: &str, path: &str) -> R<Vec<String>> {
    let Some(v) = obj.get(key) else {
        return Ok(Vec::new());
    };
    let Value::Array(items) = v else {
        return Err(GossipError::invalid(format!(
            "field '{}' must be a list",
            path
        )));
    };
    items
        .iter()
        .enumerate()
        .map(|(i, item)| check_block(item, &format!("{}[{}]", path, i), false))
        .collect()
}

fn entry_flags(d: &dyn Decider, e: &Value, seen: &[String]) -> [u32; 8] {
    let Value::Object(m) = e else {
        return [1, 0, 0, 0, 0, 0, 0, 0];
    };
    let keys = FILE_KEYS.iter().any(|k| !m.contains_key(*k))
        || m.keys().any(|k| !FILE_KEYS.contains(&k.as_str()));
    if keys {
        return [0, 1, 0, 0, 0, 0, 0, 0];
    }
    let name_flags = match &m["name"] {
        Value::String(n) => [
            0,
            u32::from(n.is_empty()),
            u32::from(n.len() > 255),
            u32::from(n.contains('/') || n.contains('\\')),
            u32::from(n == "." || n == ".."),
            u32::from(has_control(n, false)),
            u32::from(seen.contains(n)),
        ],
        _ => [1, 0, 0, 0, 0, 0, 0],
    };
    let name_code = d.name(&name_flags);
    let bad_type = match &m["type"] {
        Value::String(t) => u32::from(has_control(t, false)),
        _ => 1,
    };
    let size = size_value(&m["size"]);
    let bad_size = u32::from(size.is_none());
    let bad_enc = u32::from(m["encoding"] != Value::String("base64".into()));
    let data = m["data"].as_str();
    let bad_b64 = u32::from(!data.is_some_and(b64_ok));
    let mismatch = match (size, data) {
        (Some(sz), Some(dt)) if bad_b64 == 0 => u32::from(b64_len(dt) != sz),
        _ => 0,
    };
    [
        0, 0, name_code, bad_type, bad_size, bad_enc, bad_b64, mismatch,
    ]
}

fn entry_message(code: u32, e: &Value, i: usize) -> String {
    let p = format!("files[{}]", i);
    let empty = Map::new();
    let m = e.as_object().unwrap_or(&empty);
    match code {
        1 => format!("field '{}' must be an object", p),
        2 => {
            for k in FILE_KEYS {
                if !m.contains_key(k) {
                    return format!("missing field '{}.{}'", p, k);
                }
            }
            let extra = first_unknown(m, &FILE_KEYS).unwrap_or_default();
            format!("unknown field '{}.{}'", p, show(&extra))
        }
        11 => format!("field '{}.name' must be a string", p),
        12 => format!("field '{}.name' must not be empty", p),
        13 => format!("field '{}.name' must be at most 255 bytes", p),
        14 => format!(
            "field '{}.name' must be a plain file name without / or \\",
            p
        ),
        15 => format!("field '{}.name' must not be . or ..", p),
        16 => format!("field '{}.name' must not contain control characters", p),
        17 => format!(
            "duplicate attachment name '{}'",
            show(m.get("name").and_then(|v| v.as_str()).unwrap_or(""))
        ),
        20 => format!("field '{}.type' must be a one-line string", p),
        21 => format!(
            "field '{}.size' must be a whole number from 0 to {}",
            p, MAX_SAFE_INT
        ),
        22 => format!("field '{}.encoding' must be \"base64\"", p),
        23 => format!(
            "field '{}.data' must be standard base64 (A-Z a-z 0-9 + / with = padding)",
            p
        ),
        24 => format!(
            "field '{}.size' says {} bytes but the data holds {} bytes",
            p,
            m.get("size").and_then(size_value).unwrap_or(0),
            b64_len(m.get("data").and_then(|v| v.as_str()).unwrap_or(""))
        ),
        _ => format!("field '{}' is not valid", p),
    }
}

/// Check a parsed record and return it. The first problem wins, in the shared order.
pub fn validate_record(d: &dyn Decider, raw: &Value) -> R<Record> {
    let Value::Object(top) = raw else {
        return Err(GossipError::invalid(
            "expected a JSON object at the top level",
        ));
    };
    if let Some(u) = first_unknown(top, &TOP_KEYS) {
        return Err(GossipError::invalid(format!(
            "unknown field '{}'",
            show(&u)
        )));
    }
    let version = match top.get("version") {
        None => return Err(GossipError::invalid("missing field 'version'")),
        Some(Value::String(v)) if v == "1.0" || v == "1.1" => v.clone(),
        Some(_) => {
            return Err(GossipError::invalid(
                "field 'version' must be \"1.0\" or \"1.1\"",
            ))
        }
    };
    let gossip_id = match top.get("gossip_id") {
        None => return Err(GossipError::invalid("missing field 'gossip_id'")),
        Some(Value::String(v)) => v.clone(),
        Some(_) => return Err(GossipError::invalid("field 'gossip_id' must be a string")),
    };
    if !id_ok(&gossip_id) {
        return Err(GossipError::invalid(
            "field 'gossip_id' must be 1-128 characters from A-Z a-z 0-9 _ . : -",
        ));
    }
    let created = match top.get("created") {
        None => return Err(GossipError::invalid("missing field 'created'")),
        Some(Value::String(v)) => v.clone(),
        Some(_) => return Err(GossipError::invalid("field 'created' must be a string")),
    };
    if !created_ok(&created) {
        return Err(GossipError::invalid(
            "field 'created' must be an ISO 8601 time with a time zone, like 2026-12-17T04:23:42Z",
        ));
    }
    let meta = match top.get("metadata") {
        None => return Err(GossipError::invalid("missing field 'metadata'")),
        Some(Value::Object(m)) => m,
        Some(_) => return Err(GossipError::invalid("field 'metadata' must be an object")),
    };
    if let Some(u) = first_unknown(meta, &META_KEYS) {
        return Err(GossipError::invalid(format!(
            "unknown field 'metadata.{}'",
            show(&u)
        )));
    }
    let topic = check_line(meta, "topic", "metadata.topic", true)?.unwrap_or_default();
    let source_ai = check_line(meta, "source_ai", "metadata.source_ai", true)?.unwrap_or_default();
    let created_by = check_line(meta, "created_by", "metadata.created_by", false)?;
    let user_id = check_line(meta, "user_id", "metadata.user_id", false)?;
    let ctx = match top.get("context") {
        None => return Err(GossipError::invalid("missing field 'context'")),
        Some(Value::Object(m)) => m,
        Some(_) => return Err(GossipError::invalid("field 'context' must be an object")),
    };
    if let Some(u) = first_unknown(ctx, &CONTEXT_KEYS) {
        return Err(GossipError::invalid(format!(
            "unknown field 'context.{}'",
            show(&u)
        )));
    }
    let summary = match ctx.get("summary") {
        None => return Err(GossipError::invalid("missing field 'context.summary'")),
        Some(v) => check_block(v, "context.summary", false)?,
    };
    let key_points = check_list(ctx, "key_points", "context.key_points")?;
    let open_questions = check_list(ctx, "open_questions", "context.open_questions")?;
    let mut files = Vec::new();
    if let Some(fv) = top.get("files") {
        let Value::Array(entries) = fv else {
            return Err(GossipError::invalid("field 'files' must be a list"));
        };
        let mut seen: Vec<String> = Vec::new();
        for (i, e) in entries.iter().enumerate() {
            let code = d.entry(&entry_flags(d, e, &seen));
            if code != 0 {
                return Err(GossipError::invalid(entry_message(code, e, i)));
            }
            let name = e["name"].as_str().unwrap_or_default().to_string();
            seen.push(name.clone());
            files.push(Attachment {
                name,
                mime: e["type"].as_str().unwrap_or_default().to_string(),
                size: size_value(&e["size"]).unwrap_or(0),
                encoding: "base64".into(),
                data: e["data"].as_str().unwrap_or_default().to_string(),
            });
        }
    }
    let continuation = match top.get("continuation") {
        None => String::new(),
        Some(v) => check_block(v, "continuation", true)?,
    };
    Ok(Record {
        version,
        gossip_id,
        created,
        metadata: Metadata {
            topic,
            source_ai,
            created_by,
            user_id,
        },
        context: Context {
            summary,
            key_points,
            open_questions,
        },
        files,
        continuation,
    })
}

fn record_to_value(rec: &Record) -> Value {
    serde_json::to_value(rec).unwrap_or(Value::Null)
}

// ── JSON ────────────────────────────────────────────────────────────────────────────────────

pub fn parse_json_text(d: &dyn Decider, text: &str) -> R<Record> {
    let raw: Value = serde_json::from_str(text)
        .map_err(|_| GossipError::invalid("the file is not valid JSON"))?;
    validate_record(d, &raw)
}

/// Canonical JSON: two-space indent, fixed key order, trailing newline.
pub fn render_json(rec: &Record) -> String {
    let mut out = rec.clone();
    out.version = FORMAT_VERSION.to_string();
    let mut s = serde_json::to_string_pretty(&out).unwrap_or_default();
    s.push('\n');
    s
}

// ── text layout ─────────────────────────────────────────────────────────────────────────────

fn block_lines(d: &dyn Decider, text: &str) -> Vec<String> {
    text.split('\n')
        .map(|l| {
            if d.escape(line_class(l)) != 0 {
                format!("\\{}", l)
            } else {
                l.to_string()
            }
        })
        .collect()
}

fn bullet_lines(items: &[String]) -> Vec<String> {
    let mut out = Vec::new();
    for item in items {
        for (i, part) in item.split('\n').enumerate() {
            out.push(if i == 0 {
                format!("\u{2022} {}", part)
            } else {
                format!("  {}", part)
            });
        }
    }
    out
}

pub fn render_text_with(d: &dyn Decider, rec: &Record, include_data: bool) -> String {
    let s = sep();
    let m = &rec.metadata;
    let mut lines: Vec<String> = vec![
        format!("# GOSSIP [ID: {}]", rec.gossip_id),
        s.clone(),
        TEXT_TITLE.into(),
        TEXT_FORMAT_LINE.into(),
        s.clone(),
        String::new(),
        format!("**Topic:** {}", m.topic),
        format!("**Source AI:** {}", m.source_ai),
        format!("**Created:** {}", rec.created),
    ];
    if let Some(cb) = &m.created_by {
        lines.push(format!("**Created by:** {}", cb));
    }
    if let Some(u) = &m.user_id {
        lines.push(format!("**User ID:** {}", u));
    }
    let section = |lines: &mut Vec<String>, header: &str, content: Vec<String>| {
        lines.extend([String::new(), s.clone(), header.to_string(), String::new()]);
        lines.extend(content);
    };
    section(&mut lines, H_CONTEXT, block_lines(d, &rec.context.summary));
    section(
        &mut lines,
        H_KEY_POINTS,
        bullet_lines(&rec.context.key_points),
    );
    section(
        &mut lines,
        H_QUESTIONS,
        bullet_lines(&rec.context.open_questions),
    );
    if !rec.files.is_empty() {
        let list = rec
            .files
            .iter()
            .map(|f| {
                let t = if f.mime.is_empty() {
                    "unknown type"
                } else {
                    &f.mime
                };
                format!("\u{2022} {} ({}, {} bytes)", f.name, t, f.size)
            })
            .collect();
        section(&mut lines, H_FILES, list);
    }
    if !rec.continuation.is_empty() {
        section(&mut lines, H_CONTINUE, block_lines(d, &rec.continuation));
    }
    section(
        &mut lines,
        H_INSTRUCTIONS,
        INSTRUCTIONS.iter().map(|x| x.to_string()).collect(),
    );
    if include_data && !rec.files.is_empty() {
        let mut data = vec![DATA_NOTE.to_string()];
        for f in &rec.files {
            data.push(String::new());
            data.push(format!("name: {}", f.name));
            data.push(format!("type: {}", f.mime));
            data.push(format!("size: {}", f.size));
            data.push("data:".into());
            let bytes = f.data.as_bytes();
            for chunk in bytes.chunks(B64_LINE) {
                data.push(String::from_utf8_lossy(chunk).into_owned());
            }
        }
        section(&mut lines, H_DATA, data);
    }
    lines.push(String::new());
    lines.push(s);
    let mut out = lines.join("\n");
    out.push('\n');
    out
}

pub fn render_text(rec: &Record, include_data: bool) -> String {
    render_text_with(&NativeDecider, rec, include_data)
}

fn tfail<T>(n: usize, message: impl fmt::Display) -> R<T> {
    Err(GossipError::invalid(format!("line {}: {}", n, message)))
}

fn field_after(line: &str, prefix: &str) -> Option<String> {
    if line == prefix {
        return Some(String::new());
    }
    line.strip_prefix(prefix)
        .and_then(|rest| rest.strip_prefix(' '))
        .map(|rest| rest.to_string())
}

fn size_text_value(s: &str) -> Value {
    let canonical = !s.is_empty()
        && s.len() <= 16
        && s.bytes().all(|b| b.is_ascii_digit())
        && (s == "0" || !s.starts_with('0'));
    match s.parse::<u64>() {
        Ok(n) if canonical => Value::from(n),
        _ => Value::String(s.to_string()),
    }
}

pub fn parse_text(d: &dyn Decider, text: &str) -> R<Record> {
    let s = sep();
    let normalized = text.replace("\r\n", "\n");
    let mut lines: Vec<&str> = normalized.split('\n').collect();
    if lines.last() == Some(&"") {
        lines.pop();
    }
    let first = lines.first().copied().unwrap_or("");
    if !(first.starts_with("# GOSSIP [ID: ") && first.ends_with(']')) {
        return tfail(1, "expected '# GOSSIP [ID: ...]'");
    }
    let gid = first["# GOSSIP [ID: ".len()..first.len() - 1].to_string();
    if lines.len() > 3 && lines[3] == LEGACY_TITLE {
        return tfail(
            4,
            "this is a Gossip 1.0 text file; convert it with the Python edition",
        );
    }
    for (idx, want) in [
        (1usize, s.as_str()),
        (2, TEXT_TITLE),
        (3, TEXT_FORMAT_LINE),
        (4, s.as_str()),
        (5, ""),
    ] {
        if idx >= lines.len() || lines[idx] != want {
            if want.is_empty() {
                return tfail(idx + 1, "expected an empty line");
            }
            return tfail(idx + 1, format!("expected '{}'", want));
        }
    }
    let mut meta: Vec<(&str, String)> = Vec::new();
    let mut p = 6;
    for (key, label, required) in [
        ("topic", "**Topic:**", true),
        ("source_ai", "**Source AI:**", true),
        ("created", "**Created:**", true),
        ("created_by", "**Created by:**", false),
        ("user_id", "**User ID:**", false),
    ] {
        let value = if p < lines.len() {
            field_after(lines[p], label)
        } else {
            None
        };
        match value {
            None => {
                if required {
                    return tfail(p + 1, format!("expected '{} ...'", label));
                }
            }
            Some(v) => {
                meta.push((key, v));
                p += 1;
            }
        }
    }
    if p >= lines.len() || !lines[p].is_empty() {
        return tfail(p + 1, "expected an empty line");
    }
    p += 1;
    let mut sections: Vec<(&str, Vec<&str>, usize)> = Vec::new();
    let mut last_rank: i32 = -1;
    loop {
        if p >= lines.len() || lines[p] != s {
            return tfail(p + 1, "expected a line of 63 '\u{2550}' characters");
        }
        if p == lines.len() - 1 {
            break;
        }
        let header = lines[p + 1];
        let Some(rank) = SECTION_ORDER.iter().position(|h| *h == header) else {
            return tfail(p + 2, format!("unknown section '{}'", show(header)));
        };
        if rank as i32 <= last_rank {
            return tfail(
                p + 2,
                format!("section '{}' is out of order or repeated", header),
            );
        }
        last_rank = rank as i32;
        if p + 2 >= lines.len() || !lines[p + 2].is_empty() {
            return tfail(p + 3, "expected an empty line");
        }
        let mut q = p + 3;
        while q < lines.len() && lines[q] != s {
            q += 1;
        }
        if q >= lines.len() {
            return tfail(
                p + 2,
                format!(
                    "section '{}' does not end with a line of 63 '\u{2550}' characters",
                    header
                ),
            );
        }
        if q < p + 4 || !lines[q - 1].is_empty() {
            return tfail(q, "expected an empty line before the next section");
        }
        sections.push((SECTION_ORDER[rank], lines[p + 3..q - 1].to_vec(), p + 4));
        p = q;
    }
    let get = |h: &str| sections.iter().find(|(name, _, _)| *name == h);
    let Some((_, ctx_lines, _)) = get(H_CONTEXT) else {
        return Err(GossipError::invalid(
            "the text has no '## CONVERSATION CONTEXT' section",
        ));
    };
    let unblock = |content: &[&str]| -> String {
        content
            .iter()
            .map(|l| l.strip_prefix('\\').unwrap_or(l))
            .collect::<Vec<_>>()
            .join("\n")
    };
    let unbullet = |h: &str| -> R<Vec<String>> {
        let mut items: Vec<String> = Vec::new();
        if let Some((_, content, start)) = get(h) {
            for (k, l) in content.iter().enumerate() {
                if let Some(rest) = l.strip_prefix("\u{2022} ") {
                    items.push(rest.to_string());
                } else if l.starts_with("  ") && !items.is_empty() {
                    let last = items.len() - 1;
                    items[last].push('\n');
                    items[last].push_str(&l[2..]);
                } else {
                    return tfail(
                        start + k,
                        "expected a list item starting with '\u{2022} ' or a continuation line starting with two spaces",
                    );
                }
            }
        }
        Ok(items)
    };
    let summary = unblock(ctx_lines);
    let key_points = unbullet(H_KEY_POINTS)?;
    let open_questions = unbullet(H_QUESTIONS)?;
    let mut files: Vec<Value> = Vec::new();
    if let Some((_, content, start)) = get(H_DATA) {
        let start = *start;
        if content.first() != Some(&DATA_NOTE) {
            return tfail(start, "expected the attachment data note");
        }
        let mut k = 1;
        while k < content.len() {
            if !content[k].is_empty() {
                return tfail(start + k, "expected an empty line");
            }
            k += 1;
            let mut entry: Vec<String> = Vec::new();
            for key in ["name", "type", "size"] {
                let v = if k < content.len() {
                    field_after(content[k], &format!("{}:", key))
                } else {
                    None
                };
                match v {
                    None => return tfail(start + k, format!("expected '{}: ...'", key)),
                    Some(v) => entry.push(v),
                }
                k += 1;
            }
            if k >= content.len() || content[k] != "data:" {
                return tfail(start + k, "expected 'data:'");
            }
            k += 1;
            let mut data = String::new();
            while k < content.len() && !content[k].is_empty() {
                data.push_str(content[k]);
                k += 1;
            }
            let mut obj = Map::new();
            obj.insert("name".into(), Value::String(entry[0].clone()));
            obj.insert("type".into(), Value::String(entry[1].clone()));
            obj.insert("size".into(), size_text_value(&entry[2]));
            obj.insert("encoding".into(), Value::String("base64".into()));
            obj.insert("data".into(), Value::String(data));
            files.push(Value::Object(obj));
        }
    } else if get(H_FILES).is_some() {
        return Err(GossipError::invalid(
            "the text lists attachments but has no '## ATTACHMENT DATA' section, so they cannot be restored (load the .gossip JSON file instead)",
        ));
    }
    let continuation = get(H_CONTINUE)
        .map(|(_, c, _)| unblock(c))
        .unwrap_or_default();
    let mut meta_obj = Map::new();
    let mut created = String::new();
    for (k, v) in meta {
        if k == "created" {
            created = v;
        } else {
            meta_obj.insert(k.to_string(), Value::String(v));
        }
    }
    let mut ctx = Map::new();
    ctx.insert("summary".into(), Value::String(summary));
    ctx.insert(
        "key_points".into(),
        Value::Array(key_points.into_iter().map(Value::String).collect()),
    );
    ctx.insert(
        "open_questions".into(),
        Value::Array(open_questions.into_iter().map(Value::String).collect()),
    );
    let mut raw = Map::new();
    raw.insert("version".into(), Value::String(FORMAT_VERSION.into()));
    raw.insert("gossip_id".into(), Value::String(gid));
    raw.insert("created".into(), Value::String(created));
    raw.insert("metadata".into(), Value::Object(meta_obj));
    raw.insert("context".into(), Value::Object(ctx));
    raw.insert("files".into(), Value::Array(files));
    raw.insert("continuation".into(), Value::String(continuation));
    validate_record(d, &Value::Object(raw))
}

/// Parse a whole file (JSON or the text layout) into a checked record.
pub fn parse_bytes_with(d: &dyn Decider, data: &[u8]) -> R<Record> {
    if data.len() as u64 > MAX_FILE_BYTES {
        return Err(GossipError::invalid("the file is larger than 64 MiB"));
    }
    let text = std::str::from_utf8(data)
        .map_err(|_| GossipError::invalid("the file is not valid UTF-8 text"))?;
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    let stripped = text.trim_start_matches([' ', '\t', '\r', '\n']);
    if stripped.starts_with('{') || stripped.starts_with('[') {
        return parse_json_text(d, text);
    }
    if text.starts_with("# GOSSIP [ID:") {
        return parse_text(d, text);
    }
    if stripped.is_empty() {
        return Err(GossipError::invalid("the file is empty"));
    }
    Err(GossipError::invalid(
        "not a Gossip file (expected Gossip JSON or the Gossip text layout)",
    ))
}

pub fn parse_bytes(data: &[u8]) -> R<Record> {
    parse_bytes_with(&NativeDecider, data)
}

pub fn target_note(target: &str) -> Option<&'static str> {
    match target {
        "universal" => Some(""),
        "claude" => Some("[Note for Claude: this context comes from another AI conversation. Continue it with the same depth and care.]"),
        "chatgpt" => Some("[Note for ChatGPT: this context comes from another AI conversation. Continue it with the same level of detail.]"),
        "gemini" => Some("[Note for Gemini: this context comes from another AI conversation. Continue from where it left off.]"),
        "grok" => Some("[Note for Grok: this context comes from another AI conversation. Keep the same depth and pick up where it left off.]"),
        _ => None,
    }
}

pub fn resume_prompt(rec: &Record, target: &str) -> R<String> {
    let Some(note) = target_note(target) else {
        return Err(GossipError::new(
            format!(
                "unknown target AI '{}' (choose from {})",
                show(target),
                TARGETS.join(", ")
            ),
            Kind::Usage,
        ));
    };
    let mut out = render_text(rec, false);
    if !note.is_empty() {
        out.push('\n');
        out.push_str(note);
        out.push('\n');
    }
    Ok(out)
}

pub fn stats(rec: &Record) -> Vec<(&'static str, String)> {
    vec![
        ("gossip_id", rec.gossip_id.clone()),
        ("topic", rec.metadata.topic.clone()),
        ("source_ai", rec.metadata.source_ai.clone()),
        ("created", rec.created.clone()),
        ("format_version", rec.version.clone()),
        ("key_points", rec.context.key_points.len().to_string()),
        (
            "open_questions",
            rec.context.open_questions.len().to_string(),
        ),
        ("attachments", rec.files.len().to_string()),
        (
            "attachment_bytes",
            rec.files.iter().map(|f| f.size).sum::<u64>().to_string(),
        ),
        ("json_bytes", render_json(rec).len().to_string()),
        ("text_bytes", render_text(rec, true).len().to_string()),
    ]
}

pub fn mime_type(name: &str) -> &'static str {
    match name.rfind('.') {
        Some(dot) if dot > 0 => {
            let ext = name[dot..].to_ascii_lowercase();
            MIME_TYPES
                .iter()
                .find(|(e, _)| *e == ext)
                .map(|(_, t)| *t)
                .unwrap_or("application/octet-stream")
        }
        _ => "application/octet-stream",
    }
}

/// out_dir/name, written the same way as the other editions (no path normalization).
pub fn extract_destination(name: &str, out_dir: &str) -> String {
    if out_dir == "." {
        name.to_string()
    } else if out_dir.ends_with('/') {
        format!("{}{}", out_dir, name)
    } else {
        format!("{}/{}", out_dir, name)
    }
}

impl Record {
    /// A new record with a random id and the current time.
    pub fn new(topic: &str, summary: &str, source_ai: &str) -> Record {
        Record {
            version: FORMAT_VERSION.into(),
            gossip_id: new_id(),
            created: now_iso(),
            metadata: Metadata {
                topic: topic.into(),
                source_ai: source_ai.into(),
                created_by: Some(CREATED_BY.into()),
                user_id: None,
            },
            context: Context {
                summary: summary.into(),
                key_points: Vec::new(),
                open_questions: Vec::new(),
            },
            files: Vec::new(),
            continuation: String::new(),
        }
    }

    /// Check the record as it stands (the same rules as loading a file).
    pub fn validate(&self) -> R<Record> {
        validate_record(&NativeDecider, &record_to_value(self))
    }

    /// Attach bytes under a name; the record is re-checked and the attachment removed on failure.
    pub fn add_attachment(&mut self, name: &str, bytes: &[u8]) -> R<()> {
        self.files.push(Attachment {
            name: name.into(),
            mime: mime_type(name).into(),
            size: bytes.len() as u64,
            encoding: "base64".into(),
            data: b64_encode(bytes),
        });
        if let Err(e) = self.validate() {
            self.files.pop();
            return Err(e);
        }
        Ok(())
    }
}

pub fn new_id() -> String {
    let mut bytes = [0u8; 6];
    let filled = std::fs::File::open("/dev/urandom")
        .and_then(|mut f| std::io::Read::read_exact(&mut f, &mut bytes))
        .is_ok();
    if !filled {
        let t = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let mixed = t ^ (u128::from(std::process::id()) << 64);
        for (i, b) in bytes.iter_mut().enumerate() {
            *b = (mixed >> (i * 8)) as u8;
        }
    }
    let hex: String = bytes.iter().fold(String::new(), |mut acc, b| {
        acc.push_str(&format!("{:02x}", b));
        acc
    });
    format!("gossip_{}", hex)
}

/// The current UTC time as 2026-12-17T04:23:42.317Z.
pub fn now_iso() -> String {
    let d = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default();
    let secs = d.as_secs() as i64;
    let ms = d.subsec_millis();
    let days = secs.div_euclid(86_400);
    let rem = secs.rem_euclid(86_400);
    // days since 1970-01-01 to a civil date (Howard Hinnant's algorithm)
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let mut y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    if month <= 2 {
        y += 1;
    }
    format!(
        "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}.{:03}Z",
        y,
        month,
        day,
        rem / 3600,
        (rem % 3600) / 60,
        rem % 60,
        ms
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample() -> Record {
        let mut r = Record::new(
            "Test topic",
            "Line one\n## looks like a header\n\\back\n\u{2550}\u{2550}",
            "grok",
        );
        r.gossip_id = "gossip_test".into();
        r.created = "2026-12-17T04:23:42.317Z".into();
        r.context.key_points = vec!["a, b".into(), "two\nlines".into()];
        r.context.open_questions = vec!["why?".into()];
        r.continuation = "next\n# step".into();
        r
    }

    #[test]
    fn json_round_trip() {
        let r = sample();
        let text = render_json(&r);
        let back = parse_bytes(text.as_bytes()).unwrap();
        assert_eq!(back, r);
        assert_eq!(render_json(&back), text);
    }

    #[test]
    fn text_round_trip_with_attachment() {
        let mut r = sample();
        let bytes: Vec<u8> = (0..=255).collect();
        r.add_attachment("all.bin", &bytes).unwrap();
        let text = render_text(&r, true);
        let back = parse_bytes(text.as_bytes()).unwrap();
        assert_eq!(back, r);
        assert_eq!(b64_decode(&back.files[0].data), bytes);
    }

    #[test]
    fn base64_matches_std_vectors() {
        for (raw, enc) in [
            ("", ""),
            ("f", "Zg=="),
            ("fo", "Zm8="),
            ("foo", "Zm9v"),
            ("foobar", "Zm9vYmFy"),
        ] {
            assert_eq!(b64_encode(raw.as_bytes()), enc);
            assert!(b64_ok(enc));
            assert_eq!(b64_decode(enc), raw.as_bytes());
        }
        assert!(!b64_ok("Zh=="));
        assert!(!b64_ok("Zg="));
        assert!(!b64_ok("Z g="));
    }

    #[test]
    fn rejects_traversal_names() {
        let mut r = sample();
        for bad in ["../x", "a/b", "a\\b", "..", ".", ""] {
            let e = r.add_attachment(bad, b"x").unwrap_err();
            assert_eq!(e.kind, Kind::Invalid, "{}", bad);
        }
        assert!(r.files.is_empty());
    }

    #[test]
    fn created_rules() {
        for ok in [
            "2026-12-17T04:23:42Z",
            "2026-12-17T04:23:42.1Z",
            "2026-12-17T04:23:42.123456789+05:30",
        ] {
            assert!(created_ok(ok), "{}", ok);
        }
        for bad in [
            "2026-12-17T04:23:42",
            "2026-13-17T04:23:42Z",
            "2026-12-17 04:23:42Z",
            "2026-12-17T04:23:42.Z",
            "2026-12-17T04:23:42.1234567890Z",
        ] {
            assert!(!created_ok(bad), "{}", bad);
        }
    }

    #[test]
    fn now_iso_is_valid() {
        assert!(created_ok(&now_iso()));
        assert!(id_ok(&new_id()));
    }

    #[test]
    fn policies() {
        assert_eq!(policy::name_policy(&[0, 0, 0, 1, 1, 0, 0]), 4);
        assert_eq!(policy::entry_policy(&[0, 0, 9, 1, 0, 0, 0, 0]), 18);
        assert_eq!(policy::extract_policy(1, 1, 1), 2);
        assert_eq!(policy::exit_policy(3), 4);
        assert_eq!(policy::policy_table().len(), 256 + 128 + 1280 + 8 + 256);
    }
}
