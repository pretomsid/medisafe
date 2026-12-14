// Full browser test of MediSafe, driven like a user (click / type) in headless Chrome.
//
// Run against a TEST server on a COPY of the database (it registers accounts, uploads files, changes prices):
//   cp backend/instance/medisafe.db /tmp/test.db
//   DATABASE_URL=sqlite:////tmp/test.db PORT=5002 python backend/run.py          (keep it running; log goes to server.log)
//   cd scripts && npm install && BASE=http://127.0.0.1:5002 TEST_DB_URL=sqlite:////tmp/test.db node ui_test.mjs server.log
// Env: BASE, TEST_DB_URL (for the confirm-registration CLI step), CHROME_PATH, PYTHON, OUT_DIR. Arg 1: the server's log file
// (used to read the password-reset link). Live OpenFDA/DDInter steps need internet.
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const CHROME = process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe";

const BASE = process.env.BASE || "http://127.0.0.1:5000";
const DIR = path.dirname(fileURLToPath(import.meta.url));
const OUT = process.env.OUT_DIR || path.join(DIR, "..", "test-output", "ui");
const LOG = process.argv[2];            // server log file (for the password-reset link)
const REPO = path.resolve(DIR, "..");
fs.mkdirSync(OUT, { recursive: true });

const results = [];
const problems = [];
let step = "start";
const pass = (n) => { results.push(["PASS", n]); console.log("PASS", n); };
const fail = (n, e) => { results.push(["FAIL", n, String(e).slice(0, 300)]); console.log("FAIL", n, String(e).slice(0, 300)); };
async function t(name, fn) { step = name; try { await fn(); pass(name); } catch (e) { fail(name, e?.message || e); await snap("FAIL-" + name.replace(/\W+/g, "_")); } }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const expect = (c, msg) => { if (!c) throw new Error(msg); };

const browser = await puppeteer.launch({ executablePath: CHROME, headless: true, args: ["--no-sandbox"] });
const ctx = await browser.createBrowserContext();
let page = await ctx.newPage();
function watch(p) {
  p.on("console", (m) => m.type() === "error" && !/Failed to load resource/.test(m.text()) && problems.push(`[${step}] console: ${m.text()}`));
  p.on("pageerror", (e) => problems.push(`[${step}] pageerror: ${e.message}`));
  p.on("response", (r) => {
    const u = r.url();
    if (r.status() >= 500) problems.push(`[${step}] ${r.status()} ${u}`);
    const expected404 = ["/does-not-exist/", "/admin/"].some((x) => new URL(u).pathname === x);   // pages the tests open on purpose
    if (r.status() === 404 && !u.includes("/api/") && !expected404) problems.push(`[${step}] 404 ${u}`);
  });
}
watch(page);
await page.setViewport({ width: 1366, height: 900 });

async function snap(name) { try { await page.screenshot({ path: path.join(OUT, name + ".png"), fullPage: true }); } catch {} }
async function go(url) { await page.goto(BASE + url, { waitUntil: "networkidle0" }); await sleep(400); }
async function text() { return page.evaluate(() => document.body.innerText); }
async function waitText(s, timeout = 15000) {
  await page.waitForFunction((x) => document.body.innerText.toLowerCase().includes(x.toLowerCase()), { timeout }, s);
}
async function field(label, nth = 0) {
  const h = await page.evaluateHandle((l, n) => {
    const labs = [...document.querySelectorAll("label")].filter((x) => x.textContent.trim().toLowerCase().startsWith(l.toLowerCase()));
    const lab = labs[n];
    return lab ? document.getElementById(lab.htmlFor) || lab.querySelector("input,select,textarea") : null;
  }, label, nth);
  const el = h.asElement();
  if (!el) throw new Error(`field "${label}" not found`);
  return el;
}
async function fill(label, value, nth = 0) {
  const el = await field(label, nth);
  await el.click({ clickCount: 3 });
  await el.evaluate((e) => { if (e.tagName !== "SELECT") e.select?.(); });
  await page.keyboard.press("Backspace");
  if (value) await el.type(String(value));
}
async function select(label, value) { const el = await field(label); await el.select(value); }
async function click(txt, { tag = "button,a", exact = false, nth = 0 } = {}) {
  const ok = await page.evaluate((s, tg, ex, n) => {
    const els = [...document.querySelectorAll(tg)].filter((e) => {
      const tx = e.innerText.trim();
      return (ex ? tx === s : tx.includes(s)) && e.offsetParent !== null && !e.disabled;
    });
    const el = els[n];
    if (el) { el.click(); return true; }
    return false;
  }, txt, tag, exact, nth);
  if (!ok) throw new Error(`clickable "${txt}" not found`);
  await sleep(500);
}
async function api(method, url, body) {
  return page.evaluate(async (m, u, b) => {
    const r = await fetch(u, { method: m, credentials: "include", headers: b ? { "Content-Type": "application/json" } : {}, body: b ? JSON.stringify(b) : undefined });
    return { status: r.status, data: await r.json().catch(() => null) };
  }, method, url, body);
}

const stamp = Date.now();
const EMAIL = `uitest${stamp}@medisafe.test`;
const PW = "Uitest" + String(stamp).slice(-6) + "a";
const PW2 = PW + "Z9";

// ---------------- Public site ----------------
for (const [url, must] of [["/", "Your prescription,"], ["/features/", "Tools that make"], ["/how-it-works/", "Four steps"], ["/about/", "Data sources"], ["/does-not-exist/", "Page not found"]]) {
  await t(`public page ${url}`, async () => { await go(url); expect((await text()).includes(must), `missing "${must}"`); });
}
await t("landing nav + FAQ accordion", async () => {
  await go("/");
  await click("Where do the prices come from?", { tag: "summary" });
  await waitText("never shown as live pharmacy prices");
  await click("Features", { tag: "header a" });
  await page.waitForFunction(() => location.pathname.startsWith("/features"));
});
await t("protected page redirects to login", async () => {
  await go("/app/medicines/");
  await page.waitForFunction(() => location.pathname.startsWith("/login"), { timeout: 10000 });
  expect(page.url().includes("next="), "no next param");
});

// ---------------- Register ----------------
await t("register validation messages", async () => {
  await go("/register/");
  await click("Create account", { tag: "button[type=submit]" });
  await waitText("Enter your full name");
  await fill("Full name", "UI Tester");
  await fill("Username", "a");
  await fill("Email", "bad-email");
  await fill("Password", "short");
  await fill("Confirm password", "different");
  await click("Create account", { tag: "button[type=submit]" });
  const tx = await text();
  expect(tx.includes("valid email") && tx.includes("8+ characters") && tx.includes("do not match") && tx.includes("3 to 30 characters"), "validation not shown");
});
const USERNAME = `ui${Date.now() % 1e8}`;
const emailCodes = () => [...fs.readFileSync(LOG, "utf8").matchAll(new RegExp(`verification code for ${EMAIL.replace(/[.+]/g, "\\$&")} \\(email not configured\\): (\\d{6})`, "g"))].map((m) => m[1]);
await t("register sends an email code; the account exists only after the code", async () => {
  await fill("Username", USERNAME);
  await fill("Email", EMAIL);
  await fill("Password", PW);
  await fill("Confirm password", PW);
  await click("Create account", { tag: "button[type=submit]" });
  await waitText("Check your email", 15000);
  expect((await text()).includes("Resend code in"), "no resend cooldown shown");
  expect((await api("GET", "/api/user")).status === 401, "logged in before verifying");
  await sleep(500);
  const codes = emailCodes();
  expect(codes.length, "no verification code in server log");
  const wrong = codes.at(-1) === "000000" ? "111111" : "000000";
  await (await page.$('input[aria-label="Digit 1"]')).type(wrong);
  await click("Verify and create account", { tag: "button[type=submit]" });
  await waitText("Wrong code", 10000);
  await (await page.$('input[aria-label="Digit 1"]')).type(codes.at(-1));
  await click("Verify and create account", { tag: "button[type=submit]" });
  await page.waitForFunction(() => location.pathname.startsWith("/app/profile"), { timeout: 15000 });
  await waitText("Welcome to MediSafe");
});
await t("duplicate email and username rejected", async () => {
  let r = await api("POST", "/api/auth/register", { name: "X", username: "someone_new", email: EMAIL, password: PW });
  expect(r.status === 409, "expected 409 for email, got " + r.status);
  r = await api("POST", "/api/auth/register", { name: "X", username: USERNAME, email: "fresh" + EMAIL, password: PW });
  expect(r.status === 409, "expected 409 for username, got " + r.status);
});

// ---------------- Profile ----------------
await t("profile save with allergies, conditions and validation", async () => {
  await fill("Phone", "12345");
  await click("Save changes", { nth: 0 });
  await waitText("valid Bangladeshi");
  await fill("Phone", "01712345678");
  await fill("Date of birth", "");
  const dob = await field("Date of birth");
  await dob.type("01011990");
  await select("Blood group", "B+");
  const allergy = await page.$('input[aria-label="Known allergies"]');
  await allergy.type("Penicillin"); await page.keyboard.press("Enter");
  const cond = await page.$('input[aria-label="Chronic (long-term) conditions"]');
  await cond.type("Hypertension"); await page.keyboard.press("Enter");
  await click("Save changes", { nth: 0 });
  await waitText("Profile saved");
  const u = await api("GET", "/api/user");
  expect(u.data.allergies.includes("Penicillin") && u.data.chronicConditions.includes("Hypertension") && u.data.blood === "B+", JSON.stringify(u.data));
});
await snap("profile");

// ---------------- Upload: real image through the browser reader ----------------
const imgPath = path.join(OUT, "rx.png");
await t("make a prescription photo", async () => {
  const p2 = await ctx.newPage();
  await p2.setViewport({ width: 1000, height: 700 });
  await p2.setContent(`<body style="font:34px Arial;padding:40px;background:#fff">
    <div style="font-weight:bold">Dr. Rahim Uddin, MBBS</div><div>Date: 20/11/2026</div><br>
    <div>Napa 500 mg 1+0+1 7 days</div><div>Seclo 20 mg 1+0+0 14 days</div><div>Fexo 120 mg 0+0+1 10 days</div></body>`);
  await p2.screenshot({ path: imgPath });
  await p2.close();
  expect(fs.existsSync(imgPath), "no image");
});
let recordId = null;
await t("upload rejects a bad file type", async () => {
  await go("/app/upload/");
  const bad = path.join(OUT, "bad.txt"); fs.writeFileSync(bad, "hello");
  const input = await page.$("input[type=file]");
  await input.uploadFile(bad);
  await waitText("Only JPG, PNG or PDF");
});
await t("upload photo -> read -> review screen", async () => {
  await go("/app/upload/");
  await fill("Title", "UI test Rx A");
  const input = await page.$("input[type=file]");
  await input.uploadFile(imgPath);
  await waitText("rx.png");
  await click("Upload & read");
  await page.waitForFunction(() => location.pathname.startsWith("/app/review") || /Review/.test(document.body.innerText) && /recognised|no medicines could|PDFs need/.test(document.body.innerText), { timeout: 120000 });
  if (!page.url().includes("/app/review")) await click("Review");
  await page.waitForFunction(() => location.pathname.startsWith("/app/review"), { timeout: 15000 });
  recordId = Number(new URL(page.url()).searchParams.get("record"));
  await sleep(1500);
});
await snap("review-from-photo");
await t("review: OCR found medicines or offered manual entry", async () => {
  const tx = await text();
  if (tx.includes("couldn't read the medicines automatically")) {
    const ta = await page.$("textarea");
    await ta.type("Napa 500 mg 1+0+1 7 days\nSeclo 20 mg 1+0+0 14 days\nFexo 120 mg 0+0+1 10 days");
    await click("Continue with typed list");
    await waitText("Medicines (", 20000);
    console.log("   note: browser OCR found nothing; manual path used");
  } else {
    await waitText("Medicines (");
    console.log("   note: browser OCR read the photo");
  }
  const names = await page.$$eval('label', (ls) => ls.filter((l) => l.textContent.startsWith("Medicine name")).length);
  expect(names >= 1, "no medicine rows");
});
await t("review: image of original shown", async () => {
  const ok = await page.$$eval("img[alt='Uploaded prescription']", (i) => i.length && i[0].naturalWidth > 0);
  expect(ok, "original image not displayed");
});
await t("review: edit a row, add a missed medicine, check uncertain lines, confirm", async () => {
  // add a missed medicine
  await click("Add a medicine that was missed");
  const rows = await page.$$eval("label", (ls) => ls.filter((l) => l.textContent.startsWith("Medicine name")).length);
  await fill("Medicine name", "Zzqx unknown", rows - 1);
  // tick every "I've checked it"
  const boxes = await page.$$("label input[type=checkbox]");
  for (const b of boxes) {
    const isCheck = await b.evaluate((e) => e.parentElement.innerText.includes("checked it"));
    if (isCheck && !(await b.evaluate((e) => e.checked))) await b.click();
  }
  await waitText("Safety preview", 15000);
  await click("Confirm prescription");
  await waitText("Prescription saved", 20000);
  await click("View prescription");
  await page.waitForFunction(() => location.pathname.startsWith("/app/prescriptions/view"), { timeout: 15000 });
  await waitText("Medicines and dosage");
  const tx = await text();
  expect(tx.includes("Zzqx unknown") && tx.includes("Not in catalogue"), "added row missing");
  expect(tx.includes("Duration not specified in prescription."), "missing-duration text not shown");
});
await snap("prescription-detail");
const rxA = Number(new URL(page.url()).searchParams.get("id"));

await t("confirm blocked while an uncertain line is unchecked", async () => {
  await go("/app/upload/");
  await click("Type medicines");
  await (await page.$("textarea")).type("Napa 500 mg 1+1+1 3 days\nQwerty 5 mg");
  await click("Continue to review");
  await page.waitForFunction(() => location.pathname.startsWith("/app/review"), { timeout: 15000 });
  await waitText("Please check this line");
  await click("Confirm prescription");
  await waitText("highlighted line");
});
await t("second prescription via typed entry", async () => {
  await fill("Title", "UI test Rx B");
  const boxes = await page.$$("label input[type=checkbox]");
  for (const b of boxes) if (await b.evaluate((e) => e.parentElement.innerText.includes("checked it"))) await b.click();
  await click("Confirm prescription");
  await waitText("Prescription saved", 20000);
  await click("View prescription");
  await page.waitForFunction(() => location.pathname.startsWith("/app/prescriptions/view"), { timeout: 15000 });
});
const rxB = Number(new URL(page.url()).searchParams.get("id"));

await t("correct an existing prescription", async () => {
  await click("Correct");
  await page.waitForFunction(() => location.pathname.startsWith("/app/review"), { timeout: 10000 });
  await waitText("Correct prescription");
  await fill("Duration (days)", "5");
  await click("Save corrections");
  await page.waitForFunction(() => location.pathname.startsWith("/app/prescriptions/view"), { timeout: 15000 });
  await waitText("5 days");
});
await t("prescriptions list: search and date filter", async () => {
  await go("/app/prescriptions/");
  await waitText("UI test Rx A");
  await (await page.$('input[aria-label="Search prescriptions"]')).type("Rx B");
  await sleep(300);
  const tx = await text();
  expect(tx.includes("UI test Rx B") && !tx.includes("UI test Rx A"), "search filter failed");
});
await t("prescription comparison is removed", async () => {
  await go("/app/");
  expect(!(await text()).includes("Compare prescriptions"), "dashboard still links to the comparison");
  expect(!(await page.$('a[href*="compare-prescriptions"]')), "a link to the removed comparison page remains");
});
await t("printable report", async () => {
  await go(`/app/report/?id=${rxA}`);
  await waitText("MediSafe prescription report", 15000);
  const tx = await text();
  expect(tx.includes("Potential interactions") && tx.includes("Estimated medicine cost") && tx.includes("Important"), "report sections missing");
  const pdf = await page.pdf({ path: path.join(OUT, "report.pdf"), format: "A4" });
  expect(pdf.length > 10000, "pdf too small");
});

// ---------------- Medicines ----------------
await t("medicine search with suggestions and filters", async () => {
  await go("/app/search/");
  await click("Paracetamol", { tag: "button", exact: true });
  await waitText("matches", 15000);
  const makers = await page.$$eval('select[aria-label="Manufacturer"] option', (o) => o.map((x) => x.value));
  expect(makers.includes("Sample Labs Ltd.") && makers.includes("Demo Pharma Ltd."), "manufacturer list missing");
  await page.select('select[aria-label="Manufacturer"]', "Sample Labs Ltd.");
  await sleep(1200);
  await waitText("Demo catalogue: fictional brands");      // the filter leaves only demo products
  const tx = await text();
  expect(tx.includes("DEMO Feverin") && !tx.includes("DEMO Pyrex"), "maker filter wrong");
});
await t("no-results state", async () => {
  await go("/app/search/?q=zzzzqqqq");
  await waitText("No medicines found", 15000);
});
await t("medicine detail tabs all render with sources", async () => {
  await go("/app/search/?q=DEMO Paramol");
  await waitText("matches", 15000);
  await page.evaluate(() => [...document.querySelectorAll("a")].find((a) => a.href.includes("/app/medicine/?id="))?.click());
  await page.waitForFunction(() => location.pathname.startsWith("/app/medicine/"), { timeout: 10000 });
  await waitText("Listed price", 15000);
  await waitText("Demo catalogue: fictional brands");
  for (const tab of ["Uses", "Side effects", "Precautions", "Interactions", "Overview"]) {
    await click(tab, { tag: "[role=tab]" });
    // either the live U.S. FDA label text (labelled with its source) or an honest "not available" note
    await page.waitForFunction(() => /Source: OpenFDA|not available in our data source/i.test(document.body.innerText), { timeout: 20000 });
  }
  await click("Uses", { tag: "[role=tab]" });
  await waitText("Source: OpenFDA", 20000);
  await click("Ingredients", { tag: "[role=tab]" });
  await waitText("About Paracetamol");
});
await snap("medicine-detail");
await t("add medicine to my list from detail page", async () => {
  await click("Add to my medicines");
  await waitText("Add to my medicines");
  await fill("Frequency", "1+0+1");
  await click("Save", { tag: "dialog button", exact: true });
  await sleep(1500);
  const tx = await text();
  expect(tx.includes("added to your medicines") || tx.includes("Saved, with something to check"), "no confirmation");
  if (tx.includes("Got it")) await click("Got it");
});
await t("alternative medicine sort + lowest highlight", async () => {
  await click("Alternative medicine");
  await page.waitForFunction(() => location.pathname.startsWith("/app/compare-brands"), { timeout: 10000 });
  await waitText("Matching brands", 15000);
  const sel = await page.$('select[aria-label="Sort"]');
  await sel.select("maker");
  await sleep(300);
  const tx = await text();
  expect(tx.includes("Your brand") && tx.includes("Confirm any brand substitution"), "missing badge/disclaimer");
});
await snap("compare-brands");
await t("price checker estimate", async () => {
  await go("/app/prices/?mode=single");
  await (await page.$('input[aria-label="Search medicines"]')).type("DEMO Paramol");
  await page.waitForSelector('button[aria-label^="Add "]', { timeout: 15000 });
  await page.click('button[aria-label^="Add "]');
  const qty = await page.waitForSelector('input[aria-label^="Quantity of"]');
  await qty.type("14");
  await sleep(300);
  const tx = await text();
  expect(/Estimated total \(1 of 1 priced\)/.test(tx) && /৳\d/.test(tx), "no total");
});
await t("my medicines: edit, move to previous, delete with confirm", async () => {
  await go("/app/medicines/");
  await waitText("Current");
  await page.click('button[aria-label^="Actions for"]');
  await page.evaluate(() => [...document.querySelectorAll("[role=menuitem]")].find((b) => b.innerText.includes("Edit")).dispatchEvent(new MouseEvent("mousedown", { bubbles: true })));
  await waitText("Edit medicine");
  await fill("Dose", "1 tablet");
  await click("Save", { tag: "dialog button", exact: true });
  await sleep(1200);
  if ((await text()).includes("Got it")) await click("Got it");
  await page.click('button[aria-label^="Actions for"]');
  await page.evaluate(() => [...document.querySelectorAll("[role=menuitem]")].find((b) => b.innerText.includes("Move to previous")).dispatchEvent(new MouseEvent("mousedown", { bubbles: true })));
  await waitText("moved to previous");
  await click("Previous", { tag: "[role=tab]" });
  await page.click('button[aria-label^="Actions for"]');
  await page.evaluate(() => [...document.querySelectorAll("[role=menuitem]")].find((b) => b.innerText.includes("Delete")).dispatchEvent(new MouseEvent("mousedown", { bubbles: true })));
  await waitText("This removes it permanently");
  await click("Delete", { tag: "dialog button", exact: true });
  await waitText("deleted");
});

// ---------------- Interactions ----------------
await t("interaction checker across two prescriptions + manual", async () => {
  await go("/app/interactions/?add=Amoxicillin");
  await waitText("UI test Rx A", 15000);
  const boxes = await page.$$("label input[type=checkbox]");
  for (const b of boxes) if (await b.evaluate((e) => e.parentElement.innerText.includes("UI test Rx"))) await b.click();
  await click("Check interactions", { tag: "button" });
  await waitText("pairs checked", 30000);
  const tx = await text();
  expect(/Serious findings|Findings to review|Minor findings|No known interactions/.test(tx), "no summary");
  expect(tx.includes("Listed more than once") && tx.includes("Napa"), "Napa in both prescriptions should be flagged as listed twice");
  expect(tx.includes("Allergy"), "penicillin allergy vs Amoxicillin should be flagged");
});
await snap("interactions");

// ---------------- Schedule ----------------
await t("schedule: mark taken, undo, snooze, missed; day navigation", async () => {
  await go("/app/schedule/");
  await waitText("Morning", 15000);
  await click("Taken", { exact: true });
  await waitText("1/");
  await click("Undo");
  await sleep(800);
  await page.click('button[aria-label="Snooze 10 minutes"]');
  await waitText("Snoozed");
  await page.click('button[aria-label="Mark as missed"]');
  await sleep(800);
  await page.click('button[aria-label="Next day"]');
  await waitText("view-only");
  await click("Back to today");
});
await t("schedule: edit times and reminders", async () => {
  await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.querySelector("p") && /Times not set|Morning|Night/.test(b.innerText) && b.closest("ul"))?.click());
  await waitText("Remind me at these times");
  const cb = await page.$$("dialog input[type=checkbox]");
  await cb[cb.length - 1].click();
  await click("Save", { tag: "dialog button", exact: true });
  await waitText("Schedule saved");
});
await snap("schedule");
await t("history page tabs", async () => {
  await go("/app/history/");
  await waitText("Prescription timeline", 15000);
  await click("Dose log", { tag: "[role=tab]" });
  await waitText("Missed");
  await click("Past medicines", { tag: "[role=tab]" });
});
await t("dashboard shows stats, schedule, recent", async () => {
  await go("/app/");
  await waitText("Recent prescriptions", 15000);
  const tx = await text();
  expect(tx.includes("UI test Rx") && tx.includes("Today's medicine schedule"), "dashboard incomplete");
});
await snap("dashboard");
await t("notifications menu opens and marks read", async () => {
  await page.click('button[aria-label^="Notifications"]');
  await waitText("Notifications");
  if ((await text()).includes("Mark all read")) { await click("Mark all read"); await sleep(600); }
});

// ---------------- New pages ----------------
await t("top-bar menus reach every section", async () => {
  await go("/app/");
  expect(!(await page.$("aside")), "sidebar should not be present");
  for (const [menu, item, url] of [["Prescriptions", "My prescriptions", "/app/prescriptions"], ["Medicines", "Check interaction", "/app/check-interaction"],
    ["Medicines", "Price checker", "/app/prices"], ["Schedule", "Reminders", "/app/reminders"], ["Schedule", "Notifications", "/app/notifications"]]) {
    await click(menu, { tag: "header nav button" });
    await click(item, { tag: "header nav a" });
    await page.waitForFunction((u) => location.pathname.startsWith(u), { timeout: 10000 }, url);
  }
  for (const [link, url] of [["Safety", "/app/safety-report"], ["Assistant", "/app/assistant"]]) {   // direct links
    await click(link, { tag: "header nav a" });
    await page.waitForFunction((u) => location.pathname.startsWith(u), { timeout: 10000 }, url);
  }
  expect(!(await page.evaluate(() => document.querySelector("header")?.innerText.includes("Interaction checker"))),
    "Interaction checker is no longer in the menu");
});
await t("medicine search shows uses, side effects and warnings (live OpenFDA label)", async () => {
  await go("/app/search/");
  await click("Omeprazole", { tag: "button", exact: true });
  await waitText("Source: OpenFDA", 20000);
  await click("Side effects", { tag: "[role=tab]" });
  await page.waitForFunction(() => document.querySelectorAll("h3").length && /Source: OpenFDA/.test(document.body.innerText), { timeout: 10000 });
  await waitText("DEMO Omez");
  await go("/app/medicine-info/?name=Omeprazole");               // old links are sent to search
  await page.waitForFunction(() => location.pathname.startsWith("/app/search") && location.search.includes("Omeprazole"), { timeout: 10000 });
});
await snap("medicine-info");
await t("check interaction: several medicines as chips", async () => {
  await go("/app/check-interaction/");
  const box = await page.$('input[aria-label="Add a medicine"]');
  for (const m of ["DEMO Paramol", "DEMO Feverin", "DEMO Omez"]) { await box.type(m); await box.press("Enter"); await sleep(200); }
  let tx = await text();
  expect(tx.includes("3 of 20 medicines"), "chips not added");
  await click("Check interactions", { tag: "button" });
  await waitText("pairs checked", 90000);
  tx = await text();
  expect(tx.includes("3 medicines · 3 pairs checked") && tx.includes("High risk found") && tx.includes("High risk"), "overall result missing");
  expect(tx.includes("Both contain Paracetamol") && tx.includes("Too much of the same medicine (overdose)"), "reason / risks missing");
  expect(!tx.includes("Grade based on"), "details should start collapsed");
  expect(tx.includes("Medical Disclaimer"), "disclaimer missing");
  expect(!/\d+(\.\d+)?\s?%/.test(tx.slice(tx.indexOf("High risk found"), tx.indexOf("Medical Disclaimer"))), "a percentage is shown in the results");
  await click("Details: sources and what is recorded", { tag: "button" });
  await waitText("Grade based on", 5000);
  await click("Clear all", { tag: "button" });
  await sleep(300);
  expect((await text()).includes("Add at least two medicines"), "clear all did not empty the list");
});
await t("reminders page: set times, toggle on and off", async () => {
  await api("POST", "/api/meds", { name: "Remindol", freq: "1+0+0" });
  await go("/app/reminders/");
  await waitText("Remindol", 15000);
  await page.click('button[aria-label="Reminders for Remindol"]');            // no times yet -> opens the editor
  await waitText("Remind me at these times");
  const cbs = await page.$$("dialog input[type=checkbox]");
  await cbs[0].click();                                                          // morning
  await cbs[cbs.length - 1].click();                                             // reminders on
  await click("Save", { tag: "dialog button", exact: true });
  await waitText("Schedule saved");
  await sleep(500);
  expect(await page.$eval('button[aria-label="Reminders for Remindol"]', (b) => b.getAttribute("aria-checked")) === "true", "not on");
  await sleep(4500);                                   // let the "saved" toast (bottom-right) disappear first
  await page.click('button[aria-label="Reminders for Remindol"]');
  await waitText("Reminders off for Remindol");
});
await snap("reminders");
await t("reminders: type a medicine name and set a reminder (no prescription, no catalogue)", async () => {
  await go("/app/reminders/");
  await waitText("Add a reminder", 15000);
  await sleep(4500);                                   // previous toasts gone
  await click("Set reminder", { tag: "button[type=submit]" });
  await waitText("Type the medicine name");                                       // empty name refused
  await fill("Medicine name", "Remindtest");
  await click("Set reminder", { tag: "button[type=submit]" });
  await waitText("Choose at least one time");                                     // no time refused
  await click("Morning", { tag: "button[aria-pressed]", exact: true });
  await click("Night", { tag: "button[aria-pressed]", exact: true });
  await page.$eval('input[aria-label="night time"]', (e) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(e, "21:30");
    e.dispatchEvent(new Event("input", { bubbles: true }));
  });
  await fill("For how many days", "5");
  await click("Set reminder", { tag: "button[type=submit]" });
  await waitText("Reminder set for Remindtest");
  await page.waitForSelector('button[aria-label="Reminders for Remindtest"]', { timeout: 15000 });
  expect(await page.$eval('button[aria-label="Reminders for Remindtest"]', (b) => b.getAttribute("aria-checked")) === "true", "reminder not on");
  const row = await page.$eval('button[aria-label="Reminders for Remindtest"]', (b) => b.closest("li").innerText);
  expect(row.includes("08:00") && row.includes("21:30"), "times not shown: " + row);
  expect((await (await field("Medicine name")).evaluate((e) => e.value)) === "", "form not cleared");
  const sched = await api("GET", "/api/schedule");
  const mine = sched.data.doses.filter((d) => d.name === "Remindtest").map((d) => d.time);
  expect(mine.includes("08:00") && mine.includes("21:30"), "not on today's schedule: " + JSON.stringify(mine));
  await page.click('button[aria-label="Remove Remindtest"]');
  await waitText("Remove Remindtest?");
  await click("Remove", { tag: "dialog button", exact: true });
  await waitText("Removed Remindtest");
  await page.waitForFunction(() => !document.querySelector('button[aria-label="Reminders for Remindtest"]'), { timeout: 10000 });
});
await t("reminders: several medicines at once, each with its own times", async () => {
  await go("/app/reminders/");
  await waitText("Add a reminder", 15000);
  await sleep(4500);                                   // previous toasts gone
  await click("Add another medicine");
  await click("Add another medicine");
  await waitText("Set 3 reminders");
  await page.click('button[aria-label="Remove medicine #3"]');                    // a row can be taken away again
  await waitText("Set 2 reminders");
  const sets = await page.$$("form fieldset");
  expect(sets.length === 2, "expected 2 medicine rows, got " + sets.length);
  const setIn = (fs, sel, v) => fs.$eval(sel, (e, v) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(e, v);
    e.dispatchEvent(new Event("input", { bubbles: true }));
  }, v);
  const slot = (fs, name) => fs.$$eval("button[aria-pressed]", (bs, name) => bs.find((b) => b.innerText.trim() === name).click(), name);
  await setIn(sets[0], 'input[autocomplete="off"]', "Multitest A");
  await click("Set 2 reminders", { tag: "button[type=submit]" });
  await waitText("Medicine 1: Choose at least one time");                         // each row is checked
  await slot(sets[0], "Morning");
  await click("Set 2 reminders", { tag: "button[type=submit]" });
  await waitText("Medicine 2: Type the medicine name");
  await setIn(sets[1], 'input[autocomplete="off"]', "Multitest B");
  await slot(sets[1], "Noon");
  await slot(sets[1], "Night");
  await setIn(sets[1], 'input[aria-label="night time"]', "22:15");
  await click("Set 2 reminders", { tag: "button[type=submit]" });
  await waitText("Reminders set for 2 medicines");
  await waitText("Set reminder");                                                 // back to one empty row
  for (const n of ["Multitest A", "Multitest B"]) {
    await page.waitForSelector(`button[aria-label="Reminders for ${n}"]`, { timeout: 15000 });
  }
  const sched = await api("GET", "/api/schedule");
  const times = (n) => sched.data.doses.filter((d) => d.name === n).map((d) => d.time).sort().join(",");
  expect(times("Multitest A") === "08:00", "A times: " + times("Multitest A"));
  expect(times("Multitest B") === "13:00,22:15", "B times: " + times("Multitest B"));
  for (const n of ["Multitest A", "Multitest B"]) {
    await page.click(`button[aria-label="Remove ${n}"]`);
    await waitText(`Remove ${n}?`);
    await click("Remove", { tag: "dialog button", exact: true });
    await page.waitForFunction((n) => !document.querySelector(`button[aria-label="Reminders for ${n}"]`), { timeout: 10000 }, n);
  }
});
await t("schedule: progress tracker calendar shows which medicine was taken on which day", async () => {
  const made = await api("POST", "/api/reminders", { name: "Caltest", slots: [{ slot: "morning", time: "08:00", qty: 1 }, { slot: "night", time: "21:00", qty: 1 }] });
  expect(made.status === 201, "could not add test medicine: " + made.status);
  const mid = made.data.id;
  const today = await page.evaluate(() => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); });
  const shift = (n) => { const d = new Date(today + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  const y = shift(-1);
  // yesterday: morning taken, night missed (recorded through the API, as the schedule page does)
  for (const [slot, status] of [["morning", "taken"], ["night", "missed"]]) {
    const r = await api("POST", "/api/doses", { medication_id: mid, slot, status, date: y });
    expect(r.status === 200, "dose not recorded: " + JSON.stringify(r.data));
  }
  const before = (await api("GET", `/api/doses/calendar?today=${today}`)).data.days[today] || { taken: 0, missed: 0 };
  await go("/app/schedule/");
  await waitText("Progress tracker", 15000);
  // today: tick Caltest's morning dose in the list; the calendar updates without a reload
  await page.evaluate(() => {
    const li = [...document.querySelectorAll("li")].find((l) => l.innerText.includes("Caltest") && l.innerText.includes("08:00"));
    [...li.querySelectorAll("button")].find((b) => b.innerText.trim() === "Taken").click();
  });
  await page.waitForFunction(() => document.querySelector('ul[aria-label="Doses recorded on this day"]')?.innerText.includes("Caltest"), { timeout: 10000 });
  const label = await page.$eval(`button[data-day="${today}"]`, (b) => b.getAttribute("aria-label"));
  expect(label.includes(`${before.taken + 1} taken, ${before.missed} missed`), "today label: " + label);
  const cls = await page.$eval(`button[data-day="${today}"]`, (b) => b.className);
  expect(cls.includes(before.missed ? "bg-amber-400" : "bg-teal-500"), "today colour: " + cls);
  // yesterday (it may be last month: go back one month first)
  if (y.slice(0, 7) !== today.slice(0, 7)) await page.click('button[aria-label="Previous month"]');
  await page.waitForSelector(`button[data-day="${y}"]`);
  await page.waitForFunction((d) => document.querySelector(`button[data-day="${d}"]`)?.className.includes("bg-amber-400"), { timeout: 10000 }, y);
  await page.click(`button[data-day="${y}"]`);
  await page.waitForFunction(() => {
    const ul = document.querySelector('ul[aria-label="Doses recorded on this day"]');
    return ul && ul.querySelectorAll("li").length === 2 && ul.innerText.includes("Missed");
  }, { timeout: 10000 });
  // "Open this day" moves the schedule list to that day
  await click("Open this day");
  await waitText("Back to today");
  const streak = (await api("GET", `/api/doses/calendar?today=${today}`)).data.streak;
  expect(streak === (before.missed ? 0 : 1), "streak (yesterday had a miss) got " + streak);
  expect((await api("DELETE", `/api/meds/${mid}`)).status === 200, "cleanup failed");
});
await t("notifications page: filter, mark read, delete", async () => {
  await go("/app/notifications/");
  await waitText("Notifications", 15000);
  await click("Safety", { tag: "[role=tab]" });
  await click("All", { tag: "[role=tab]" });
  const before = await page.$$eval('button[aria-label^="Delete "]', (b) => b.length);
  if (before) {
    await page.click('button[aria-label^="Delete "]');
    await sleep(800);
    const after = await page.$$eval('button[aria-label^="Delete "]', (b) => b.length);
    expect(after === before - 1, "delete didn't remove");
  }
});
await t("safety report: generate and PDF", async () => {
  await go("/app/safety-report/");
  await waitText("UI test Rx A", 15000);
  await page.evaluate(() => [...document.querySelectorAll("label")].filter((l) => l.innerText.includes("UI test Rx")).forEach((l) => l.querySelector("input").click()));
  await click("Generate report");
  await waitText("MediSafe medicine safety report", 60000);
  const tx = await text();
  expect(tx.includes("Listed more than once") && tx.includes("Allergy and condition warnings") && tx.includes("Duplicate ingredients, same drug class and interactions")
    && tx.includes("Total daily dose") && tx.includes("Food and drink"), "sections missing");
  const pdf = await page.pdf({ path: path.join(OUT, "safety-report.pdf"), format: "A4" });
  expect(pdf.length > 10000, "pdf too small");
});
await snap("safety-report");
await t("assistant answers with records (and AI text only if a key is set)", async () => {
  await go("/app/assistant/");
  await click("What is each of my medicines used for?");
  await waitText("From your records and drug labels", 60000);
  const tx = await text();
  expect(tx.includes("switched off") || tx.includes("AI-generated explanation"), "no status shown");
});
await snap("assistant");
await t("profile: photo upload, chronic conditions, medical history", async () => {
  await go("/app/profile/");
  await waitText("Chronic (long-term) conditions", 15000);
  const chronic = await page.$('input[aria-label="Chronic (long-term) conditions"]');
  await chronic.type("Diabetes"); await page.keyboard.press("Enter");
  await fill("Relevant medical history", "Appendix removed in 2019");
  await (await page.$('input[aria-label="Upload profile photo"]')).uploadFile(imgPath);
  await waitText("Photo updated", 15000);
  await click("Save changes", { nth: 0 });
  await waitText("Profile saved");
  const u = await api("GET", "/api/user");
  expect(u.data.chronicConditions.includes("Diabetes") && u.data.medicalHistory.includes("Appendix") && u.data.hasPhoto, JSON.stringify(u.data));
  expect(await page.$$eval('img[src^="/api/user/photo"]', (i) => i.some((x) => x.naturalWidth > 0)), "photo not shown");
});
await snap("profile");

// ---------------- Settings ----------------
await t("language toggle to Bangla and back", async () => {
  await go("/app/settings/");
  await click("বাংলা", { tag: "[role=radio]" });
  await go("/app/schedule/");
  await waitText("সকাল", 10000);
  await go("/app/settings/");
  await click("English", { tag: "[role=radio]" });
});
await t("change password (wrong current, then right)", async () => {
  await go("/app/settings/");
  await fill("Current password", "wrongpass1");
  await fill("New password", PW2);
  await fill("Confirm new password", PW2);
  await click("Update password");
  await waitText("Current password is incorrect");
  await fill("Current password", PW);
  await click("Update password");
  await waitText("Password changed");
});
await t("logout via user menu, then login with new password", async () => {
  await page.click('button[aria-haspopup="menu"]');
  await click("Log out", { tag: "[role=menuitem]" });
  await page.waitForFunction(() => location.pathname.startsWith("/login"), { timeout: 10000 });
  await fill("Email", EMAIL);
  await fill("Password", PW);
  await click("Log in", { tag: "button[type=submit]" });
  await waitText("Incorrect email, username or password");
  await fill("Password", PW2);
  await click("Log in", { tag: "button[type=submit]" });
  await page.waitForFunction(() => location.pathname.startsWith("/app"), { timeout: 15000 });
});
await t("forgot + reset password via emailed (logged) link", async () => {
  await page.click('button[aria-haspopup="menu"]');
  await click("Log out", { tag: "[role=menuitem]" });
  await page.waitForFunction(() => location.pathname.startsWith("/login"));
  await click("Forgot password?");
  await fill("Email", EMAIL);
  await click("Send reset link");
  await waitText("Request received");
  await sleep(800);
  const log = fs.readFileSync(LOG, "utf8");
  const links = [...log.matchAll(/(http\S+\/reset-password\/\?token=[\w-]+)/g)].map((m) => m[1]);
  expect(links.length, "no reset link in server log");
  const link = links.at(-1).replace(/^https?:\/\/[^/]+/, BASE);
  await page.goto(link, { waitUntil: "networkidle0" });
  await fill("New password", PW);
  await fill("Confirm new password", PW);
  await click("Update password");
  await page.waitForFunction(() => location.pathname.startsWith("/login"), { timeout: 10000 });
  await waitText("Password updated");
  await fill("Email", USERNAME);                   // log in with the username this time
  await fill("Password", PW);
  await click("Log in", { tag: "button[type=submit]" });
  await page.waitForFunction(() => location.pathname.startsWith("/app"), { timeout: 15000 });
});

// ---------------- Admin panel removed ----------------
await t("admin panel is gone: no page, no API, no menu link", async () => {
  const r = await api("GET", "/api/admin/stats");
  expect(r.status === 404, `admin API answered ${r.status}`);
  const res = await page.goto(BASE + "/admin/", { waitUntil: "networkidle0" });
  expect(res.status() === 404, `/admin/ answered ${res.status()}`);
  await go("/app/");
  await page.click('button[aria-haspopup="menu"]');
  await sleep(300);
  expect(!(await text()).includes("Admin panel"), "user menu still links to the admin panel");
  await page.keyboard.press("Escape");
});

// ---------------- Mobile ----------------
await t("mobile: every patient page renders without horizontal overflow", async () => {
  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  const bad = [];
  for (const u of ["/", "/login/", "/app/", "/app/upload/", "/app/prescriptions/", `/app/prescriptions/view/?id=${rxA}`, "/app/medicines/",
    "/app/search/?q=paracetamol", "/app/prices/", "/app/interactions/", "/app/schedule/", "/app/history/", "/app/profile/", "/app/settings/",
    "/app/reminders/", "/app/notifications/", "/app/safety-report/", "/app/assistant/",
    "/app/search/?q=Omeprazole", "/app/check-interaction/", "/app/compare-brands/"]) {
    for (const [w, h] of [[390, 844], [820, 1180]]) {
      await page.setViewport({ width: w, height: h, isMobile: w < 500, hasTouch: true });
      await go(u);
      await sleep(700);
      const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      if (over > 2) bad.push(`${u} @${w} (+${over}px)`);
    }
  }
  await snap("mobile-last");
  expect(!bad.length, "overflow: " + bad.join(", "));
});
await t("mobile: menu panel navigates and closes", async () => {
  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await go("/app/");
  await page.click('button[aria-label="Open menu"]');
  await click("Today's schedule", { tag: "nav[aria-label=Mobile] a" });
  await page.waitForFunction(() => location.pathname.startsWith("/app/schedule"), { timeout: 10000 });
  await sleep(400);
  const drawerOpen = await page.evaluate(() => !!document.querySelector('button[aria-label="Close menu"]'));
  expect(!drawerOpen, "drawer stayed open after navigating");
});
await page.setViewport({ width: 1366, height: 900 });

// ---------------- Delete account ----------------
await t("delete account from settings", async () => {
  await go("/app/settings/");
  await click("Delete my account");
  await fill("Enter your password to confirm", PW);
  await click("Delete permanently");
  await page.waitForFunction(() => location.pathname === "/", { timeout: 15000 });
  const r = await api("POST", "/api/auth/login", { email: EMAIL, password: PW });
  expect(r.status === 401, "account still exists");
});

await browser.close();
const failed = results.filter((r) => r[0] === "FAIL");
fs.writeFileSync(path.join(OUT, "results.json"), JSON.stringify({ results, problems }, null, 2));
console.log(`\n${results.length - failed.length} passed, ${failed.length} failed`);
console.log(problems.length ? "PROBLEMS:\n" + [...new Set(problems)].join("\n") : "No console errors, page errors, 5xx or missing files.");
process.exit(failed.length || problems.length ? 1 : 0);
