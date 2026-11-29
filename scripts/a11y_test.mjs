// Accessibility check (WCAG 2.1 A + AA rules, axe-core) on the public, patient and admin pages, plus a keyboard check.
// Run against a test server on a COPY of the database (it creates accounts):
//   BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node a11y_test.mjs
// Env: BASE, TEST_DB_URL (for the create-admin CLI step), CHROME_PATH, PYTHON, OUT_DIR.
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";

const BASE = process.env.BASE || "http://127.0.0.1:5002";
const DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(DIR, "..");
const OUT = (process.env.OUT_DIR || path.join(REPO, "test-output", "a11y")) + "/";
fs.mkdirSync(OUT, { recursive: true });
const AXE = fs.readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

const b = await puppeteer.launch({ executablePath: process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
const p = await b.newPage();
await p.setViewport({ width: 1366, height: 900 });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const api = (method, url, body) => p.evaluate(async (m, u, bd) => {
  const r = await fetch("/api" + u, { method: m, credentials: "include", headers: { "Content-Type": "application/json" }, body: bd ? JSON.stringify(bd) : undefined });
  return { status: r.status, body: await r.json().catch(() => null) };
}, method, url, body);

let ok = 0, fail = 0;
const report = [];
const check = (n, c, x = "") => { c ? ok++ : fail++; console.log(c ? "PASS" : "FAIL", n, c ? "" : x); };

async function audit(url, label) {
  await p.goto(BASE + url, { waitUntil: "networkidle0" });
  await sleep(700);
  await p.evaluate(AXE);
  const res = await p.evaluate(async () => {
    // eslint-disable-next-line no-undef
    const r = await axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] }, resultTypes: ["violations"] });
    return r.violations.map((v) => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.slice(0, 5).map((n) => ({ target: n.target.join(" "), summary: n.failureSummary })) , count: v.nodes.length }));
  });
  report.push({ page: label, url, violations: res });
  fs.writeFileSync(OUT + "a11y-report.json", JSON.stringify(report, null, 2));
  check(`${label} (${url}): no WCAG A/AA violations`, res.length === 0,
    res.map((v) => `\n    [${v.impact}] ${v.id} x${v.count}: ${v.help}\n      ${v.nodes.map((n) => n.target).join("\n      ")}`).join(""));
}

// ---- public pages ----
for (const [u, l] of [["/", "Home"], ["/features/", "Features"], ["/how-it-works/", "How it works"], ["/about/", "About"], ["/login/", "Log in"], ["/register/", "Register"]]) await audit(u, l);

// ---- patient pages ----
const stamp = Date.now();
const EMAIL = `a11y${stamp}@medisafe.test`;
await api("POST", "/auth/register", { name: "A11y Tester", email: EMAIL, password: "A11ytest123" });
await p.evaluate(async () => {
  const rec = await (await fetch("/api/records/typed", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: "DEMO Paramol 500 mg 1+0+1 5 days", title: "A11y Rx" }) })).json();
  const d = await (await fetch(`/api/records/${rec.id}/draft`, { credentials: "include" })).json();
  await fetch("/api/prescriptions", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ record_id: rec.id, title: "A11y Rx", rx_date: new Date().toISOString().slice(0, 10), items: d.items, add_to_medicines: true }) });
});
const rx = (await api("GET", "/prescriptions")).body.prescriptions[0];
const prod = (await api("GET", "/catalog?q=DEMO&limit=1")).body[0];
for (const [u, l] of [
  ["/app/", "Dashboard"], ["/app/upload/", "Upload"], ["/app/prescriptions/", "Prescriptions"], [`/app/prescriptions/view/?id=${rx.id}`, "Prescription detail"],
  ["/app/medicines/", "My medicines"], ["/app/search/", "Search"], ["/app/check-interaction/", "Check interaction"], [`/app/medicine/?id=${prod.id}`, "Medicine detail"],
  ["/app/prices/", "Prices"], ["/app/interactions/", "Interactions"], ["/app/safety-report/", "Safety report"],
  ["/app/schedule/", "Schedule"], ["/app/reminders/", "Reminders"], ["/app/history/", "History"], ["/app/profile/", "Profile"],
  ["/app/settings/", "Settings"], [`/app/report/?id=${rx.id}`, "Prescription report"],
]) await audit(u, l);

// keyboard: the first Tab reaches the skip link or a visible focus ring
await p.goto(BASE + "/app/", { waitUntil: "networkidle0" });
await p.keyboard.press("Tab");
const focus = await p.evaluate(() => {
  const e = document.activeElement;
  if (!e || e === document.body) return null;
  const s = getComputedStyle(e);
  return { tag: e.tagName, text: (e.innerText || e.getAttribute("aria-label") || "").trim().slice(0, 40), ring: s.outlineStyle !== "none" || s.boxShadow !== "none" };
});
check("first Tab focuses a visible element", !!focus && focus.ring, JSON.stringify(focus));
await api("DELETE", "/user", { password: "A11ytest123" });
await api("POST", "/auth/logout");

// ---- admin pages ----
const ADMIN = `a11yadmin${stamp}@medisafe.test`;
await api("POST", "/auth/register", { name: "A11y Admin", email: ADMIN, password: "A11ytest123" });
execFileSync(process.env.PYTHON || `${REPO}/backend/.venv/Scripts/python.exe`, ["-m", "flask", "--app", "run", "create-admin", ADMIN],
  { cwd: `${REPO}/backend`, env: { ...process.env, DATABASE_URL: process.env.TEST_DB_URL } });
for (const [u, l] of [["/admin/", "Admin overview"], ["/admin/medicines/", "Admin medicines"], ["/admin/safety/", "Admin doses & food"],
  ["/admin/content/", "Admin site text"], ["/admin/data-review/", "Admin data review"], ["/admin/users/", "Admin users"], ["/admin/activity/", "Admin audit log"]]) await audit(u, l);

fs.writeFileSync(OUT + "a11y-report.json", JSON.stringify(report, null, 2));
console.log(`\n${ok} passed, ${fail} failed (details: ${OUT}a11y-report.json)`);
await b.close();
process.exit(fail ? 1 : 0);
