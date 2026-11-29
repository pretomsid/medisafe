// Bangla UI check: switches the site to বাংলা and visits the public, patient and admin pages. For each page it
// lists English text that is still showing (not in the dictionary), checks for page/console errors, and that
// switching back to English restores the original text. Medicine content (translate="no") is ignored.
// Run against a test server on a COPY of the database (it creates accounts):
//   BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node bangla_ui_test.mjs
// Env: BASE, TEST_DB_URL, CHROME_PATH, PYTHON, OUT_DIR, STRICT=1 (fail on any leftover English).
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";

const BASE = process.env.BASE || "http://127.0.0.1:5002";
const DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(DIR, "..");
const OUT = (process.env.OUT_DIR || path.join(REPO, "test-output", "bangla")) + "/";
fs.mkdirSync(OUT, { recursive: true });

const b = await puppeteer.launch({ executablePath: process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
const p = await b.newPage();
const errs = [];
p.on("pageerror", (e) => errs.push(e.message));
p.on("console", (m) => m.type() === "error" && !/Failed to load resource/.test(m.text()) && errs.push("console: " + m.text().slice(0, 200)));
await p.setViewport({ width: 1440, height: 1000 });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const api = (method, url, body) => p.evaluate(async (m, u, bd) => {
  const r = await fetch("/api" + u, { method: m, credentials: "include", headers: { "Content-Type": "application/json" }, body: bd ? JSON.stringify(bd) : undefined });
  return { status: r.status, body: await r.json().catch(() => null) };
}, method, url, body);
let ok = 0, fail = 0;
const check = (n, c, x = "") => { c ? ok++ : fail++; console.log(c ? "PASS" : "FAIL", n, c ? "" : x); };
const leftovers = {};

// English words left on screen (ignoring brand names, units, codes and medicine content)
const ALLOW = /^(MediSafe|DEMO|PDF|CSV|JPG|PNG|MB|AI|API|DDInter|OpenFDA|FDA|U\.S\.|RxNav|NIH|DailyMed|BNF|DGDA|OCRia-nano-1|OCRia-1|LlamaIndex|LlamaParse|Gemini|BMI|ml|gm|mg|kg|cm|English|AM|PM|Tk|ID|OK|UTF-8|Admin|NSAIDs|SMTP)$/;
const scan = () => p.evaluate(() => {
  const out = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const el = n.parentElement;
    if (!el || el.closest('[translate="no"], script, style, textarea, code, pre, input, [hidden]')) continue;
    const s = (n.nodeValue || "").trim();
    if (!/[A-Za-z]{3,}/.test(s)) continue;
    const st = getComputedStyle(el);
    if (st.display === "none" || st.visibility === "hidden") continue;
    out.push(s.slice(0, 120));
  }
  return [...new Set(out)];
});
async function visit(url, label) {
  await p.goto(BASE + url, { waitUntil: "networkidle0" });
  await sleep(900);
  const left = (await scan()).filter((s) => !s.split(/[\s·,:;()/]+/).filter((t) => /[A-Za-z]{3,}/.test(t)).every((t) => ALLOW.test(t)));
  leftovers[label] = left;
  const bn = await p.evaluate(() => (document.body.innerText.match(/[\u0980-\u09FF]/g) || []).length);
  check(`${label}: shown in Bangla`, bn > 30, `only ${bn} Bangla characters`);
  await p.screenshot({ path: OUT + label.replace(/\W+/g, "-").toLowerCase() + ".png", fullPage: false });
}

// ---- switch to Bangla with the top-bar button ----
await p.goto(BASE + "/", { waitUntil: "networkidle0" });
const english = await p.evaluate(() => document.querySelector("h1")?.innerText);
const clicked = await p.evaluate(() => { const e = [...document.querySelectorAll("button")].find((n) => n.innerText.includes("বাংলা")); e?.click(); return !!e; });
check("top bar has the বাংলা button", clicked);
await sleep(800);
check("html lang is bn", (await p.evaluate(() => document.documentElement.lang)) === "bn");
const heading = await p.evaluate(() => document.querySelector("h1")?.innerText);
check("home heading switched to Bangla", /[\u0980-\u09FF]/.test(heading || ""), heading);

for (const [u, l] of [["/", "Home"], ["/features/", "Features"], ["/how-it-works/", "How it works"], ["/about/", "About"], ["/login/", "Log in"], ["/register/", "Register"], ["/forgot-password/", "Forgot password"]]) await visit(u, l);

// ---- patient ----
const stamp = Date.now();
const EMAIL = `bangla${stamp}@medisafe.test`;
await api("POST", "/auth/register", { name: "Bangla Tester", email: EMAIL, password: "Banglatest123" });
await p.evaluate(async () => {
  const rec = await (await fetch("/api/records/typed", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: "DEMO Paramol 500 mg 1+0+1 5 days\nDEMO Omez 20 mg 1+0+0 14 days", title: "Bangla Rx" }) })).json();
  const d = await (await fetch(`/api/records/${rec.id}/draft`, { credentials: "include" })).json();
  await fetch("/api/prescriptions", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ record_id: rec.id, title: "Bangla Rx", rx_date: new Date().toISOString().slice(0, 10), items: d.items, add_to_medicines: true }) });
});
const rx = (await api("GET", "/prescriptions")).body.prescriptions[0];
const prod = (await api("GET", "/catalog?q=DEMO&limit=1")).body[0];
for (const [u, l] of [
  ["/app/", "Dashboard"], ["/app/upload/", "Upload"], ["/app/prescriptions/", "Prescriptions"], [`/app/prescriptions/view/?id=${rx.id}`, "Prescription detail"],
  ["/app/medicines/", "My medicines"], ["/app/search/?q=DEMO", "Search"], [`/app/medicine/?id=${prod.id}`, "Medicine detail"],
  ["/app/check-interaction/", "Check interaction"], ["/app/prices/", "Prices"], [`/app/compare-brands/?id=${prod.id}`, "Alternative medicine"],
  ["/app/compare-prescriptions/", "Compare prescriptions"], ["/app/interactions/", "Interactions"], ["/app/safety-report/", "Safety report"],
  ["/app/schedule/", "Schedule"], ["/app/reminders/", "Reminders"], ["/app/notifications/", "Notifications"], ["/app/history/", "History"],
  ["/app/assistant/", "Assistant"], ["/app/profile/", "Profile"], ["/app/settings/", "Settings"], [`/app/report/?id=${rx.id}`, "Prescription report"],
]) await visit(u, l);

// interaction check results in Bangla
await p.goto(BASE + "/app/interactions/", { waitUntil: "networkidle0" });
await sleep(600);
await p.evaluate(() => [...document.querySelectorAll("button")].find((n) => n.innerText.includes("মিথস্ক্রিয়া যাচাই করুন"))?.click());
await p.waitForFunction(() => document.body.innerText.includes("জোড়া যাচাই করা হয়েছে"), { timeout: 60000 }).then(() => check("interaction results in Bangla", true), () => check("interaction results in Bangla", false));
leftovers["Interaction results"] = (await scan()).filter((s) => !ALLOW.test(s));
await p.screenshot({ path: OUT + "interaction-results.png", fullPage: true });

// mobile menu
await p.setViewport({ width: 390, height: 844, isMobile: true });
await visit("/app/", "Dashboard (mobile)");
check("no horizontal overflow on mobile in Bangla", (await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)) <= 2);
await p.setViewport({ width: 1440, height: 1000 });

// ---- switch back to English: the original text returns ----
await p.goto(BASE + "/app/", { waitUntil: "networkidle0" });
await p.evaluate(() => [...document.querySelectorAll("button")].find((n) => n.innerText.trim() === "English")?.click());
await sleep(800);
const t = await p.evaluate(() => document.body.innerText);
check("English restored after switching back", t.includes("Today's medicine schedule") && !/আজকের ওষুধের সময়সূচি/.test(t));
await api("DELETE", "/user", { password: "Banglatest123" });

// ---- admin (in Bangla) ----
await p.evaluate(() => localStorage.setItem("medisafe.lang", "bn"));
const ADMIN = `banglaadmin${stamp}@medisafe.test`;
await api("POST", "/auth/register", { name: "Bangla Admin", email: ADMIN, password: "Banglatest123" });
execFileSync(process.env.PYTHON || `${REPO}/backend/.venv/Scripts/python.exe`, ["-m", "flask", "--app", "run", "create-admin", ADMIN],
  { cwd: `${REPO}/backend`, env: { ...process.env, DATABASE_URL: process.env.TEST_DB_URL } });
for (const [u, l] of [["/admin/", "Admin overview"], ["/admin/medicines/", "Admin medicines"], ["/admin/generics/", "Admin generics"],
  ["/admin/import/", "Admin import"], ["/admin/interactions/", "Admin interactions"], ["/admin/safety/", "Admin doses & food"],
  ["/admin/users/", "Admin users"], ["/admin/reports/", "Admin reports"], ["/admin/sources/", "Admin sources"],
  ["/admin/content/", "Admin site text"], ["/admin/data-review/", "Admin data review"], ["/admin/activity/", "Admin audit log"]]) await visit(u, l);
await p.evaluate(() => localStorage.removeItem("medisafe.lang"));

fs.writeFileSync(OUT + "leftover-english.json", JSON.stringify(leftovers, null, 2));
const total = Object.values(leftovers).reduce((n, l) => n + l.length, 0);
console.log(`\nEnglish text still showing: ${total} strings (see ${OUT}leftover-english.json)`);
if (process.env.STRICT) check("no leftover English", total === 0);
check("no page or console errors", errs.length === 0, errs.slice(0, 5).join(" | "));
console.log(`\n${ok} passed, ${fail} failed`);
await b.close();
process.exit(fail ? 1 : 0);
