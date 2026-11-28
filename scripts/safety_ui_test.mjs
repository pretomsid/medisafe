// Browser test for the safety checks added in P1: admin "Doses & food" page, total daily dose and food records
// in the interaction checker / safety report, and the food section on Medicine information.
// Run against a test server on a COPY of the database (it creates accounts and safety records):
//   BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node safety_ui_test.mjs
// Env: BASE, TEST_DB_URL (for the create-admin CLI step), CHROME_PATH, PYTHON, OUT_DIR.
// The limit and food values typed here are test values (labelled as such), not medical data.
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";

const BASE = process.env.BASE || "http://127.0.0.1:5002";
const DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(DIR, "..");
const OUT = (process.env.OUT_DIR || path.join(REPO, "test-output", "safety")) + "/";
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
async function typeInto(label, value) {
  const h = await p.evaluateHandle((l) => {
    const lab = [...document.querySelectorAll("label")].find((n) => n.innerText.trim().startsWith(l));
    return lab?.htmlFor ? document.getElementById(lab.htmlFor) : lab?.querySelector("input,textarea,select") ?? lab?.parentElement?.querySelector("input,textarea,select");
  }, label);
  const el = h.asElement();
  if (!el) throw new Error("no field " + label);
  await el.click({ clickCount: 3 });
  await el.type(String(value));
}
let ok = 0, fail = 0;
const check = (n, c, x = "") => { c ? ok++ : fail++; console.log(c ? "PASS" : "FAIL", n, c ? "" : x); };
const stamp = Date.now();

// ---- admin adds a maximum daily dose through the page, a food record through the API ----
await p.goto(BASE + "/login/", { waitUntil: "networkidle0" });
const ADMIN = `safetyadmin${stamp}@medisafe.test`;
await api("POST", "/auth/register", { name: "Safety Admin", email: ADMIN, password: "Safetytest123" });
execFileSync(process.env.PYTHON || `${REPO}/backend/.venv/Scripts/python.exe`, ["-m", "flask", "--app", "run", "create-admin", ADMIN],
  { cwd: `${REPO}/backend`, env: { ...process.env, DATABASE_URL: process.env.TEST_DB_URL } });

await p.goto(BASE + "/admin/", { waitUntil: "networkidle0" });
await clickText("Safety data");
await sleep(300);
check("admin menu has Doses & food", await clickText("Doses & food", "a"));
await waitText("Daily dose limits and food interactions");
await clickText("Add limit");
await waitText("Maximum per day (mg)");
await typeInto("Ingredient", "Paracetamol");
await typeInto("Maximum per day", "1000");
await typeInto("Source", "Browser test value");
await clickText("Save");
await waitText("Browser test value");
check("limit added and listed", (await text()).includes("1,000 mg"));
await clickText("Add limit");
await waitText("Maximum per day (mg)");
await typeInto("Ingredient", "paracetamol");
await typeInto("Maximum per day", "500");
await typeInto("Source", "x");
await clickText("Save");
await waitText("already exists");
check("second limit for the same ingredient refused", true);
await clickText("Cancel");
const food = await api("POST", "/admin/food", { ingredient: "Omeprazole", food: "Test drink", severity: "moderate",
  advice: "Browser test advice", source: "Browser test source" });
check("food record created", food.status === 201);
await clickText("Food and drink", "[role=tab]");
await waitText("Browser test advice");
check("food tab lists the record", true);
await p.screenshot({ path: OUT + "admin-safety.png", fullPage: true });
await api("POST", "/auth/logout");

// ---- patient: prescription whose paracetamol total exceeds the test limit ----
const EMAIL = `safety${stamp}@medisafe.test`;
await api("POST", "/auth/register", { name: "Safety Tester", email: EMAIL, password: "Safetytest123" });
await p.evaluate(async () => {
  const rec = await (await fetch("/api/records/typed", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: "DEMO Paramol 500 mg 1+1+1 5 days\nDEMO Omez 20 mg 1+0+0 14 days", title: "Safety Rx" }) })).json();
  const d = await (await fetch(`/api/records/${rec.id}/draft`, { credentials: "include" })).json();
  await fetch("/api/prescriptions", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ record_id: rec.id, title: "Safety Rx", rx_date: new Date().toISOString().slice(0, 10), items: d.items, add_to_medicines: true }) });
});

await p.goto(BASE + "/app/safety-report/", { waitUntil: "networkidle0" });
await waitText("Generate report");
await sleep(500);
await clickText("Generate report");
await waitText("MediSafe medicine safety report", 90000);
let t = await text();
check("report shows the total daily dose section", t.includes("Total daily dose") && t.includes("Paracetamol: 1,500 mg a day"), t.slice(t.indexOf("Total daily dose"), t.indexOf("Total daily dose") + 300));
check("over-limit total marked with its source", /above the published maximum of 1,000 mg/.test(t) && t.includes("Browser test value"));
check("food record in the report", t.includes("Test drink") && t.includes("Browser test advice"));
check("ingredient without a limit says 'no data', not safe", t.includes("No maximum-dose data for: Omeprazole. This does not mean any amount is safe.")
  && !/Omeprazole: [\d,]+ mg a day/.test(t));
await p.screenshot({ path: OUT + "safety-report.png", fullPage: true });

// ---- interaction checker shows the same findings as cards ----
await p.goto(BASE + "/app/interactions/", { waitUntil: "networkidle0" });
await waitText("Check interactions");
await sleep(800);
await clickText("Check interactions");
await waitText("pairs checked", 90000);
t = await text();
check("checker: total daily dose card", t.includes("Total daily dose") && t.includes("is above the published maximum"));
check("checker: food and drink card", t.includes("Food and drink") && t.includes("Browser test source"));
check("checker: level is serious", t.includes("Serious findings to discuss"));
await p.screenshot({ path: OUT + "interactions.png", fullPage: true });

// ---- medicine information shows recorded food interactions ----
await p.goto(BASE + "/app/medicine-info/?name=Omeprazole", { waitUntil: "networkidle0" });
await waitText("Brands in the catalogue", 60000);
await sleep(1000);
t = await text();
check("medicine info: food section", t.includes("Food and drink") && t.includes("Browser test advice"));

// ---- mobile ----
await p.setViewport({ width: 390, height: 844, isMobile: true });
await p.goto(BASE + "/app/interactions/", { waitUntil: "networkidle0" });
await sleep(600);
check("no horizontal overflow on mobile", (await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)) <= 2);

check("no page errors or 5xx", errs.length === 0, errs.join(" | "));
await api("DELETE", "/user", { password: "Safetytest123" });
console.log(`\n${ok} passed, ${fail} failed`);
await b.close();
process.exit(fail ? 1 : 0);
