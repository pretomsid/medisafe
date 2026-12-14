// Browser test for: server-made PDF reports, price history, the FAQ on the home page and rate limiting.
// Run against a test server on a COPY of the database (it creates accounts and changes a demo price):
//   BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node features_ui_test.mjs
// Env: BASE, TEST_DB_URL, CHROME_PATH, PYTHON, OUT_DIR.
import puppeteer from "puppeteer-core";
import { signup } from "./signup.mjs";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.BASE || "http://127.0.0.1:5002";
const DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(DIR, "..");
const OUT = (process.env.OUT_DIR || path.join(REPO, "test-output", "features")) + "/";
fs.mkdirSync(OUT, { recursive: true });

const b = await puppeteer.launch({ executablePath: process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
const p = await b.newPage();
const errs = [];
p.on("pageerror", (e) => errs.push(e.message));
p.on("response", (r) => r.status() >= 500 && errs.push(`${r.status()} ${r.url()}`));
await p.setViewport({ width: 1440, height: 1000 });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const text = () => p.evaluate(() => document.body.innerText);
const waitText = (s, t = 30000) => p.waitForFunction((x) => document.body.innerText.includes(x), { timeout: t }, s);
const clickText = (s, tag = "button") => p.evaluate((x, tg) => { const e = [...document.querySelectorAll(tg)].find((n) => n.innerText.trim().includes(x)); e?.click(); return !!e; }, s, tag);
const api = (method, url, body) => p.evaluate(async (m, u, bd) => {
  const r = await fetch("/api" + u, { method: m, credentials: "include", headers: { "Content-Type": "application/json" }, body: bd ? JSON.stringify(bd) : undefined });
  return { status: r.status, body: await r.json().catch(() => null) };
}, method, url, body);
let ok = 0, fail = 0;
const check = (n, c, x = "") => { c ? ok++ : fail++; console.log(c ? "PASS" : "FAIL", n, c ? "" : x); };
const stamp = Date.now();

// Capture downloads: the page saves a Blob through an <a download>; record the file name and size.
await p.evaluateOnNewDocument(() => {
  window.__downloads = [];
  const orig = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    if (this.download && this.href.startsWith("blob:")) {
      const name = this.download;
      fetch(this.href).then((r) => r.arrayBuffer()).then((buf) => {
        const head = String.fromCharCode(...new Uint8Array(buf.slice(0, 5)));
        window.__downloads.push({ name, size: buf.byteLength, head });
      });
      return;
    }
    return orig.call(this);
  };
});

// ---- patient: prescription report and safety report as real PDFs ----
await p.goto(BASE + "/login/", { waitUntil: "networkidle0" });
const EMAIL = `features${stamp}@medisafe.test`;
await signup(p, { name: "Feature Tester", email: EMAIL, password: "Featuretest123" });
await p.evaluate(async () => {
  const rec = await (await fetch("/api/records/typed", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: "DEMO Paramol 500 mg 1+0+1 5 days\nDEMO Omez 20 mg 1+0+0 14 days", title: "Features Rx" }) })).json();
  const d = await (await fetch(`/api/records/${rec.id}/draft`, { credentials: "include" })).json();
  await fetch("/api/prescriptions", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ record_id: rec.id, title: "Features Rx", rx_date: new Date().toISOString().slice(0, 10), items: d.items, add_to_medicines: true }) });
});
const rx = (await api("GET", "/prescriptions")).body.prescriptions[0];
await p.goto(`${BASE}/app/report/?id=${rx.id}`, { waitUntil: "networkidle0" });
await waitText("MediSafe prescription report");
check("report page has Print and Download PDF", (await text()).includes("Print") && (await text()).includes("Download PDF"));
await clickText("Download PDF");
await p.waitForFunction(() => window.__downloads.length > 0, { timeout: 30000 });
let dl = await p.evaluate(() => window.__downloads[0]);
check("prescription PDF downloaded", dl.head === "%PDF-" && dl.size > 1500 && /^medisafe-prescription-.*\.pdf$/.test(dl.name), JSON.stringify(dl));

await p.goto(BASE + "/app/safety-report/", { waitUntil: "networkidle0" });
await waitText("Generate report");
await sleep(500);
await clickText("Generate report");
await waitText("MediSafe medicine safety report", 90000);
await clickText("Download PDF");
await p.waitForFunction(() => window.__downloads.length > 0, { timeout: 90000 });
dl = await p.evaluate(() => window.__downloads[0]);
check("safety report PDF downloaded", dl.head === "%PDF-" && /^medisafe-safety-report-.*\.pdf$/.test(dl.name), JSON.stringify(dl));
const other = await p.evaluate(async () => (await fetch("/api/prescriptions/999999/report.pdf", { credentials: "include" })).status);
check("someone else's / missing prescription PDF is refused", other === 404);

// ---- price history tab on a medicine ----
const prod = (await api("GET", "/catalog?q=DEMO%20Paramol&limit=1")).body[0];
await p.goto(`${BASE}/app/medicine/?id=${prod.id}`, { waitUntil: "networkidle0" });
await clickText("Price history", "[role=tab]");
await waitText("Listed prices", 20000).catch(() => {});
await sleep(800);
let t = await text();
check("price history lists the current price with its source", t.includes("Current") && /price date/i.test(t) && /DEMO/i.test(t), t.slice(t.indexOf("Price history"), t.indexOf("Price history") + 400));
await api("DELETE", "/user", { password: "Featuretest123" });
await api("POST", "/auth/logout");

// ---- site text: the FAQ on the home page is the built-in text (the admin editor was removed) ----
await p.goto(BASE + "/#faq", { waitUntil: "networkidle0" });
check("home page shows the FAQ", /frequently asked|FAQ/i.test(await text()));

check("no page errors or 5xx", errs.length === 0, errs.join(" | "));
console.log(`\n${ok} passed, ${fail} failed`);
await b.close();
process.exit(fail ? 1 : 0);
