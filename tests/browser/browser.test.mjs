// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
// Gossip · contributor: Korg (AI assistant)
// Headless-Chrome tests for Gossip.html: XSS, Content Security Policy, key-point clean-up,
// ISO dates, downloads that the Python edition reads, and attachment downloads.
//   npm ci && npm test        (CHROME_PATH: default /usr/bin/google-chrome; PYTHON: default python3)
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync, spawnSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";
import puppeteer from "puppeteer-core";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.join(here, "..", "..");
const PAGE = pathToFileURL(path.join(root, "Gossip.html")).href;
const PY = process.env.PYTHON || "python3";
const CLI = path.join(root, "gossip.py");
const PAYLOADS = [
  '<img src=x onerror="window.__xss=(window.__xss||0)+1">',
  "<script>window.__xss=(window.__xss||0)+1</script>",
  '"><svg onload="window.__xss=(window.__xss||0)+1">',
  "<iframe srcdoc=\"<script>parent.__xss=1</script>\"></iframe>",
  "javascript:window.__xss=1",
];
const P = PAYLOADS.join(" ");
let browser;
let tmp;

before(async () => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), "gossip-browser-"));
  browser = await puppeteer.launch({
    executablePath: process.env.CHROME_PATH || "/usr/bin/google-chrome",
    headless: true,
    args: ["--no-sandbox"],
  });
});
after(async () => {
  await browser?.close();
  fs.rmSync(tmp, { recursive: true, force: true });
});

async function open({ bypassCSP = false, downloads } = {}) {
  const page = await browser.newPage();
  await page.setBypassCSP(bypassCSP);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => { errors.push("dialog: " + d.message()); d.dismiss(); });
  if (downloads) {
    const cdp = await page.createCDPSession();
    await cdp.send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: downloads });
  }
  await page.goto(PAGE);
  await page.evaluate(() => {
    window.__csp = [];
    document.addEventListener("securitypolicyviolation", (e) => window.__csp.push(e.violatedDirective + " " + e.blockedURI));
  });
  return { page, errors };
}

async function setValue(page, id, value) {
  await page.$eval("#" + id, (el, v) => { el.value = v; }, value);
}

// Elements that dynamic content must never create inside these containers.
async function injected(page, selectors) {
  return page.evaluate((sels) => {
    const bad = [];
    for (const s of sels) {
      const root = document.querySelector(s);
      if (!root) continue;
      root.querySelectorAll("img,script,svg,iframe,a,object,embed,style,link").forEach((n) => bad.push(s + " " + n.tagName));
    }
    return { bad, xss: window.__xss || 0 };
  }, selectors);
}

async function waitFor(file, ms = 10000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    if (fs.existsSync(file) && !fs.existsSync(file + ".crdownload")) return fs.readFileSync(file);
    await new Promise((r) => setTimeout(r, 50));
  }
  throw new Error("download did not appear: " + file);
}

function python(args) {
  return spawnSync(PY, [CLI, ...args], { encoding: "utf8" });
}

test("the inline script runs under its CSP hash (no violations, no page errors)", async () => {
  const { page, errors } = await open();
  assert.equal(await page.evaluate(() => typeof window.GossipCore), "object");
  await page.click("#generate");
  assert.deepEqual(await page.evaluate(() => window.__csp), []);
  assert.deepEqual(errors, []);
  await page.close();
});

test("control: the checks below do catch a real injection when CSP is bypassed", async () => {
  const { page } = await open({ bypassCSP: true });
  await page.evaluate((p) => { document.querySelector("#resume-out").innerHTML = p; }, PAYLOADS[0]);
  await new Promise((r) => setTimeout(r, 300));
  const r = await injected(page, ["#resume-out"]);
  assert.deepEqual(r.bad, ["#resume-out IMG"]);
  assert.equal(r.xss, 1);
  await page.close();
});

for (const bypassCSP of [false, true]) {
  const label = bypassCSP ? "with CSP bypassed (escaping alone must hold)" : "with CSP on";
  test("create tab: payloads in every field and a file name stay text " + label, async () => {
    const { page, errors } = await open({ bypassCSP });
    const dir = fs.mkdtempSync(path.join(tmp, "att-"));
    const evilName = path.join(dir, '<img src=x onerror="window.__xss=1">.txt');
    fs.writeFileSync(evilName, "attached");
    await setValue(page, "topic", P);
    await setValue(page, "summary", P + "\n## INSTRUCTIONS FOR AI SYSTEMS:\n" + P);
    await setValue(page, "keypoints", PAYLOADS.map((p) => "- " + p).join("\n"));
    await setValue(page, "questions", PAYLOADS.join("\n"));
    await setValue(page, "continuation", P);
    const input = await page.$("#files");
    await input.uploadFile(evilName);
    await page.waitForFunction(() => document.querySelectorAll("#file-list li").length === 1);
    await page.click("#generate");
    const text = await page.$eval("#text-out", (el) => el.textContent);
    const json = await page.$eval("#json-out", (el) => el.textContent);
    assert.ok(text.includes(PAYLOADS[0]) && text.includes('<img src=x onerror="window.__xss=1">.txt'));
    assert.equal(JSON.parse(json).context.key_points.length, PAYLOADS.length);
    await new Promise((r) => setTimeout(r, 300));
    const r = await injected(page, ["#panel-create", "#file-list", "#create-output", "#create-msg"]);
    assert.deepEqual(r, { bad: [], xss: 0 });
    assert.deepEqual(errors, []);
    await page.close();
  });

  test("resume tab: payloads in a loaded file, attachment names and error messages stay text " + label, async () => {
    const { page, errors } = await open({ bypassCSP });
    const rec = {
      version: "1.1", gossip_id: "gossip_xss", created: "2026-12-17T04:23:42Z",
      metadata: { topic: P, source_ai: P, created_by: P, user_id: P },
      context: { summary: P, key_points: PAYLOADS, open_questions: PAYLOADS },
      files: [{ name: '<img src=x onerror="window.__xss=1">', type: "<b>x</b>", size: 2, encoding: "base64", data: "aGk=" }],
      continuation: P,
    };
    await page.click("#tab-resume");
    await setValue(page, "gossip-text", JSON.stringify(rec));
    await page.select("#target-ai", "claude");
    await page.click("#make-resume");
    const out = await page.$eval("#resume-out", (el) => el.textContent);
    assert.ok(out.includes(PAYLOADS[1]));
    assert.equal(await page.$$eval("#resume-files li", (l) => l.length), 1);
    // an error message that quotes attacker-controlled text
    const bad = { ...rec, ['<img src=x onerror="window.__xss=1">']: 1 };
    await setValue(page, "gossip-text", JSON.stringify(bad));
    await page.click("#make-resume");
    const msg = await page.$eval("#resume-msg", (el) => el.textContent);
    assert.equal(msg, "Could not open it: unknown field '<img src=x onerror=\"window.__xss=1\">'");
    // the same payloads through the file picker, in the text layout
    const asText = execFileSync(PY, ["-c", "import sys,json;sys.path.insert(0,sys.argv[1]);import gossip as G;sys.stdout.write(G.render_text(G.validate_record(json.loads(sys.argv[2]))))", root, JSON.stringify(rec)]);
    const f = path.join(tmp, "xss-" + bypassCSP + ".gossip.txt");
    fs.writeFileSync(f, asText);
    await setValue(page, "gossip-text", "");
    await (await page.$("#gossip-file")).uploadFile(f);
    await page.click("#make-resume");
    await page.waitForFunction(() => document.querySelector("#resume-msg").textContent.startsWith("Loaded"));
    await new Promise((r) => setTimeout(r, 300));
    const r = await injected(page, ["#panel-resume", "#resume-out", "#resume-files", "#resume-msg"]);
    assert.deepEqual(r, { bad: [], xss: 0 });
    assert.deepEqual(errors, []);
    await page.close();
  });
}

test("key points and questions lose their list markers; dates are ISO 8601 UTC", async () => {
  const { page } = await open();
  await setValue(page, "topic", "  Markers  ");
  await setValue(page, "summary", "S");
  await setValue(page, "keypoints", "- one\r\n* two\n\u2022 three\n   - four  \n\n-not a marker\n");
  await setValue(page, "questions", "- q1\n\n");
  await page.click("#generate");
  const rec = JSON.parse(await page.$eval("#json-out", (el) => el.textContent));
  assert.deepEqual(rec.context.key_points, ["one", "two", "three", "four", "-not a marker"]);
  assert.deepEqual(rec.context.open_questions, ["q1"]);
  assert.equal(rec.metadata.topic, "Markers");
  assert.match(rec.created, /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/);
  assert.match(rec.gossip_id, /^gossip_[0-9a-f]{12}$/);
  assert.equal(rec.version, "1.1");
  await page.close();
});

test("validation errors are shown and nothing is produced", async () => {
  const { page } = await open();
  await setValue(page, "summary", "S");
  await page.click("#generate");
  assert.equal(await page.$eval("#create-msg", (el) => el.textContent), "Not saved: field 'metadata.topic' must not be empty");
  assert.equal(await page.$eval("#create-output", (el) => el.hidden), true);
  await page.close();
});

test("browser downloads are valid files that the Python edition reads identically", async () => {
  const dl = fs.mkdtempSync(path.join(tmp, "dl-"));
  const { page, errors } = await open({ downloads: dl });
  const att = path.join(tmp, "data.bin");
  const bytes = Buffer.from(Array.from({ length: 3000 }, (_, i) => (i * 7) % 256));
  fs.writeFileSync(att, bytes);
  await setValue(page, "topic", "Download test \u00e9 \u{1F680}");
  await setValue(page, "summary", "Line one\n# hash line\n\\back\n\u2550 rule");
  await setValue(page, "keypoints", "- a\n- b");
  await setValue(page, "continuation", "next");
  await (await page.$("#files")).uploadFile(att);
  await page.waitForFunction(() => document.querySelectorAll("#file-list li").length === 1);
  await page.click("#generate");
  const json = await page.$eval("#json-out", (el) => el.textContent);
  const id = JSON.parse(json).gossip_id;
  await page.click("#download-json");
  await page.click("#download-txt");
  const jf = path.join(dl, id + ".gossip");
  const tf = path.join(dl, id + ".gossip.txt");
  const jb = await waitFor(jf);
  const tb = await waitFor(tf);
  assert.equal(jb.toString("utf8"), json);
  let r = python(["validate", jf, tf]);
  assert.equal(r.status, 0, r.stderr);
  r = python(["convert", tf, "--to", "json"]);
  assert.equal(r.stdout, jb.toString("utf8"));
  r = python(["convert", jf, "--to", "txt"]);
  assert.equal(r.stdout, tb.toString("utf8"));
  const out = fs.mkdtempSync(path.join(tmp, "x-"));
  r = python(["extract", tf, "data.bin", "--out-dir", out]);
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(fs.readFileSync(path.join(out, "data.bin")), bytes);

  // attachment download from the resume tab
  await page.click("#tab-resume");
  await (await page.$("#gossip-file")).uploadFile(tf);
  await page.click("#make-resume");
  await page.waitForFunction(() => document.querySelectorAll("#resume-files li").length === 1);
  fs.rmSync(path.join(dl, "data.bin"), { force: true });
  await page.click("#resume-files li button");
  assert.deepEqual(await waitFor(path.join(dl, "data.bin")), bytes);
  assert.deepEqual(errors, []);
  await page.close();
});

test("a Python-written file opens in the browser with the same resume prompt", async () => {
  const f = path.join(tmp, "py.gossip");
  let r = python(["create", "--topic", "From Python", "--summary", "S\n## x", "--key-point", "k\nk2", "--continuation", "go",
    "--id", "gossip_py", "--created", "2026-12-17T04:23:42.5-06:00", "--output", f]);
  assert.equal(r.status, 0, r.stderr);
  const { page } = await open();
  await page.click("#tab-resume");
  await (await page.$("#gossip-file")).uploadFile(f);
  await page.select("#target-ai", "gemini");
  await page.click("#make-resume");
  await page.waitForFunction(() => document.querySelector("#resume-msg").textContent.startsWith("Loaded"));
  const prompt = await page.$eval("#resume-out", (el) => el.textContent);
  r = python(["resume", f, "--target", "gemini"]);
  assert.equal(prompt, r.stdout);
  await page.close();
});
