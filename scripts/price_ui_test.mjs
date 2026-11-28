// Browser test for the whole-prescription price calculator. Run against a TEST server on a copy of the database
// with the demo catalogue loaded (see ui_test.mjs for setup): BASE=http://127.0.0.1:5002 node price_ui_test.mjs
import puppeteer from "puppeteer-core";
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
await p.evaluate((e) => fetch("/api/auth/register", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ name: "Price Tester", email: e, password: "Pricetest123" }) }), email);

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
check("entered quantity priced (Amoxa 21 x 8 = 168)", t.includes("3 of 4 medicines priced") && t.includes("৳168.00") && t.includes("৳254.80") && t.includes("entered by you"), t.slice(t.indexOf("DEMO Amoxa"), t.indexOf("DEMO Amoxa") + 500) + " TOTALS: " + t.slice(t.indexOf("Estimated total"), t.indexOf("Estimated total") + 120));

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
await waitText("medicines priced", 120000);
t = await text();
check("uploaded photo read and priced", t.includes("Estimated total for the prescription") && /DEMO Paramol|Paramol/.test(t), t.slice(0, 300));
check("link to review & save", t.includes("Review & save to My prescriptions"));
await p.screenshot({ path: OUT + "price-upload.png", fullPage: true });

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
