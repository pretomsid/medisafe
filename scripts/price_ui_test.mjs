// Browser test for the whole-prescription price calculator. Run against a TEST server on a copy of the database
// with the demo catalogue loaded (see ui_test.mjs for setup): BASE=http://127.0.0.1:5002 node price_ui_test.mjs
import puppeteer from "puppeteer-core";
import { signup } from "./signup.mjs";
import fs from "node:fs";
import path from "node:path";
const BASE = process.env.BASE || "http://127.0.0.1:5002";
const OUT = (process.env.OUT_DIR || path.join(path.dirname(new URL(import.meta.url).pathname).replace(/^\/([A-Z]:)/, "$1"), "..", "test-output")) + "/";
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
let ok = 0, fail = 0;
const check = (n, c, x = "") => { c ? ok++ : fail++; console.log(c ? "PASS" : "FAIL", n, c ? "" : x); };

await p.goto(BASE + "/login/", { waitUntil: "networkidle0" });
const email = `price${Date.now()}@medisafe.test`;
await signup(p, { name: "Price Tester", email, password: "Pricetest123" });

// top-bar layout is back
await p.goto(BASE + "/app/", { waitUntil: "networkidle0" });
await sleep(800);
check("top-bar navigation (no sidebar)", !(await p.$("aside")) && (await p.$$("header nav button")).length >= 3);

// 1. typed prescription
await p.goto(BASE + "/app/prices/", { waitUntil: "networkidle0" });
await waitText("Price a whole prescription");
await clickText("Type", "[role=tab]");
await sleep(300);
await p.type("textarea", "DEMO Paramol 500 mg 1+0+1 7 days\nDEMO Omez 20 mg 1+0+0 14 days\nDEMO Amoxa 500 mg 1+1+1\nZzqx 5 mg");
await clickText("Calculate price");
await waitText("Estimated total for the prescription");
await waitText("medicines priced");
let t = await text();
check("total shown with 2 of 4 priced", t.includes("2 of 4 medicines priced"), t.slice(0, 300));
check("Paramol 14 x 1.20 = 16.80", t.includes("2/day × 7 days") && t.includes("৳16.80"));
// with the real catalogue loaded the cheapest equivalent may be a real brand, so only the suggestion itself is checked
check("cheaper equivalent suggested", t.includes("Same medicine, lower price"));
check("missing duration asks for quantity", t.includes("Duration not specified in prescription"));
check("unknown medicine explained", t.includes("Not found in the medicine catalogue"));
check("demo banner shown", t.includes("Demo catalogue: fictional brands"));
await p.screenshot({ path: OUT + "price-prescription.png", fullPage: true });

// 2. typing a quantity adds the line to the total
const qtyInputs = await p.$$('input[aria-label^="Quantity of"]');
await qtyInputs[2].type("21");
await sleep(1500);
t = await text();
check("entered quantity priced (Amoxa 21 x 8 = 168)", t.includes("3 of 4 medicines priced") && t.includes("৳168.00") && t.includes("৳254.80") && t.includes("Entered by you"), t.slice(t.indexOf("DEMO Amoxa"), t.indexOf("DEMO Amoxa") + 500) + " TOTALS: " + t.slice(t.indexOf("Estimated total"), t.indexOf("Estimated total") + 120));

// helpers for the editable list: line costs and total as shown
const shown = () => p.evaluate(() => {
  const num = (s) => Number(s.replace(/[^\d.]/g, ""));
  const lines = [...document.querySelectorAll("p.font-display.text-lg")].map((e) => num(e.innerText));
  const total = document.querySelector("p.text-4xl")?.innerText ?? "";
  return { lines, total: num(total), totalText: total };
});
const settle = async () => { await sleep(600); await p.waitForFunction(() => !document.querySelector('[aria-label="Updating"]'), { timeout: 15000 }); await sleep(200); };
// number inputs don't select their text on triple-click: select all with Ctrl+A, then type
const setInput = async (el, v) => {
  await el.focus(); await p.keyboard.down("Control"); await p.keyboard.press("a"); await p.keyboard.up("Control");
  await p.keyboard.press("Backspace"); if (v) await el.type(v);
};

// 2b. override a calculated quantity, then go back to the calculated one
let q = await p.$$('input[aria-label^="Quantity of"]');
await setInput(q[0], "20");
await settle();
t = await text();
check("quantity override priced (Paramol 20 x 1.20 = 24.00)", t.includes("৳24.00") && t.includes("Use calculated quantity"),
  JSON.stringify(await p.evaluate((e) => e.value, q[0])) + " " + t.slice(t.indexOf("DEMO Paramol"), t.indexOf("DEMO Paramol") + 700));
await clickText("Use calculated quantity");
await settle();
t = await text();
check("back to calculated quantity (16.80)", t.includes("৳16.80") && t.includes("Calculated: 2/day × 7 days"));

// 2c. edit the duration: quantity and price recalculated
const dur = await p.$$('input[type=number][max="366"]');
await setInput(dur[0], "10");
await settle();
t = await text();
check("duration edit recalculates (2/day x 10 days = 24.00)", t.includes("Calculated: 2/day × 10 days") && t.includes("৳24.00"));

// 2d. remove a wrongly read medicine
await p.click('button[aria-label="Remove Zzqx"]');
await settle();
t = await text();
check("removed line excluded", !t.includes("Zzqx") && t.includes("3 of 3 medicines priced"), t.slice(t.indexOf("Estimated total"), t.indexOf("Estimated total") + 120));

// 2e. add a medicine from the database, then give it a quantity
await p.type('input[aria-label="Search medicines to add"]', "DEMO Metfo");
await p.waitForSelector('button[aria-label="Add DEMO Metfo"]', { timeout: 15000 });
await p.click('button[aria-label="Add DEMO Metfo"]');
await settle();
t = await text();
check("added medicine shown, unpriced until quantity is known", t.includes("3 of 4 medicines priced") && t.includes("Price unavailable"));
q = await p.$$('input[aria-label^="Quantity of"]');
await setInput(q[q.length - 1], "10");
await settle();
t = await text();
check("added medicine priced (Metfo 10 x 3.00 = 30.00)", t.includes("4 of 4 medicines priced") && t.includes("৳30.00"));

// 2f. add a medicine that isn't in the database: shown as unavailable, never as 0
await p.type('input[aria-label="Search medicines to add"]', "Unknownium 10 mg");
await clickText("Add as written");
await settle();
t = await text();
let s = await shown();
check("manual medicine kept out of the total", t.includes("4 of 5 medicines priced") && t.includes("not counted as ৳0") && t.includes("Unknownium"));
check("total = sum of the priced lines", Math.abs(s.lines.reduce((a, x) => a + x, 0) - s.total) < 0.01, JSON.stringify(s));
await p.screenshot({ path: OUT + "price-edited.png", fullPage: true });

// 2g. correct the name of a line: it is matched and priced again
const names = await p.$$('input[placeholder="e.g. Napa"]');
await setInput(names[names.length - 1], "DEMO Paramol");
await settle();
q = await p.$$('input[aria-label^="Quantity of"]');
await setInput(q[q.length - 1], "5");
await settle();
t = await text();
s = await shown();
check("renamed manual line matched and priced", t.includes("5 of 5 medicines priced") && Math.abs(s.lines.reduce((a, x) => a + x, 0) - s.total) < 0.01, JSON.stringify(s));

// 3. saved prescription source
await clickText("New calculation");
await p.evaluate(async () => {
  const rec = await (await fetch("/api/records/typed", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: "DEMO Metfo 500 mg 1+0+1 30 days", title: "Saved Rx" }) })).json();
  const d = await (await fetch(`/api/records/${rec.id}/draft`, { credentials: "include" })).json();
  await fetch("/api/prescriptions", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ record_id: rec.id, title: "Saved Rx", rx_date: new Date().toISOString().slice(0, 10), items: d.items }) });
});
await p.goto(BASE + "/app/prices/", { waitUntil: "networkidle0" });
await clickText("Saved prescription", "[role=tab]");
await sleep(800);
await p.select("select", await p.$eval("select option:nth-child(2)", (o) => o.value));
await clickText("Calculate price");
await waitText("medicines priced");
t = await text();
check("saved prescription priced (60 x 3.00 = 180)", t.includes("৳180.00") && t.includes("2/day × 30 days"), t.slice(0, 300));

// 4. photo upload source
await clickText("New calculation");
const p2 = await b.newPage();
await p2.setViewport({ width: 900, height: 500 });
await p2.setContent('<body style="font:34px Arial;padding:40px;background:#fff"><div>Tab. DEMO Paramol 500 mg 1+0+1 5 days</div><div>Cap. DEMO Omez 20 mg 1+0+0 10 days</div></body>');
await p2.screenshot({ path: OUT + "price-rx.png" });
await p2.close();
await clickText("Upload", "[role=tab]");
await sleep(300);
await (await p.$('input[aria-label="Prescription file"]')).uploadFile(OUT + "price-rx.png");
// with the OCR model installed the photo is read; without it, an empty list opens for adding medicines by hand
await p.waitForFunction(() => /medicines priced|No medicines in the list/.test(document.body.innerText), { timeout: 120000 });
t = await text();
if (t.includes("No medicines in the list")) {
  console.log("NOTE  OCR model not available on this server: checking the manual fallback instead");
  check("unreadable photo opens an empty list to add medicines", t.includes("Add a medicine") && t.includes("Save to My prescriptions"));
} else {
  check("uploaded photo read and priced", t.includes("Estimated total for the prescription") && /DEMO Paramol|Paramol/.test(t), t.slice(0, 300));
  check("link to save to My prescriptions", t.includes("Save to My prescriptions"));
}
await p.screenshot({ path: OUT + "price-upload.png", fullPage: true });

// 4b. start with an empty list and add medicines by hand
await p.goto(BASE + "/app/prices/", { waitUntil: "networkidle0" });
await waitText("Price a whole prescription");
await clickText("Or add medicines one by one");
await waitText("No medicines in the list");
await p.type('input[aria-label="Search medicines to add"]', "DEMO Paramol");
await p.waitForSelector('button[aria-label="Add DEMO Paramol"]', { timeout: 15000 });
await p.click('button[aria-label="Add DEMO Paramol"]');
await sleep(300);
q = await p.$$('input[aria-label^="Quantity of"]');
await setInput(q[0], "10");
await settle();
t = await text();
check("hand-built list priced (10 x 1.20 = 12.00)", t.includes("1 of 1 medicines priced") && t.includes("৳12.00"));

// 5. single medicines tab still works
await p.goto(BASE + "/app/prices/?mode=single", { waitUntil: "networkidle0" });
await waitText("Find a medicine");
check("single-medicine tab still available", true);

// 6. mobile layout
await p.setViewport({ width: 390, height: 844, isMobile: true });
await p.goto(BASE + "/app/prices/", { waitUntil: "networkidle0" });
await sleep(600);
check("no horizontal overflow on mobile", (await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)) <= 2);

check("no page errors or 5xx", errs.length === 0, errs.join(" | "));
await p.evaluate(() => fetch("/api/user", { method: "DELETE", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: "Pricetest123" }) }));
console.log(`\n${ok} passed, ${fail} failed`);
await b.close();
