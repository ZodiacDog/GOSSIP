// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
// Gossip · contributor: Korg (AI assistant)
// Loads Gossip.html in headless Chrome and runs its GossipCore on every file in a manifest.
//   node parity_dump.mjs manifest.json out.json      (CHROME_PATH: default /usr/bin/google-chrome)
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import puppeteer from "puppeteer-core";

const here = path.dirname(fileURLToPath(import.meta.url));
const page_url = pathToFileURL(path.join(here, "..", "..", "Gossip.html")).href;
const [manifestPath, outPath] = process.argv.slice(2);
const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
const browser = await puppeteer.launch({
  executablePath: process.env.CHROME_PATH || "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox"],
});
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
await page.goto(page_url);
const out = {};
for (const item of manifest) {
  const b64 = fs.readFileSync(item.path).toString("base64");
  out[item.id] = await page.evaluate((b64) => {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    try {
      const rec = GossipCore.parseBytes(bytes);
      return {
        json: GossipCore.renderJson(rec),
        text: GossipCore.renderText(rec, true),
        resume: GossipCore.resumePrompt(rec, "claude"),
        info: GossipCore.stats(rec).map((kv) => kv[0] + ": " + kv[1] + "\n").join(""),
      };
    } catch (e) {
      return { error: e && e.message !== undefined ? e.message : String(e), kind: e && e.kind };
    }
  }, b64);
}
await browser.close();
fs.writeFileSync(outPath, JSON.stringify(out));
if (errors.length) {
  console.error("page errors: " + errors.join("; "));
  process.exit(1);
}
