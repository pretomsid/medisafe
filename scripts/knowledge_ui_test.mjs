// Browser test for the Priority 1 knowledge base: real catalogue products with ingredients, provenance and price
// labels, ingredient-level interaction results from local DDInter 2.0 records, and the admin data-review page.
// Needs the HF catalogue and DDInter data imported (flask import-hf-catalog / import-ddinter). Run on a COPY:
//   BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node knowledge_ui_test.mjs
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";

const BASE = process.env.BASE || "http://127.0.0.1:5002";
const DIR = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(DIR, "..");
const OUT = (process.env.OUT_DIR || path.join(REPO, "test-output", "knowledge")) + "/";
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
const check = (n, c, x = "") => { c ? ok++ : fail++; console.log(c ? "PASS" : "FAIL", n, c ? "" : String(x).slice(0, 400)); };
const step = async (n, fn) => { try { await fn(); } catch (e) { check(n, false, e.message); } };
const stamp = Date.now();

await p.goto(BASE + "/login/", { waitUntil: "networkidle0" });
const EMAIL = `kb${stamp}@medisafe.test`;
await api("POST", "/auth/register", { name: "KB Tester", email: EMAIL, password: "Kbtester12345" });
const find = async (brand, form) => (await api("GET", `/catalog?q=${encodeURIComponent(brand)}&limit=50`)).body
  .find((x) => x.brand === brand && (!form || x.form === form) && !x.is_demo);

try {
  const napa = await find("Napa Extra", "Tablet");
  const warin = await find("Warin");
  check("real catalogue products present", !!napa && !!warin, JSON.stringify({ napa: !!napa, warin: !!warin }));

  await step("medicine detail", async () => {
    await p.goto(`${BASE}/app/medicine/?id=${napa.id}`, { waitUntil: "networkidle0" });
    await waitText("Napa Extra");
    await waitText("Price outdated");
    let t = await text();
    check("price shown as outdated with its date (BDDrugBank snapshot)", /Price outdated \(27 Sept? 2025\)/.test(t));
    check("registry status: verification unavailable (never 'unregistered')", t.includes("Verification unavailable") && !/unregistered/i.test(t.replace("does not mean unregistered", "")));
    check("primary source with licence on the overview", t.includes("BDDrugBank v1.0.0") && t.includes("CC BY 4.0"));
    await clickText("Uses", "[role=tab]");
    await sleep(500);
    check("product label text shown with its source and review note", /product label/i.test(await text()) && (await text()).includes("under review"));
    await clickText("Ingredients", "[role=tab]");
    await waitText("Interaction data available");
    t = await text();
    check("each ingredient with its own strength", t.includes("500 mg") && t.includes("65 mg") && t.includes("Caffeine"));
    check("paracetamol shown as matched to Acetaminophen", t.includes("Acetaminophen"));
    await p.screenshot({ path: OUT + "medicine-ingredients.png", fullPage: true });
  });

  await step("interaction checker", async () => {
    await p.goto(`${BASE}/app/interactions/?add=${encodeURIComponent("Napa Extra,Warin")}`, { waitUntil: "networkidle0" });
    await sleep(500);
    await p.evaluate(() => { const c = [...document.querySelectorAll("input[type=checkbox]")]; c.forEach((x) => { if (x.checked) x.click(); }); });
    await sleep(300);
    await clickText("Check interactions");
    await waitText("pairs checked", 90000);
    // open every result card (moderate results start collapsed)
    await p.evaluate(() => document.querySelectorAll('button[aria-expanded="false"]').forEach((b) => b.closest(".border-l-4") && b.click()));
    await sleep(500);
    const t = await text();
    check("combination checked per ingredient: Paracetamol + Warfarin recorded", /Paracetamol \+ Warfarin Sodium/.test(t), t.slice(t.indexOf("pairs checked"), t.indexOf("pairs checked") + 600));
    check("record shows DDInter 2.0 and its licence", t.includes("DDInter 2.0") && t.includes("CC BY-NC-SA 4.0"));
    await p.screenshot({ path: OUT + "interaction-records.png", fullPage: true });
  });

  await step("brand comparison labels", async () => {
    await p.goto(`${BASE}/app/search/?q=napa`, { waitUntil: "networkidle0" });
    await waitText("matches", 20000);
    check("search rows flag old prices", (await text()).includes("price outdated"));
  });
} finally {
  await api("DELETE", "/user", { password: "Kbtester12345" });
}

// ---- admin data review ----
const ADMIN = `kbadmin${stamp}@medisafe.test`;
await api("POST", "/auth/register", { name: "KB Admin", email: ADMIN, password: "Kbtester12345" });
execFileSync(process.env.PYTHON || `${REPO}/backend/.venv/Scripts/python.exe`, ["-m", "flask", "--app", "run", "create-admin", ADMIN],
  { cwd: `${REPO}/backend`, env: { ...process.env, DATABASE_URL: process.env.TEST_DB_URL } });
await step("admin data review", async () => {
  await p.goto(BASE + "/admin/", { waitUntil: "networkidle0" });
  await clickText("Catalogue");
  await sleep(300);
  check("admin menu has Data sources & review", await clickText("Data sources & review", "a"));
  await waitText("Data sources & review");
  await waitText("Imported", 30000);
  let t = await text();
  check("sources tab: BDDrugBank primary, HF supplementary, DDInter, Oushodh disabled", t.includes("Primary catalogue") && t.includes("Supplementary") && t.includes("interaction records") && t.includes("Disabled"), t.slice(0, 800));
  await clickText("Import history", "[role=tab]");
  await waitText("hf_catalog".replace("hf_catalog", "Hugging Face"), 20000);
  check("import history lists the runs", (await text()).includes("DDInter 2.0"));
  await clickText("Ingredient matches", "[role=tab]");
  await waitText("Accept…", 20000);
  await p.waitForFunction(() => !document.body.innerText.includes("Potential matches (…)"), { timeout: 20000 });
  t = await text();
  check("ingredient review queue lists candidates", /suggested ddinter drug/i.test(t) && /Flucloxacillin Sodium/.test(t), t.slice(0, 800));
  await clickText("Duplicates", "[role=tab]");
  await waitText("groups of products share", 20000);
  check("duplicates tab", true);
  await clickText("Verification", "[role=tab]");
  await waitText("Set status", 20000);
  check("verification tab", true);
  await p.screenshot({ path: OUT + "admin-data-review.png", fullPage: true });
});
check("no page errors or 5xx", errs.length === 0, errs.join(" | "));
console.log(`\n${ok} passed, ${fail} failed`);
await b.close();
process.exit(fail ? 1 : 0);
